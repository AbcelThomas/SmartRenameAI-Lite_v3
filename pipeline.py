"""End-to-end workflow: scan -> hash -> AI name -> validate -> plan -> approve -> execute.

The pipeline is UI-agnostic; the CLI and the PyQt GUI both drive it. Nothing
in ``analyze_folder`` touches a user file: it only reads files and writes
*pending* operations to SQLite. Files change only in ``execute_approved``,
and only for operations the user explicitly approved.
"""

from dataclasses import dataclass
from pathlib import Path
from typing import Callable, Optional

from database import DatabaseManager
from database.models import OperationRecord
from file_manager import InventoryResult, InventoryService
from intelligence.naming import NamingError, NamingResult, NamingSettings, suggest_name
from intelligence.validator import unique_filename
from operations import ApprovalManager, OperationPlanner, SafeFileExecutor

DUPLICATES_DIRNAME = "duplicates"

ProgressCallback = Callable[[int, int, str], None]  # (done, total, message)
NameFunction = Callable[[Path, NamingSettings], NamingResult]


@dataclass(frozen=True)
class Proposal:
    """One row in the preview shown to the user."""

    file_id: int
    path: Path
    operation_id: Optional[int] = None  # None => nothing to approve
    operation_type: str = "rename"
    new_path: Optional[Path] = None
    summary: str = ""
    note: str = ""  # why there is no operation, or extra context


@dataclass(frozen=True)
class AnalysisReport:
    inventory: InventoryResult
    proposals: tuple[Proposal, ...]

    @property
    def actionable(self) -> list[Proposal]:
        return [p for p in self.proposals if p.operation_id is not None]


@dataclass(frozen=True)
class ExecutionResult:
    operation_id: int
    ok: bool
    old_path: str
    new_path: str
    error: str = ""


