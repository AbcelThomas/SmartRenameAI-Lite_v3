# SmartRenameAI Lite — V3 Command Centre Edition

An offline-first AI file-renaming workstation.  A local Ollama model reads what a file actually
contains (documents, code, images) and proposes a short, descriptive filename.
**Nothing is renamed or moved until you explicitly approve it.**

> *Understand files. Organize intelligently. Stay in control.*

---

## Architecture

```
scan ──► SHA-256 ──► AI summary ──► AI name ──► validate ──► plan
                                                              │
              YOU approve ◄── preview ◄─────────────────────-┘
                   │
                   ▼
             safe execute ──► history / recovery
```

| Layer | Package | Responsibility |
|---|---|---|
| Scan + hash + duplicate detection | `file_manager/` | FileScanner, SHA-256 hasher, InventoryService |
| File content extraction | `engines/` | PDF, DOCX, PPTX, code, OCR, image base64 |
| AI pipeline | `intelligence/` | summarise → name → validate |
| Persistence | `database/` | SQLite: files, operations, duplicates, approval audit |
| Approval-gated operations | `operations/` | plan, approve, execute, recover |
| Orchestration | `pipeline.py` | Coordinates all layers end-to-end |
| Command Centre GUI | `gui/command_centre/` | PyQt6 four-panel HOMESTEAD sci-fi interface |
| Desktop entry | `app/desktop_main.py` | `python -m app.desktop_main` |
| CLI | `main.py` | `python main.py` |

---

## Quick start

```powershell
# 1. Create and activate a virtual environment
python -m venv .venv
.\.venv\Scripts\Activate.ps1

# 2. Install dependencies
python -m pip install -r requirements.txt

# 3. Install a model in Ollama (choose one)
ollama pull qwen2.5vl:7b          # recommended — vision + text, fits in 6 GB VRAM
ollama pull qwen2.5-coder:3b      # lightweight text/code only
ollama pull qwen3-vl:8b-instruct  # configured default (needs ~6 GB VRAM)

# 4. Start Ollama (or use the ⏻ START button in the app)
ollama serve

# 5. Launch the Command Centre desktop app
python -m app.desktop_main
```

---

## Desktop application

```powershell
python -m app.desktop_main
```

The Command Centre opens with four panels:

| Panel | Purpose |
|---|---|
| **System Overview (A)** | Live metrics, Ollama status, database connection, ⏻ START / ■ STOP toggle |
| **AI Core Monitor (B)** | Radial progress dial, model/response/CPU/GPU readouts |
| **File Operations (C)** | Folder selector, Scan / Index / Analyze / Cancel buttons |
| **System Log (D)** | Colour-coded event terminal, Export CSV |

Tabs: **Command Centre · File Workspace · History · Duplicates · Health & Recovery**

**Workflow inside the app:**

1. Select a folder.
2. Press **Scan** (indexes files and detects duplicates by SHA-256).
3. Press **Analyze** (runs local AI — requires Ollama + at least one model).
4. Switch to the **File Workspace** tab.
5. Review the FROM → TO proposals; edit individual names if needed.
6. Check the proposals you accept and press **Approve Selected**.
7. Press **Execute Approved** — only the approved operations run.
8. Check **History** and **Duplicates** tabs for the audit log.

---

## CLI

```powershell
# Dry-run preview (nothing is renamed)
python main.py "C:\path\to\folder"

# Pick a model
python main.py "C:\path\to\folder" --model qwen2.5vl:7b

# List installed models
python main.py --list-models

# Full approval-gated workflow
python main.py "C:\path\to\folder" --apply

# Recursive + move duplicates
python main.py "C:\path\to\folder" --apply --recursive --move-duplicates

# Settle operations interrupted by a crash
python main.py --recover

# Audit database vs filesystem
python main.py --check-db [--verify-hashes]
```

The database defaults to `~/.smartrenameai/smartrename.db`.
It must live outside the folder being renamed; the app refuses otherwise.

Optional flags: `--ocr` (requires Tesseract), `--code-model <tag>`, `--one-step`.

---

## Model selection

Any Ollama tag works (e.g. `--model llama3.2:3b`).  Well-known options:

| Ollama tag | Vision | Notes |
|---|---|---|
| `qwen2.5vl:7b` | ✓ | Recommended — most reliable for screenshots and photos |
| `qwen3-vl:8b-instruct` | ✓ | Configured default; needs ~6 GB VRAM |
| `qwen2.5-coder:3b` | ✗ | Best for source code; text only |
| `qwen3.5:4b` | ✓ | Multimodal; confirm tag with `ollama pull` |
| `gemma4:e4b` | ✓ | Multimodal; confirm tag with `ollama pull` |
| `phi4-mini` | ✗ | Small, fast, text only |

Text-only models fall back to `qwen2.5vl:7b` for image files (`IMAGES = Auto`).
If a model is not installed the app shows the exact `ollama pull` command.

