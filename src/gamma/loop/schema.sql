CREATE TABLE IF NOT EXISTS loops (
    id TEXT PRIMARY KEY,
    agent_id TEXT NOT NULL,
    mode TEXT NOT NULL,
    budget_json TEXT NOT NULL,
    continues_from_loop_id TEXT REFERENCES loops(id),
    started_at TEXT DEFAULT CURRENT_TIMESTAMP,
    halt_reason TEXT,
    halted_at TEXT,
    name TEXT,
    task_description TEXT,
    agent_spec_json TEXT,
    eval_batch_json TEXT,
    strategies_json TEXT,
    rubric_json TEXT,
    models_json TEXT,
    style_examples_json TEXT,
    bad_examples_json TEXT,
    values_text TEXT,
    calibration_set_json TEXT,
    paused INTEGER NOT NULL DEFAULT 0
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
    rubric_version_id TEXT,
    council_metadata_json TEXT NOT NULL DEFAULT '{}',
    ts TEXT DEFAULT CURRENT_TIMESTAMP
);

CREATE INDEX IF NOT EXISTS idx_lineage_loop_layer ON lineage_nodes(loop_id, layer);

CREATE TABLE IF NOT EXISTS rubric_versions (
    id TEXT PRIMARY KEY,
    loop_id TEXT NOT NULL REFERENCES loops(id),
    parent_version_id TEXT REFERENCES rubric_versions(id),
    layer_introduced INTEGER NOT NULL,
    criteria_json TEXT NOT NULL,
    generated_from TEXT NOT NULL,
    council_drift_summary_json TEXT,
    created_at TEXT DEFAULT CURRENT_TIMESTAMP
);

CREATE INDEX IF NOT EXISTS idx_rubric_versions_loop ON rubric_versions(loop_id);

CREATE TABLE IF NOT EXISTS pending_directives (
    loop_id TEXT PRIMARY KEY REFERENCES loops(id),
    kind TEXT NOT NULL,
    payload_json TEXT NOT NULL,
    expires_at TEXT NOT NULL,
    created_at TEXT DEFAULT CURRENT_TIMESTAMP
);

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

CREATE TABLE IF NOT EXISTS strategy_proposals (
    id TEXT PRIMARY KEY,
    loop_id TEXT NOT NULL REFERENCES loops(id),
    name TEXT NOT NULL,
    description TEXT NOT NULL,
    authority_score REAL NOT NULL,
    estimated_effort TEXT NOT NULL,
    pseudocode TEXT NOT NULL,
    source_urls_json TEXT NOT NULL,
    status TEXT NOT NULL DEFAULT 'pending',
    created_at TEXT DEFAULT CURRENT_TIMESTAMP
);

CREATE INDEX IF NOT EXISTS idx_strategy_proposals_loop ON strategy_proposals(loop_id);
