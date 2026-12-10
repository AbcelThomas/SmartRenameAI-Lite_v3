"""SmartRenameAI Lite command line.

Default mode is a dry-run preview (nothing is renamed). Use ``--apply`` for the
full approval-gated workflow, ``--recover`` to settle interrupted operations,
and ``--check-db`` to audit the database against the filesystem.
"""

import argparse
import json
import sys
from pathlib import Path

from config import DEFAULT_DB_PATH, EXAMPLE_NAMES, IMAGE_EXTS
from database import DatabaseManager, check_consistency
from engines.ollama_client import list_installed
from intelligence.analyzer import get_last_raw_response
from intelligence.model_registry import (
    DEFAULT_MODEL_KEY, MODELS, describe_models, missing_models, settings_for,
)
from intelligence.naming import NamingError, NamingSettings, suggest_name
from intelligence.validator import unique_filename
from operations import RecoveryService
from pipeline import SmartRenamePipeline

DEFAULT_DB = DEFAULT_DB_PATH


def parse_arguments():
    parser = argparse.ArgumentParser(description="Suggest meaningful filenames using local Ollama.")
    parser.add_argument("folder", type=Path, nargs="?", default=Path("test_docs"))
    keys = ", ".join(spec.key for spec in MODELS)
    parser.add_argument("--model", default=DEFAULT_MODEL_KEY,
                        help=f"model for documents and naming: {keys}, or any Ollama tag (default: %(default)s)")
    parser.add_argument("--code-model", default=None, help="optional different model for source-code files")
    parser.add_argument("--vision-model", default="auto",
                        help="model for images: 'auto' (use --model if it can see images, else qwen25vl-7b), "
                             "'off' to skip images, or a model key/tag (default: %(default)s)")
    parser.add_argument("--list-models", action="store_true", help="show the available models and which are installed, then exit")
    parser.add_argument("--one-step", action="store_true", help="skip the summary step")
    parser.add_argument("--ocr", action="store_true", help="try Tesseract OCR before vision analysis")
    parser.add_argument("--labels", type=Path, help="optional JSON file containing expected filename keywords")
    parser.add_argument("--recursive", action="store_true", help="include sub-folders (with --apply)")
    parser.add_argument("--apply", action="store_true",
                        help="plan operations and ask for approval before renaming")
    parser.add_argument("--move-duplicates", action="store_true",
                        help="with --apply, propose moving exact duplicates into a 'duplicates' folder")
    parser.add_argument("--db", type=Path, default=DEFAULT_DB,
                        help=f"SQLite database path (default: {DEFAULT_DB}); keep it outside the target folder")
    parser.add_argument("--recover", action="store_true", help="settle operations interrupted by a crash, then exit")
    parser.add_argument("--check-db", action="store_true", help="audit database vs filesystem, then exit")
    parser.add_argument("--verify-hashes", action="store_true", help="with --check-db, re-hash every tracked file")
    return parser.parse_args()


def settings_from(args) -> NamingSettings:
    return settings_for(
        args.model, args.vision_model, args.code_model,
        one_step=args.one_step, use_ocr=args.ocr,
    )


def ensure_models_installed(settings: NamingSettings) -> None:
    """Stop early with the exact pull command instead of failing on every file."""
    for tag in missing_models(settings, list_installed()):
        sys.exit(f"Model '{tag}' is not installed in Ollama. Install it with:  ollama pull {tag}\n"
                 "(see --list-models for the available choices)")


def collect_files(folder: Path) -> list[Path]:
    return sorted(
        (
            path for path in folder.iterdir()
            if path.is_file()
            and not path.name.startswith(("~$", "."))
            and path.name.lower() not in {"thumbs.db", "desktop.ini"}
        ),
        key=lambda path: (path.suffix.lower() in IMAGE_EXTS, path.name.lower()),
    )


def process_file(path: Path, settings: NamingSettings) -> tuple[str, float, str]:
    """Returns (suggestion, seconds, summary-or-skip-reason)."""
    try:
        result = suggest_name(path, settings)
    except NamingError as error:
        raise RuntimeError(str(error)) from error
    if result.skip_reason:
        return "", 0.0, result.skip_reason
    return result.suggestion, result.elapsed, result.summary


# ----------------------------------------------------------------------
def run_recover(args) -> None:
    db = DatabaseManager(args.db)
    actions = RecoveryService(db).recover()
    if not actions:
        print("No interrupted operations found.")
    for action in actions:
        print(f"[{action.outcome.upper()}] operation {action.operation_id}: {action.detail}")
    if any(a.outcome == "needs_review" for a in actions):
        sys.exit(2)


def run_check_db(args) -> None:
    db = DatabaseManager(args.db)
    issues = check_consistency(db, verify_hashes=args.verify_hashes)
    if not issues:
        print("Database is consistent.")
        return
    for issue in issues:
        print(f"[{issue.severity.upper()}] {issue.kind}: {issue.detail}")
    sys.exit(1 if any(i.severity == "error" for i in issues) else 0)


def ask(prompt: str) -> str:
    try:
        return input(prompt).strip().lower()
    except EOFError:
        return "q"