**Models path:** set `OLLAMA_MODELS` environment variable to your models directory
(e.g. `E:\OllamaModels`).  The app detects a missing drive and warns in the log.

---

## Safety guarantees

- **Analysis is read-only.** The pipeline only reads files; it writes *pending* rows to SQLite.
- **Approval is mandatory.** Only operations with an explicit user approval can execute.
- **No overwrite.** Files are never overwritten (atomic hard-link move with rename fallback).
- **Pre-execution re-validation.** Paths are rechecked and the file is re-hashed; a changed file is refused.
- **Cross-volume moves rejected.** Not silently copied.
- **Symbolic links refused.**
- **Name sanitisation.** Generated names are reduced to `[a-z0-9_]`; path separators and `..` are impossible.
- **Crash recovery.** The executor journals `in_progress` before touching disk.  On restart, `--recover` (or the Health tab) inspects the real filesystem and settles each interrupted operation truthfully; ambiguous cases are left for manual review and nothing is deleted.
- **Collision detection.** Names are checked against the batch *and* on disk, case-insensitively.

---

## Tests

```powershell
python -m pytest tests/ -v
```

84 tests, 0 failures.  GUI tests run headless (`QT_QPA_PLATFORM=offscreen`).

Additional integration checks:

```powershell
# GUI instantiation + all panel interactions
python smoke_test.py

# Ollama startup scenario tests (4 cases, no real Ollama needed)
python test_ollama_toggle.py
```

---

## Project structure

```
smartrenameai_lite v3/
│
├── app/                        Desktop entry point
│   └── desktop_main.py         ← python -m app.desktop_main
│
├── gui/
│   └── command_centre/         V3 Command Centre GUI (PyQt6)
│       ├── main_window.py      CommandCentreWindow — wires all panels
│       ├── panel_a.py          System Overview (metrics, Ollama toggle)
│       ├── panel_b.py          AI Core Monitor (radial dial)
│       ├── panel_c.py          File Operations (scan/analyze controls)
│       ├── log_panel.py        System Log Terminal
│       ├── workspace.py        File Workspace (approve/reject table)
│       ├── workers.py          QThread workers (probe, serve, scan, analyze, execute, uptime)
│       ├── widgets.py          Reusable sci-fi HUD widgets
│       ├── theme.py            HOMESTEAD colour palette + stylesheet
│       ├── settings_dialog.py  Settings persistence
│       └── app.py              QApplication bootstrap
│
├── intelligence/               AI pipeline
│   ├── naming.py               NamingSettings, suggest_name
│   ├── analyzer.py             get_summary (Ollama summarise step)
│   ├── filename_generator.py   get_name, shorten_name
│   ├── validator.py            clean_name, unique_filename
│   └── model_registry.py       MODELS catalogue, settings_for
│
├── engines/                    File extraction + Ollama HTTP
│   ├── ollama_client.py        chat_json, list_installed, fetch_capabilities
│   ├── text_engine.py          extract_text (pdf, docx, pptx, code, csv…)
│   └── image_engine.py         load_image_b64, ocr_image (Tesseract optional)
│
├── file_manager/               Filesystem discovery + hashing
│   ├── scanner.py              FileScanner, ScannedFile
│   ├── hasher.py               calculate_sha256
│   └── inventory.py            InventoryService, InventoryResult
│
├── database/                   SQLite persistence
│   ├── db_manager.py           DatabaseManager (CRUD, transactions)
│   ├── models.py               FileRecord, OperationRecord, DuplicateRecord
│   ├── consistency.py          Read-only DB ↔ filesystem audit
│   └── migrations/001_initial.sql
│
├── operations/                 Approval-gated file operations
│   ├── approval_manager.py     ApprovalManager
│   ├── planner.py              OperationPlanner
│   ├── executor.py             SafeFileExecutor (no-overwrite, hard-link)
│   └── recovery.py             RecoveryService
│
├── pipeline.py                 End-to-end orchestration
├── config.py                   Constants, prompts, model defaults
├── main.py                     CLI entry point
│
├── tests/                      84 unit tests
├── test_docs/                  Sample files for CLI testing
├── smoke_test.py               GUI integration smoke test
├── test_ollama_toggle.py       Ollama startup scenario tests
├── docs/                       Design history and assets
├── requirements.txt            PyQt6, Pillow, pypdf, python-docx, pptx, pytesseract
└── .gitignore
```

---

## Known limitations / roadmap

- **No GUI undo** of completed renames (CLI `--recover` works).
- **Cross-volume moves not supported** (rejected, not silently copied).
- **OCR for scanned PDFs** not yet implemented.
- **`.xlsx` / `.doc` / `.rtf`** extraction not yet implemented.
- **GPU telemetry** requires `pynvml`; without it Panel B shows `N/A`.
- **Orbitron / Rajdhani fonts** activate automatically if installed on the OS; otherwise system fonts are used.

Design and patch notes from earlier development are in `docs/history/`.
