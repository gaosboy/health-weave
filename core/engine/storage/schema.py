SCHEMA = '''
CREATE TABLE IF NOT EXISTS metadata (version INTEGER NOT NULL);
INSERT INTO metadata SELECT 1 WHERE NOT EXISTS (SELECT 1 FROM metadata);
CREATE TABLE IF NOT EXISTS accounts (
 account_id TEXT PRIMARY KEY, display_name TEXT NOT NULL, status TEXT NOT NULL,
 data_revision INTEGER NOT NULL DEFAULT 0, coverage_revision INTEGER NOT NULL DEFAULT 0
);
CREATE TABLE IF NOT EXISTS connections (
 connection_id TEXT PRIMARY KEY, account_id TEXT NOT NULL REFERENCES accounts,
 source TEXT NOT NULL, adapter_account_ref TEXT NOT NULL, status TEXT NOT NULL,
 UNIQUE(connection_id, account_id), UNIQUE(source, adapter_account_ref)
);
CREATE TABLE IF NOT EXISTS account_defaults (
 singleton INTEGER PRIMARY KEY CHECK(singleton=1), account_id TEXT NOT NULL REFERENCES accounts
);
CREATE TABLE IF NOT EXISTS jobs (
 operation_id TEXT PRIMARY KEY, actor_account_id TEXT NOT NULL REFERENCES accounts,
 account_id TEXT NOT NULL REFERENCES accounts, connection_id TEXT, kind TEXT NOT NULL,
 start TEXT, end TEXT, status TEXT NOT NULL, error_code TEXT, created_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS batches (
 archive_id TEXT PRIMARY KEY, account_id TEXT NOT NULL, connection_id TEXT NOT NULL,
 batch_json TEXT NOT NULL, status TEXT NOT NULL, error_code TEXT,
 FOREIGN KEY(connection_id, account_id) REFERENCES connections(connection_id, account_id)
);
CREATE TABLE IF NOT EXISTS source_heads (
 account_id TEXT NOT NULL, connection_id TEXT NOT NULL, upstream_id TEXT NOT NULL,
 archive_id TEXT NOT NULL REFERENCES batches, source_revision INTEGER NOT NULL,
 content_hash TEXT NOT NULL, deleted INTEGER NOT NULL,
 PRIMARY KEY(account_id, connection_id, upstream_id),
 FOREIGN KEY(connection_id, account_id) REFERENCES connections(connection_id, account_id)
);
CREATE TABLE IF NOT EXISTS records (
 entity_id TEXT PRIMARY KEY, account_id TEXT NOT NULL REFERENCES accounts,
 group_key TEXT NOT NULL, revision INTEGER NOT NULL, payload_json TEXT NOT NULL,
 lineage_json TEXT NOT NULL, active INTEGER NOT NULL, UNIQUE(account_id, group_key)
);
CREATE TABLE IF NOT EXISTS policies (
 account_id TEXT PRIMARY KEY REFERENCES accounts, policy_json TEXT NOT NULL
);
'''