def run_apply(args) -> None:
    if not args.folder.is_dir():
        sys.exit(f"Folder not found: {args.folder}")
    db_path = args.db.expanduser().resolve()
    folder = args.folder.expanduser().resolve()
    if folder in db_path.parents:
        sys.exit("The database must live outside the folder being renamed. Use --db.")

    db = DatabaseManager(db_path)
    interrupted = RecoveryService(db).find_interrupted()
    if interrupted:
        sys.exit(f"{len(interrupted)} interrupted operation(s) found. Run with --recover first.")

    settings = settings_from(args)
    ensure_models_installed(settings)
    pipeline = SmartRenamePipeline(db, settings)
    print(f"Model: {settings.model} | Images: {settings.vision_model or 'off'}")
    print(f"Indexing and analyzing {folder} ...\n")
    report = pipeline.analyze_folder(
        folder,
        recursive=args.recursive,
        move_duplicates=args.move_duplicates,
        progress=lambda done, total, msg: print(f"  [{done}/{total}] {msg}"),
    )

    for message in report.inventory.errors:
        print(f"  warning: {message}")

    for proposal in report.proposals:
        if proposal.operation_id is None:
            print(f"\n{proposal.path.name}\n   -- {proposal.note}")
    actionable = report.actionable
    if not actionable:
        print("\nNothing to rename.")
        return

    print(f"\n{len(actionable)} proposed change(s). Nothing happens until you approve.\n")
    approved: list[int] = []
    approve_rest = False
    for number, proposal in enumerate(actionable, start=1):
        operation_id = proposal.operation_id
        if operation_id is None:
            continue
        print(f"[{number}/{len(actionable)}] {proposal.operation_type}")
        print(f"   from: {proposal.path}")
        print(f"   to:   {proposal.new_path}")
        if proposal.summary:
            print(f"   why:  {proposal.summary[:160]}")
        if proposal.note:
            print(f"   note: {proposal.note}")

        if approve_rest:
            choice = "y"
        else:
            choice = ask("   approve? [y]es / [n]o / [a]ll remaining / [q]uit: ")
        if choice == "q":
            break
        if choice == "a":
            approve_rest, choice = True, "y"
        if choice == "y":
            pipeline.approve(operation_id)
            approved.append(operation_id)
        else:
            pipeline.reject(operation_id)
        print()

    if not approved:
        print("No operations approved. No files were changed.")
        return

    print(f"Executing {len(approved)} approved operation(s) ...")
    results = pipeline.execute_approved(approved)
    ok = sum(r.ok for r in results)
    for result in results:
        mark = "OK  " if result.ok else "FAIL"
        extra = "" if result.ok else f"  ({result.error})"
        print(f"  {mark} {Path(result.old_path).name} -> {Path(result.new_path).name}{extra}")
    print(f"\nDone: {ok} succeeded, {len(results) - ok} failed. History is stored in {db_path}")


def run_preview(args) -> None:
    if not args.folder.is_dir():
        args.folder.mkdir(parents=True, exist_ok=True)
        sys.exit(f"Created empty folder '{args.folder.resolve()}'. Add files and run again.")

    labels = json.loads(args.labels.read_text(encoding="utf-8")) if args.labels else {}
    files = collect_files(args.folder)
    if not files:
        sys.exit("No files found in that folder.")

    settings = settings_from(args)
    ensure_models_installed(settings)
    print(
        f"Model: {settings.model} | Code: {settings.code_model or 'same'} | "
        f"Vision: {settings.vision_model or 'off'} | OCR: {'on' if args.ocr else 'off'} | "
        f"Mode: {'one-step' if args.one_step else 'two-step'} | Files: {len(files)}\n"
    )

    scored = hits = skipped = review = 0
    durations = []
    used: set[str] = set()

    for path in files:
        suggestion, elapsed, summary_or_reason = process_file(path, settings)

        if elapsed == 0.0:
            skipped += 1
            print(f"[SKIP] {path.name}: {summary_or_reason}\n")
            continue

        durations.append(elapsed)
        summary = summary_or_reason
        output = f"{path.name}\n"
        if not args.one_step or path.suffix.lower() in IMAGE_EXTS:
            output += f"   summary: {summary[:160]}\n"

        if not suggestion or suggestion in EXAMPLE_NAMES:
            review += 1
            diagnostic = get_last_raw_response()
            reason = f" model said: {str(diagnostic)[:80]}" if not summary.strip() else ""
            output += (
                f"   -> [REVIEW] no reliable name (empty or unusable description)"
                f"{reason}   ({elapsed:.1f}s)"
            )
        elif f"{suggestion}{path.suffix}".casefold() == path.name.casefold():
            output += f"   -> (already well named)   ({elapsed:.1f}s)"
        else:
            output += (
                f"   -> {unique_filename(suggestion, path.suffix.lower(), used, directory=path.parent)}"
                f"   ({elapsed:.1f}s)"
            )

        if path.name in labels:
            scored += 1
            expected = labels[path.name]
            passed = bool(suggestion) and any(keyword.lower() in suggestion for keyword in expected)
            hits += passed
            output += f"   {'PASS' if passed else 'FAIL'} (wanted one of {expected})"

        print(output + "\n")

    print("-" * 50)
    if durations:
        print(f"Average time per file: {sum(durations) / len(durations):.1f}s (first call includes model load)")
    if skipped:
        print(f"Skipped: {skipped}")
    if review:
        print(f"Needs manual review: {review}")
    if scored:
        print(f"Keyword accuracy: {hits}/{scored} = {hits / scored:.0%}")
    else:
        print("No labels given, so review the names manually. Add --labels for a score.")

    print("\nDRY RUN ONLY: no files were renamed or moved. Use --apply to rename with approval.")


def main():
    args = parse_arguments()
    try:
        if args.list_models:
            print(describe_models(list_installed()))
        elif args.recover:
            run_recover(args)
        elif args.check_db:
            run_check_db(args)
        elif args.apply:
            run_apply(args)
        else:
            run_preview(args)
    except NamingError as error:
        sys.exit(f"AI backend problem: {error}")
    except RuntimeError as error:
        sys.exit(str(error))


if __name__ == "__main__":
    main()
