SCHEMA = '''
CREATE TABLE IF NOT EXISTS metadata (version INTEGER NOT NULL);
INSERT INTO metadata SELECT 2 WHERE NOT EXISTS (SELECT 1 FROM metadata);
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

# Index unified outputs by channel record and stable child key.
SCHEMA += '''
CREATE TABLE IF NOT EXISTS channel_records (
 account_id TEXT NOT NULL, connection_id TEXT NOT NULL, channel_record_id TEXT NOT NULL,
 resource TEXT NOT NULL, revision_id INTEGER NOT NULL, acquisition_sequence INTEGER NOT NULL,
 integrator_version TEXT NOT NULL, rule TEXT NOT NULL, rule_version TEXT NOT NULL,
 disposition TEXT NOT NULL, archive_id TEXT NOT NULL, payload_hash TEXT NOT NULL,
 PRIMARY KEY(account_id,channel_record_id),
 FOREIGN KEY(connection_id,account_id) REFERENCES connections(connection_id,account_id)
);
CREATE INDEX IF NOT EXISTS channel_records_connection ON channel_records(connection_id,account_id);
CREATE TABLE IF NOT EXISTS channel_integration_receipts (
 account_id TEXT NOT NULL, connection_id TEXT NOT NULL, revision_id INTEGER NOT NULL,
 integrator_version TEXT NOT NULL, disposition TEXT NOT NULL, rule TEXT, rule_version TEXT,
 PRIMARY KEY(account_id,connection_id,revision_id,integrator_version),
 FOREIGN KEY(connection_id,account_id) REFERENCES connections(connection_id,account_id)
);
CREATE TABLE IF NOT EXISTS unified_records (
 entity_id TEXT PRIMARY KEY, account_id TEXT NOT NULL, channel_record_id TEXT NOT NULL,
 child_key TEXT NOT NULL, entity_type TEXT NOT NULL, revision INTEGER NOT NULL, active INTEGER NOT NULL,
 start TEXT, end TEXT, reporting_date TEXT, payload_json TEXT NOT NULL,
 field_states_json TEXT NOT NULL, lineage_json TEXT NOT NULL,
 UNIQUE(account_id,channel_record_id,child_key),
 FOREIGN KEY(account_id,channel_record_id) REFERENCES channel_records(account_id,channel_record_id) ON DELETE CASCADE
);
CREATE INDEX IF NOT EXISTS unified_query ON unified_records(account_id,entity_type,entity_id);
CREATE INDEX IF NOT EXISTS unified_source_records ON unified_records(account_id,channel_record_id,entity_id);
'''

# Additive tables for the v3 health model. A channel reset cascades to all
# candidates and to the field rows anchored to them.
SCHEMA += '''
CREATE TABLE IF NOT EXISTS profile_candidates (
 account_id TEXT NOT NULL, channel_record_id TEXT NOT NULL, name TEXT NOT NULL,
 child_key TEXT NOT NULL, observed_at TEXT NOT NULL, state TEXT NOT NULL,
 value_json TEXT NOT NULL, evidence_json TEXT NOT NULL,
 PRIMARY KEY(account_id,channel_record_id,name,child_key),
 FOREIGN KEY(account_id,channel_record_id) REFERENCES channel_records ON DELETE CASCADE
);
CREATE INDEX IF NOT EXISTS candidate_time ON profile_candidates(account_id,name,observed_at DESC);
CREATE INDEX IF NOT EXISTS candidate_revision ON profile_candidates(
 account_id,channel_record_id,json_extract(evidence_json,'$.channel_revision_id'));
CREATE TABLE IF NOT EXISTS profile_fields (
 account_id TEXT NOT NULL, name TEXT NOT NULL, channel_record_id TEXT NOT NULL, child_key TEXT NOT NULL,
 value_json TEXT NOT NULL, details_json TEXT NOT NULL,
 PRIMARY KEY(account_id,name),
 FOREIGN KEY(account_id,channel_record_id,name,child_key) REFERENCES profile_candidates ON DELETE CASCADE
);
CREATE TABLE IF NOT EXISTS pressure_members (
 account_id TEXT NOT NULL, channel_record_id TEXT NOT NULL, role TEXT NOT NULL,
 member_record_id TEXT NOT NULL, entity_id TEXT NOT NULL, conversion TEXT NOT NULL,
 PRIMARY KEY(account_id,channel_record_id,role), UNIQUE(account_id,member_record_id),
 FOREIGN KEY(account_id,channel_record_id) REFERENCES channel_records ON DELETE CASCADE
);
CREATE TABLE IF NOT EXISTS sleep_inputs (
 account_id TEXT NOT NULL, connection_id TEXT NOT NULL, entity_id TEXT NOT NULL,
 native_source TEXT, kind TEXT NOT NULL, start TEXT, end TEXT, explicit_id TEXT, parent_id TEXT,
 original_json TEXT NOT NULL,
 PRIMARY KEY(account_id,entity_id),
 FOREIGN KEY(connection_id,account_id) REFERENCES connections(connection_id,account_id),
 FOREIGN KEY(entity_id) REFERENCES unified_records(entity_id) ON DELETE CASCADE,
 FOREIGN KEY(account_id,parent_id) REFERENCES sleep_inputs(account_id,entity_id) DEFERRABLE INITIALLY DEFERRED
);
CREATE UNIQUE INDEX IF NOT EXISTS sleep_entity ON sleep_inputs(entity_id);
CREATE INDEX IF NOT EXISTS sleep_range ON sleep_inputs(account_id,connection_id,native_source,kind,start,end);
CREATE INDEX IF NOT EXISTS sleep_parent ON sleep_inputs(account_id,parent_id,entity_id);
CREATE INDEX IF NOT EXISTS sleep_explicit ON sleep_inputs(account_id,explicit_id);
'''
