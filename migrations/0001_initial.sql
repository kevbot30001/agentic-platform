-- Initial platform schema.
-- Ownership: this database belongs to the platform role only. Agents own their
-- separate databases and must never be granted access here.

CREATE TABLE users (
    id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    oidc_subject text UNIQUE,
    email text,
    display_name text,
    created_at timestamptz NOT NULL DEFAULT now()
);

CREATE TABLE sessions (
    id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    user_id uuid NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    token_hash text NOT NULL UNIQUE,
    csrf_token_hash text NOT NULL,
    user_agent text,
    created_at timestamptz NOT NULL DEFAULT now(),
    last_seen_at timestamptz NOT NULL DEFAULT now(),
    expires_at timestamptz NOT NULL,
    revoked_at timestamptz
);
CREATE INDEX sessions_user_id_idx ON sessions (user_id);
CREATE INDEX sessions_expires_at_idx ON sessions (expires_at);

-- Agent types are implementations (code, image, manifest). A service row is a
-- configured instance of an agent type. One agent type can back many instances
-- with different config revisions, schedules, reports, and Telegram bots.
CREATE TABLE agent_types (
    agent_type text PRIMARY KEY,
    display_name text NOT NULL,
    implementation_version text NOT NULL,
    contract_version text NOT NULL,
    image_ref text,
    image_digest text,
    manifest jsonb NOT NULL,
    created_at timestamptz NOT NULL DEFAULT now(),
    updated_at timestamptz NOT NULL DEFAULT now()
);

CREATE TABLE services (
    id text PRIMARY KEY,
    agent_type text NOT NULL REFERENCES agent_types(agent_type),
    display_name text NOT NULL,
    endpoint text NOT NULL,
    enabled boolean NOT NULL DEFAULT true,
    status text NOT NULL DEFAULT 'registered'
        CHECK (status IN ('registered', 'healthy', 'unhealthy', 'disabled')),
    registered_at timestamptz NOT NULL DEFAULT now(),
    last_seen_at timestamptz,
    updated_at timestamptz NOT NULL DEFAULT now()
);
CREATE INDEX services_agent_type_idx ON services (agent_type);

CREATE TABLE config_revisions (
    service_id text NOT NULL REFERENCES services(id) ON DELETE CASCADE,
    revision integer NOT NULL CHECK (revision >= 1),
    config jsonb NOT NULL,
    config_schema_version text,
    source text NOT NULL DEFAULT 'api'
        CHECK (source IN ('api', 'dashboard', 'yaml_import', 'bootstrap')),
    note text,
    created_by uuid REFERENCES users(id),
    created_at timestamptz NOT NULL DEFAULT now(),
    PRIMARY KEY (service_id, revision)
);

CREATE TABLE runs (
    id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    service_id text NOT NULL REFERENCES services(id),
    operation text NOT NULL,
    state text NOT NULL
        CHECK (state IN ('queued', 'running', 'retrying', 'succeeded', 'failed', 'cancelled', 'timed_out')),
    cancel_requested boolean NOT NULL DEFAULT false,
    cancel_requested_at timestamptz,
    idempotency_key text NOT NULL,
    platform_request_id text,
    config_revision integer NOT NULL,
    config_snapshot jsonb NOT NULL,
    operation_input jsonb NOT NULL DEFAULT '{}'::jsonb,
    collection_window jsonb,
    execution_limits jsonb NOT NULL,
    agent_image_ref text,
    agent_image_digest text,
    agent_contract_version text,
    sdk_version text,
    prompt_version text,
    model_id text,
    model_metadata jsonb,
    agent_run_id text,
    attempt integer NOT NULL DEFAULT 0 CHECK (attempt >= 0),
    error jsonb,
    progress jsonb,
    last_reconciled_at timestamptz,
    created_at timestamptz NOT NULL DEFAULT now(),
    updated_at timestamptz NOT NULL DEFAULT now(),
    started_at timestamptz,
    finished_at timestamptz,
    UNIQUE (service_id, idempotency_key),
    FOREIGN KEY (service_id, config_revision)
        REFERENCES config_revisions (service_id, revision)
);
CREATE INDEX runs_service_created_idx ON runs (service_id, created_at DESC);
CREATE INDEX runs_state_updated_idx ON runs (state, updated_at);
CREATE INDEX runs_platform_request_idx ON runs (platform_request_id);

