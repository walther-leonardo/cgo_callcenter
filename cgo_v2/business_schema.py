"""M4 local-only schemas. These statements are never sent to any external source."""
CONFIG = """
CREATE TABLE monthly_targets (
    id INTEGER PRIMARY KEY, unit TEXT NOT NULL CHECK(unit IN ('autos','motos')),
    agent_id INTEGER NOT NULL REFERENCES agents(id), month TEXT NOT NULL, amount TEXT NOT NULL,
    reason TEXT NOT NULL, actor_user_id INTEGER NOT NULL REFERENCES users(id), created_at INTEGER NOT NULL
);
CREATE INDEX monthly_targets_latest ON monthly_targets(unit,agent_id,month,id);
CREATE TABLE target_reductions (
    id INTEGER PRIMARY KEY, unit TEXT NOT NULL CHECK(unit IN ('autos','motos')),
    agent_id INTEGER REFERENCES agents(id), from_date TEXT NOT NULL, to_date TEXT NOT NULL,
    fraction TEXT NOT NULL, kind TEXT NOT NULL, reason TEXT NOT NULL,
    actor_user_id INTEGER NOT NULL REFERENCES users(id), created_at INTEGER NOT NULL,
    supersedes_id INTEGER REFERENCES target_reductions(id)
);
CREATE TABLE commission_policies (
    id INTEGER PRIMARY KEY, unit TEXT NOT NULL CHECK(unit IN ('autos','motos')), month TEXT NOT NULL,
    expression TEXT NOT NULL, base_incentive TEXT NOT NULL, money_rounding TEXT NOT NULL,
    eligible_services_json TEXT NOT NULL, reason TEXT NOT NULL,
    actor_user_id INTEGER NOT NULL REFERENCES users(id), created_at INTEGER NOT NULL
);
"""
UNIT = """
CREATE TABLE commission_calculations (
    id INTEGER PRIMARY KEY, agent_id INTEGER NOT NULL, month TEXT NOT NULL,
    amount_cents INTEGER, policy_version INTEGER, target_version INTEGER,
    reconciled_at TEXT, unresolved_conflicts INTEGER NOT NULL, coverage_verified INTEGER NOT NULL,
    input_version TEXT NOT NULL, created_at INTEGER NOT NULL
);
CREATE INDEX commission_calculations_latest ON commission_calculations(agent_id,month,id);
CREATE TABLE commission_closings (
    id INTEGER PRIMARY KEY, agent_id INTEGER NOT NULL, month TEXT NOT NULL,
    approved_cents INTEGER NOT NULL, calculation_id INTEGER NOT NULL REFERENCES commission_calculations(id),
    actor_user_id INTEGER NOT NULL, closed_at TEXT NOT NULL, UNIQUE(agent_id,month)
);
CREATE TRIGGER closing_no_update BEFORE UPDATE ON commission_closings BEGIN SELECT RAISE(ABORT,'Immutable closing'); END;
CREATE TRIGGER closing_no_delete BEFORE DELETE ON commission_closings BEGIN SELECT RAISE(ABORT,'Immutable closing'); END;
CREATE TABLE commission_adjustments (
    id INTEGER PRIMARY KEY, closing_id INTEGER NOT NULL REFERENCES commission_closings(id),
    calculation_id INTEGER NOT NULL REFERENCES commission_calculations(id),
    difference_cents INTEGER NOT NULL, recalculated_cents INTEGER NOT NULL, balance_cents INTEGER NOT NULL,
    status TEXT NOT NULL CHECK(status IN ('pending','approved','rejected','superseded')),
    reason TEXT NOT NULL, created_at INTEGER NOT NULL, decision_user_id INTEGER, decided_at INTEGER
);
CREATE TABLE business_events (
    id INTEGER PRIMARY KEY, actor_user_id INTEGER, action TEXT NOT NULL, subject TEXT NOT NULL,
    detail_json TEXT NOT NULL, occurred_at INTEGER NOT NULL, confidential INTEGER NOT NULL DEFAULT 1
);
"""
