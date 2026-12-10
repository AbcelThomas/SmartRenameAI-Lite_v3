# SmartRenameAI Lite

An offline-first file renamer. A local Ollama model reads what a file actually contains
(documents, code, images) and proposes a short descriptive name. **Nothing is renamed or
moved until you approve it.**

*Understand files. Organize intelligently. Stay in control.*

## Workflow

```
scan -> SHA-256 -> AI summary -> AI name -> validate -> plan -> preview -> YOU approve -> safe execute -> history
```

| Stage | Module |
|---|---|
| Scan + hash + duplicate detection | `file_manager/` |
| Text/PDF/DOCX/PPTX extraction, image prep + OCR | `engines/` |
| Summary, naming, validation (`naming.py` ties them together) | `intelligence/` |
| Metadata, duplicates, operation journal (SQLite) | `database/` |
| Plan, approve, execute, recover | `operations/` |
| End-to-end orchestration | `pipeline.py` |
| Command line / desktop GUI | `main.py` / `run_gui.py` (`gui/`) |

## Setup

```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install -r requirements.txt
ollama pull qwen2.5vl:7b      # default; any model below works
```

### Choosing a model

Pick one in the app (MODEL and IMAGES dropdowns) or on the command line (`--model`, `--vision-model`).
`python main.py --list-models` shows which are installed.

| Key | Ollama tag | Reads images | Notes |
|---|---|---|---|
| `qwen25-coder` | `qwen2.5-coder:3b` | no | Best for source code. Qwen2.5-Coder has no 4B build (0.5/1.5/3/7/14/32B), so 3B is offered; use `qwen2.5-coder:7b` for more accuracy. |
| `qwen35-4b` | `qwen3.5:4b` | yes | Tag assumed; confirm with `ollama pull`. |
| `gemma4-e4b` | `gemma4:e4b` | yes | Tag assumed; confirm with `ollama pull`. |
| `phi4-mini` | `phi4-mini` | no | Small, fast, text only. |
| `qwen25vl-7b` | `qwen2.5vl:7b` | yes | Default; most dependable for screenshots and photos. |

Text-only models use Qwen2.5-VL 7B for image files (IMAGES = Auto), or you can skip images.
Any other Ollama tag also works: `--model llama3.2:3b`. If a model is not installed, the app stops
and shows the exact `ollama pull` command.

## Use

**Desktop app (PyQt6)**

```powershell
python run_gui.py
```

Pick a folder, press *Analyze*, review the proposals (all start **unchecked**), tick the ones you
accept and press *Approve & Execute*. The *History*, *Duplicates* and *Health* tabs show the audit
log, exact duplicates, and consistency/recovery tools.

**Command line**

```powershell
python main.py "C:\path\to\folder"                 # dry-run preview, changes nothing
python main.py "C:\path\to\folder" --model gemma4-e4b          # pick a model
python main.py --list-models                      # models + installed status
python main.py "C:\path\to\folder" --apply         # plan + ask y/n per change, then execute
python main.py "C:\path\to\folder" --apply --recursive --move-duplicates
python main.py --recover                           # settle operations interrupted by a crash
python main.py --check-db [--verify-hashes]        # audit database vs filesystem
```

The database defaults to `~/.smartrenameai/smartrename.db` (override with `--db`). It must live
outside the folder being renamed; the app refuses otherwise.

Optional: `--ocr` (needs Tesseract), `--code-model`, `--one-step`.

## Safety guarantees

- Analysis only reads files; it writes *pending* rows to SQLite.
- Only operations with an explicit approval can execute; approval decisions are final.
- Before executing, paths are revalidated and the file is re-hashed; a changed file is refused.
- Existing files are never overwritten (atomic hard-link move, with a plain-rename fallback for
  filesystems without hard links such as exFAT). Cross-volume moves are rejected, not copied.
- Symbolic links are refused. Generated names are reduced to `[a-z0-9_]`, so a model (or a
  malicious document prompting it) cannot inject path separators or `..`.
- The executor journals `in_progress` before touching disk. If the process dies mid-operation,
  `--recover` (or the Health tab) inspects the real filesystem state and settles it truthfully;
  ambiguous cases are left for manual review and nothing is deleted.
- Names are checked for collisions in the batch *and* on disk, case-insensitively.

## Tests

```powershell
python -m unittest discover -s tests -v
```

GUI tests run headless (`QT_QPA_PLATFORM=offscreen`) and are skipped if PyQt6 is missing.

## Status / roadmap

Implemented: inventory, hashing, duplicates, validation, planning, approval, safe execution,
crash recovery, consistency checks, AI pipeline, CLI, PyQt6 GUI.
Not yet: undo of completed renames from the GUI, cross-volume copy-based moves, OCR for scanned
PDFs, packaging as a standalone executable, `.xlsx`/`.doc`/`.rtf` extraction.

Design notes from earlier patches are in `docs/history/`.
