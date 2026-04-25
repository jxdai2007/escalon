CREATE TABLE IF NOT EXISTS loops (
    id TEXT PRIMARY KEY,
    agent_id TEXT NOT NULL,
    mode TEXT NOT NULL,
    budget_json TEXT NOT NULL,
    continues_from_loop_id TEXT REFERENCES loops(id),
    started_at TEXT DEFAULT CURRENT_TIMESTAMP,
    halt_reason TEXT,
    halted_at TEXT
);

CREATE TABLE IF NOT EXISTS lineage_nodes (
    id TEXT PRIMARY KEY,
    loop_id TEXT NOT NULL REFERENCES loops(id),
    parent_id TEXT REFERENCES lineage_nodes(id),
    version_json TEXT NOT NULL,
    score REAL NOT NULL,
    delta_from_parent REAL NOT NULL,
    strategy TEXT,
    target TEXT,
    rationale TEXT,
    source TEXT,
    failure_reason TEXT,
    accepted INTEGER NOT NULL,
    layer INTEGER NOT NULL,
    diff_json TEXT NOT NULL,
    per_criterion_json TEXT NOT NULL,
    eval_metadata_json TEXT NOT NULL DEFAULT '{}',
    ts TEXT DEFAULT CURRENT_TIMESTAMP
);

CREATE INDEX IF NOT EXISTS idx_lineage_loop_layer ON lineage_nodes(loop_id, layer);

CREATE TABLE IF NOT EXISTS events (
    loop_id TEXT NOT NULL REFERENCES loops(id),
    sequence_id INTEGER NOT NULL,
    ts TEXT DEFAULT CURRENT_TIMESTAMP,
    kind TEXT NOT NULL,
    data_json TEXT NOT NULL,
    PRIMARY KEY (loop_id, sequence_id)
);

CREATE TABLE IF NOT EXISTS traces (
    id TEXT PRIMARY KEY,
    lineage_node_id TEXT NOT NULL REFERENCES lineage_nodes(id),
    example_idx INTEGER NOT NULL,
    input_json TEXT NOT NULL,
    output TEXT,
    trace_json TEXT NOT NULL,
    error TEXT,
    rubric_score REAL
);