CREATE TABLE schedules (
    id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    service_id text NOT NULL REFERENCES services(id) ON DELETE CASCADE,
    operation text NOT NULL,
    cron text NOT NULL,
    timezone text NOT NULL,
    enabled boolean NOT NULL DEFAULT true,
    misfire_policy text NOT NULL CHECK (misfire_policy IN ('coalesce', 'skip')),
    overlap_policy text NOT NULL CHECK (overlap_policy IN ('skip', 'queue')),
    max_concurrent_runs integer NOT NULL DEFAULT 1 CHECK (max_concurrent_runs >= 1),
    timeout_seconds integer NOT NULL DEFAULT 1800 CHECK (timeout_seconds >= 1),
    max_attempts integer NOT NULL DEFAULT 3 CHECK (max_attempts >= 1),
    notify_on jsonb NOT NULL DEFAULT '["new_results", "partial_results", "final_failure"]'::jsonb,
    version integer NOT NULL DEFAULT 1 CHECK (version >= 1),
    created_at timestamptz NOT NULL DEFAULT now(),
    updated_at timestamptz NOT NULL DEFAULT now(),
    paused_at timestamptz,
    deleted_at timestamptz
);
CREATE INDEX schedules_service_idx ON schedules (service_id);

-- One row per scheduled occurrence. The unique constraint prevents duplicate
-- occurrences for the same schedule and instant, including across DST changes.
CREATE TABLE schedule_occurrences (
    id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    schedule_id uuid NOT NULL REFERENCES schedules(id) ON DELETE CASCADE,
    scheduled_for timestamptz NOT NULL,
    schedule_version integer NOT NULL CHECK (schedule_version >= 1),
    status text NOT NULL
        CHECK (status IN ('pending_dispatch', 'dispatched', 'skipped_overlap', 'coalesced', 'failed')),
    run_id uuid REFERENCES runs(id),
    dispatch_idempotency_key text NOT NULL UNIQUE,
    coalesced_into_occurrence_id uuid REFERENCES schedule_occurrences(id),
    reason text,
    created_at timestamptz NOT NULL DEFAULT now(),
    dispatched_at timestamptz,
    UNIQUE (schedule_id, scheduled_for)
);
CREATE INDEX schedule_occurrences_due_idx ON schedule_occurrences (status, scheduled_for);

CREATE TABLE reports (
    id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    run_id uuid NOT NULL REFERENCES runs(id),
    service_id text NOT NULL REFERENCES services(id),
    schema_version text NOT NULL,
    outcome text NOT NULL CHECK (outcome IN ('new_results', 'no_new_results', 'partial')),
    title text NOT NULL,
    recap text NOT NULL,
    envelope jsonb NOT NULL,
    checksum_sha256 text NOT NULL,
    revision integer NOT NULL DEFAULT 1 CHECK (revision >= 1),
    supersedes_report_id uuid REFERENCES reports(id),
    is_current boolean NOT NULL DEFAULT true,
    published_at timestamptz NOT NULL DEFAULT now(),
    created_at timestamptz NOT NULL DEFAULT now(),
    UNIQUE (run_id, revision)
);
CREATE INDEX reports_service_published_idx ON reports (service_id, published_at DESC);
CREATE UNIQUE INDEX reports_one_current_per_run ON reports (run_id) WHERE is_current;

CREATE TABLE items (
    id text PRIMARY KEY,
    agent_type text NOT NULL REFERENCES agent_types(agent_type),
    item_type text NOT NULL,
    title text NOT NULL,
    source_url text NOT NULL,
    data jsonb NOT NULL,
    first_seen_at timestamptz NOT NULL DEFAULT now(),
    last_seen_at timestamptz NOT NULL DEFAULT now(),
    updated_at timestamptz NOT NULL DEFAULT now()
);
CREATE INDEX items_agent_type_last_seen_idx ON items (agent_type, last_seen_at DESC);