class SmartRenamePipeline:
    def __init__(
        self,
        database: DatabaseManager,
        settings: NamingSettings | None = None,
        *,
        name_function: NameFunction = suggest_name,
    ):
        self.database = database
        self.settings = settings or NamingSettings()
        self._name_function = name_function
        self.inventory = InventoryService(database)
        self.planner = OperationPlanner(database)
        self.approvals = ApprovalManager(database)
        self.executor = SafeFileExecutor(database)

    # ------------------------------------------------------------------
    # Analysis (read-only for user files)
    # ------------------------------------------------------------------
    def analyze_folder(
        self,
        folder: str | Path,
        *,
        recursive: bool = False,
        move_duplicates: bool = False,
        progress: ProgressCallback | None = None,
        should_cancel: Callable[[], bool] | None = None,
    ) -> AnalysisReport:
        root = Path(folder).expanduser().resolve()
        inventory = self.inventory.index_folder(root, recursive=recursive)

        records = [
            record for record in self.database.list_files()
            if record.status in {"scanned", "suggested"}
            and self._is_inside(Path(record.current_path), root, recursive)
        ]
        duplicate_of = self._duplicate_map()
        proposals: list[Proposal] = []
        used_per_dir: dict[Path, set[str]] = {}
        total = len(records)

        for index, record in enumerate(records, start=1):
            if should_cancel and should_cancel():
                break
            path = Path(record.current_path)
            if progress:
                progress(index - 1, total, f"Analyzing {path.name}")

            if record.id in duplicate_of:
                proposals.append(self._duplicate_proposal(
                    record, path, root, duplicate_of[record.id], move_duplicates, used_per_dir))
                continue

            proposals.append(self._rename_proposal(record, path, used_per_dir))

        if progress:
            progress(total, total, "Analysis complete")
        return AnalysisReport(inventory, tuple(proposals))

    # ------------------------------------------------------------------
    # Approval + execution
    # ------------------------------------------------------------------
    def approve(self, operation_id: int) -> OperationRecord:
        return self.approvals.approve(operation_id)

    def reject(self, operation_id: int) -> OperationRecord:
        return self.approvals.reject(operation_id)

    def execute_approved(
        self,
        operation_ids: list[int] | None = None,
        progress: ProgressCallback | None = None,
    ) -> list[ExecutionResult]:
        """Execute approved, planned operations. Anything else is never touched."""
        pending = [
            op for op in self.database.list_operations()
            if op.approval_status == "approved" and op.operation_status == "planned"
            and (operation_ids is None or op.id in operation_ids)
        ]
        results: list[ExecutionResult] = []
        for index, op in enumerate(pending, start=1):
            if progress:
                progress(index - 1, len(pending), f"Executing operation {op.id}")
            try:
                done = self.executor.execute(op.id)
                results.append(ExecutionResult(op.id, True, op.old_path or "", done.new_path or ""))
            except Exception as exc:  # keep going: one failure must not stop the batch
                results.append(ExecutionResult(op.id, False, op.old_path or "", op.new_path or "", str(exc)))
        if progress:
            progress(len(pending), len(pending), "Execution complete")
        return results

    # ------------------------------------------------------------------
    # Internals
    # ------------------------------------------------------------------
    @staticmethod
    def _is_inside(path: Path, root: Path, recursive: bool) -> bool:
        try:
            relative = path.resolve().relative_to(root)
        except (ValueError, OSError):
            return False
        return recursive or len(relative.parts) == 1

    def _duplicate_map(self) -> dict[int, int]:
        """duplicate_file_id -> original_file_id for every detected pair."""
        return {
            pair.duplicate_file_id: pair.original_file_id
            for pair in self.database.list_duplicates()
            if pair.status == "detected"
        }

    def _rename_proposal(self, record, path: Path, used_per_dir) -> Proposal:
        if not path.is_file():
            return Proposal(record.id, path, note="file no longer exists")

        try:
            result = self._name_function(path, self.settings)
        except NamingError as exc:
            # Backend is down: surface it, do not pretend the file was analyzed.
            return Proposal(record.id, path, note=f"AI backend error: {exc}")

        if result.skip_reason:
            return Proposal(record.id, path, note=f"skipped: {result.skip_reason}")
        if not result.suggestion:
            return Proposal(record.id, path, summary=result.summary,
                            note="no reliable name; needs manual review")

        # Checked first: the file's own name must not count as a collision with itself.
        if f"{result.suggestion}{path.suffix}".casefold() == path.name.casefold():
            return Proposal(record.id, path, summary=result.summary, note="already well named")

        used = used_per_dir.setdefault(path.parent, set())
        new_name = unique_filename(result.suggestion, path.suffix, used, directory=path.parent)

        self.database.update_file(record.id, suggested_name=new_name, status="suggested")
        return self._plan(record, "rename", path, path.parent / new_name, result.summary)

    def _duplicate_proposal(self, record, path, root, original_id, move_duplicates, used_per_dir):
        original = self.database.get_file(original_id)
        label = original.current_path if original else f"file {original_id}"
        note = f"exact duplicate of {label}"
        if not move_duplicates:
            return Proposal(record.id, path, note=note)

        quarantine = root / DUPLICATES_DIRNAME
        used = used_per_dir.setdefault(quarantine, set())
        new_name = unique_filename(path.stem, path.suffix, used, directory=quarantine)
        return self._plan(record, "duplicate_move", path, quarantine / new_name, "", note)

    def _plan(self, record, operation_type, source: Path, destination: Path, summary, note="") -> Proposal:
        # Re-running must not pile up stale pending operations for one file.
        for existing in self.database.list_operations(file_id=record.id):
            if existing.approval_status == "pending" and existing.operation_status == "planned":
                if existing.new_path == str(destination) and existing.old_path == str(source):
                    return Proposal(record.id, source, existing.id, operation_type,
                                    destination, summary, note)
                self.database.update_operation_status(
                    existing.id, "failed", error_message="superseded by a newer proposal")
        try:
            operation = self.planner.plan(
                operation_type=operation_type,
                source_path=source,
                destination_path=destination,
                file_id=record.id,
            )
        except (OSError, ValueError, KeyError) as exc:
            return Proposal(record.id, source, summary=summary, note=f"cannot plan: {exc}")
        return Proposal(record.id, source, operation.id, operation_type,
                        Path(operation.new_path or destination), summary, note)
