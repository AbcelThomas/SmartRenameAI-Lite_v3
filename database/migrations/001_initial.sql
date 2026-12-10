CREATE TABLE IF NOT EXISTS files (
    id              INTEGER PRIMARY KEY AUTOINCREMENT,
    original_name   TEXT NOT NULL,
    suggested_name  TEXT,
    original_path   TEXT NOT NULL,
    current_path    TEXT NOT NULL,
    sha256          TEXT,
    size_bytes      INTEGER CHECK (size_bytes IS NULL OR size_bytes >= 0),
    status          TEXT NOT NULL DEFAULT 'scanned'
                    CHECK (status IN ('scanned', 'suggested', 'renamed', 'moved', 'duplicate', 'trashed', 'error')),
    created_at      TEXT NOT NULL,
    updated_at      TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_files_sha256 ON files(sha256);
CREATE INDEX IF NOT EXISTS idx_files_current_path ON files(current_path);

CREATE TABLE IF NOT EXISTS operations (
    id               INTEGER PRIMARY KEY AUTOINCREMENT,
    file_id          INTEGER REFERENCES files(id) ON DELETE SET NULL,
    operation_type   TEXT NOT NULL CHECK (operation_type IN ('rename', 'move', 'duplicate_move', 'trash_move', 'restore')),
    old_path         TEXT,
    new_path         TEXT,
    approval_status  TEXT NOT NULL DEFAULT 'pending'
                     CHECK (approval_status IN ('pending', 'approved', 'rejected')),
    operation_status TEXT NOT NULL DEFAULT 'planned'
                     CHECK (operation_status IN ('planned', 'in_progress', 'completed', 'failed', 'rolled_back')),
    created_at       TEXT NOT NULL,
    completed_at     TEXT,
    error_message    TEXT
);
CREATE INDEX IF NOT EXISTS idx_operations_file_id ON operations(file_id);
CREATE INDEX IF NOT EXISTS idx_operations_status ON operations(operation_status);

CREATE TABLE IF NOT EXISTS duplicates (
    id                INTEGER PRIMARY KEY AUTOINCREMENT,
    original_file_id  INTEGER NOT NULL REFERENCES files(id) ON DELETE CASCADE,
    duplicate_file_id INTEGER NOT NULL REFERENCES files(id) ON DELETE CASCADE,
    sha256            TEXT NOT NULL,
    status            TEXT NOT NULL DEFAULT 'detected'
                      CHECK (status IN ('detected', 'approved', 'moved', 'dismissed')),
    created_at        TEXT NOT NULL,
    CHECK (original_file_id <> duplicate_file_id),
    UNIQUE (original_file_id, duplicate_file_id)
);
CREATE INDEX IF NOT EXISTS idx_duplicates_sha256 ON duplicates(sha256);