CREATE TABLE report_items (
    report_id uuid NOT NULL REFERENCES reports(id) ON DELETE CASCADE,
    item_id text NOT NULL REFERENCES items(id),
    position integer NOT NULL CHECK (position >= 0),
    PRIMARY KEY (report_id, item_id)
);
CREATE INDEX report_items_item_idx ON report_items (item_id);

CREATE TABLE item_feedback (
    item_id text NOT NULL REFERENCES items(id) ON DELETE CASCADE,
    user_id uuid NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    state text NOT NULL
        CHECK (state IN ('neutral', 'saved', 'dismissed', 'relevant', 'not_relevant')),
    note text,
    updated_at timestamptz NOT NULL DEFAULT now(),
    PRIMARY KEY (item_id, user_id)
);

-- Transactional outbox: publication and notification intent are committed together.
CREATE TABLE notification_outbox (
    id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    report_id uuid NOT NULL REFERENCES reports(id) ON DELETE RESTRICT,
    service_id text NOT NULL REFERENCES services(id),
    channel text NOT NULL CHECK (channel IN ('telegram')),
    bot_service_id text NOT NULL REFERENCES services(id),
    dedupe_key text NOT NULL UNIQUE,
    payload jsonb NOT NULL,
    status text NOT NULL DEFAULT 'pending'
        CHECK (status IN ('pending', 'in_progress', 'sent', 'failed', 'ambiguous')),
    attempt_count integer NOT NULL DEFAULT 0 CHECK (attempt_count >= 0),
    next_attempt_at timestamptz NOT NULL DEFAULT now(),
    locked_by text,
    locked_until timestamptz,
    telegram_chat_id text,
    telegram_message_id bigint,
    last_error text,
    created_at timestamptz NOT NULL DEFAULT now(),
    updated_at timestamptz NOT NULL DEFAULT now(),
    sent_at timestamptz
);
CREATE INDEX notification_outbox_due_idx ON notification_outbox (status, next_attempt_at);

CREATE TABLE telegram_pairing_codes (
    code_hash text PRIMARY KEY,
    service_id text NOT NULL REFERENCES services(id) ON DELETE CASCADE,
    user_id uuid NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    expires_at timestamptz NOT NULL,
    used_at timestamptz,
    created_at timestamptz NOT NULL DEFAULT now()
);

CREATE TABLE telegram_bindings (
    id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    service_id text NOT NULL REFERENCES services(id) ON DELETE CASCADE,
    telegram_chat_id text NOT NULL,
    telegram_user_id text NOT NULL,
    user_id uuid NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    active boolean NOT NULL DEFAULT true,
    paired_at timestamptz NOT NULL DEFAULT now(),
    UNIQUE (service_id, telegram_chat_id, telegram_user_id)
);

-- One bot identity per configured service instance. Tokens are referenced from
-- mounted secret files; this table stores only the username and secret reference.
CREATE TABLE telegram_bots (
    service_id text PRIMARY KEY REFERENCES services(id) ON DELETE CASCADE,
    bot_username text,
    token_secret_ref text NOT NULL,
    enabled boolean NOT NULL DEFAULT true,
    created_at timestamptz NOT NULL DEFAULT now(),
    updated_at timestamptz NOT NULL DEFAULT now()
);

CREATE TABLE telegram_updates (
    bot_service_id text NOT NULL REFERENCES services(id) ON DELETE CASCADE,
    update_id bigint NOT NULL,
    processed_at timestamptz NOT NULL DEFAULT now(),
    result text,
    PRIMARY KEY (bot_service_id, update_id)
);

CREATE TABLE telegram_bot_state (
    bot_service_id text PRIMARY KEY REFERENCES services(id) ON DELETE CASCADE,
    last_update_id bigint,
    updated_at timestamptz NOT NULL DEFAULT now()
);
