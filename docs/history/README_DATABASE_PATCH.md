# SmartRenameAI Lite — SQLite foundation patch

This patch adds an isolated persistence layer. It does **not** alter `main.py`, the Ollama client, text/image engines, filename generation, or current dry-run behavior.

## Files

- `database/__init__.py`
- `database/models.py`
- `database/db_manager.py`
- `database/migrations/001_initial.sql`
- `tests/test_db_manager.py`

## Integration

Copy the `database` and `tests` folders into the repository root. No new third-party dependency is required; this uses Python's standard-library `sqlite3`.

Example smoke test:

```powershell
python -m unittest discover -s tests -v
```

Example initialization from a future application entry point:

```python
from database import DatabaseManager

db = DatabaseManager("data/smartrename.db")
```

The database is created automatically. The path is supplied by the caller so the persistence module does not hard-code a project directory.

## Safety boundary

- This module never renames, moves, trashes, or deletes files.
- New operations are always recorded with `approval_status='pending'`.
- `set_operation_approval()` records the user's decision but does not execute anything.
- SHA-256 is stored and queried, but hashing itself belongs in the file-scanning layer.
- Filesystem changes and SQLite commits cannot form one atomic transaction. The operation journal is the foundation for a later recoverable executor; do not treat this module alone as a safe rename/move implementation.

## Notes

Paths are stored exactly as supplied. Normalize absolute paths consistently in the scanner before inserting/looking them up. This avoids silently applying platform-specific path rules in the database layer.
