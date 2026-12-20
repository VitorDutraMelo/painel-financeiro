-- Banco publicado na versão 3, antes da segunda corretora. Usado só para testar a atualização.
CREATE TABLE rate_limits (
    "key" VARCHAR(64) NOT NULL,
    reset_at BIGINT NOT NULL,
    count INTEGER NOT NULL,
    PRIMARY KEY ("key")
);
CREATE TABLE used_invites (
    code_hash VARCHAR(64) NOT NULL,
    used_at BIGINT NOT NULL,
    PRIMARY KEY (code_hash)
);
CREATE TABLE users (
    id CHAR(32) NOT NULL,
    name VARCHAR(80) NOT NULL,
    email VARCHAR(254) NOT NULL,
    password_hash VARCHAR(255) NOT NULL,
    email_verified_at BIGINT,
    invited_at BIGINT,
    is_admin BOOLEAN DEFAULT 0 NOT NULL,
    timezone VARCHAR(64) NOT NULL,
    display_currency VARCHAR(3),
    notification_prefs JSON NOT NULL,
    created_at BIGINT NOT NULL,
    PRIMARY KEY (id),
    UNIQUE (email)
);
CREATE TABLE acceptances (
    user_id CHAR(32) NOT NULL,
    kind VARCHAR(10) NOT NULL,
    version VARCHAR(20) NOT NULL,
    accepted_at BIGINT NOT NULL,
    PRIMARY KEY (user_id, kind, version),
    FOREIGN KEY(user_id) REFERENCES users (id) ON DELETE CASCADE
);
CREATE TABLE balance_snapshots (
    id CHAR(32) NOT NULL,
    user_id CHAR(32) NOT NULL,
    taken_at BIGINT NOT NULL,
    total BIGINT NOT NULL,
    available BIGINT NOT NULL,
    PRIMARY KEY (id),
    FOREIGN KEY(user_id) REFERENCES users (id) ON DELETE CASCADE
);
CREATE INDEX ix_snapshots_user_at ON balance_snapshots (user_id, taken_at);
CREATE TABLE cash_movements (
    id CHAR(32) NOT NULL,
    user_id CHAR(32) NOT NULL,
    kind VARCHAR(10) NOT NULL,
    amount BIGINT NOT NULL,
    currency VARCHAR(3) NOT NULL,
    occurred_at BIGINT NOT NULL,
    note VARCHAR(140) NOT NULL,
    PRIMARY KEY (id),
    CONSTRAINT ck_movement_kind CHECK (kind in ('deposit','withdrawal')),
    CONSTRAINT ck_movement_amount CHECK (amount > 0),
    FOREIGN KEY(user_id) REFERENCES users (id) ON DELETE CASCADE
);
CREATE INDEX ix_cash_movements_user_id ON cash_movements (user_id);
CREATE TABLE connections (
    user_id CHAR(32) NOT NULL,
    status VARCHAR(24) NOT NULL,
    balance_id VARCHAR(40),
    currency VARCHAR(3),
    available BIGINT,
    open_positions_known BOOLEAN NOT NULL,
    rejected_count INTEGER NOT NULL,
    last_sync_at BIGINT,
    synced_until BIGINT,
    last_heartbeat_at BIGINT,
    last_error VARCHAR(40),
    pending_command VARCHAR(12),
    data_version INTEGER DEFAULT '0' NOT NULL,
    risk_version INTEGER DEFAULT '0' NOT NULL,
    PRIMARY KEY (user_id),
    FOREIGN KEY(user_id) REFERENCES users (id) ON DELETE CASCADE
);
CREATE TABLE devices (
    id CHAR(32) NOT NULL,
    user_id CHAR(32) NOT NULL,
    name VARCHAR(80) NOT NULL,
    token_hash VARCHAR(64) NOT NULL,
    created_at BIGINT NOT NULL,
    PRIMARY KEY (id),
    FOREIGN KEY(user_id) REFERENCES users (id) ON DELETE CASCADE,
    UNIQUE (token_hash)
);
CREATE INDEX ix_devices_user_id ON devices (user_id);
CREATE TABLE email_tokens (
    id CHAR(32) NOT NULL,
    user_id CHAR(32) NOT NULL,
    kind VARCHAR(10) NOT NULL,
    token_hash VARCHAR(64) NOT NULL,
    expires_at BIGINT NOT NULL,
    used_at BIGINT,
    PRIMARY KEY (id),
    FOREIGN KEY(user_id) REFERENCES users (id) ON DELETE CASCADE,
    UNIQUE (token_hash)
);
CREATE INDEX ix_email_tokens_user_id ON email_tokens (user_id);
CREATE TABLE invites (
    id CHAR(32) NOT NULL,
    created_by CHAR(32) NOT NULL,
    label VARCHAR(60) NOT NULL,
    code_hash VARCHAR(64) NOT NULL,
    created_at BIGINT NOT NULL,
    expires_at BIGINT NOT NULL,
    used_at BIGINT,
    PRIMARY KEY (id),
    FOREIGN KEY(created_by) REFERENCES users (id) ON DELETE CASCADE,
    UNIQUE (code_hash)
);
CREATE INDEX ix_invites_created_by ON invites (created_by);
CREATE TABLE notifications (
    id CHAR(32) NOT NULL,
    user_id CHAR(32) NOT NULL,
    kind VARCHAR(24) NOT NULL,
    title VARCHAR(120) NOT NULL,
    body VARCHAR(400) NOT NULL,
    dedupe_key VARCHAR(120) NOT NULL,
    created_at BIGINT NOT NULL,
    read_at BIGINT,
    PRIMARY KEY (id),
    CONSTRAINT uq_notification_dedupe UNIQUE (user_id, dedupe_key),
    FOREIGN KEY(user_id) REFERENCES users (id) ON DELETE CASCADE
);
CREATE INDEX ix_notifications_user_created ON notifications (user_id, created_at);
CREATE TABLE pairing_codes (
    user_id CHAR(32) NOT NULL,
    code_hash VARCHAR(64) NOT NULL,
    expires_at BIGINT NOT NULL,
    PRIMARY KEY (user_id),
    FOREIGN KEY(user_id) REFERENCES users (id) ON DELETE CASCADE,
    UNIQUE (code_hash)
);
CREATE TABLE risk_settings (
    user_id CHAR(32) NOT NULL,
    daily_profit_goal BIGINT,
    daily_loss_limit BIGINT,
    weekly_loss_limit BIGINT,
    monthly_loss_limit BIGINT,
    consecutive_losses_limit INTEGER,
    exposure_limit BIGINT,
    daily_trades_limit INTEGER,
    PRIMARY KEY (user_id),
    FOREIGN KEY(user_id) REFERENCES users (id) ON DELETE CASCADE
);
CREATE TABLE sessions (
    id CHAR(32) NOT NULL,
    user_id CHAR(32) NOT NULL,
    token_hash VARCHAR(64) NOT NULL,
    csrf_token VARCHAR(64) NOT NULL,
    user_agent VARCHAR(200) NOT NULL,
    created_at BIGINT NOT NULL,
    last_seen_at BIGINT NOT NULL,
    expires_at BIGINT NOT NULL,
    PRIMARY KEY (id),
    FOREIGN KEY(user_id) REFERENCES users (id) ON DELETE CASCADE,
    UNIQUE (token_hash)
);
CREATE INDEX ix_sessions_user_id ON sessions (user_id);
CREATE TABLE trades (
    id CHAR(32) NOT NULL,
    user_id CHAR(32) NOT NULL,
    balance_id VARCHAR(40) NOT NULL,
    external_id VARCHAR(80) NOT NULL,
    instrument_type VARCHAR(32) NOT NULL,
    asset VARCHAR(80) NOT NULL,
    direction VARCHAR(10),
    currency VARCHAR(3) NOT NULL,
    invested BIGINT NOT NULL,
    returned BIGINT,
    net_pnl BIGINT,
    fees BIGINT,
    opened_at BIGINT NOT NULL,
    closed_at BIGINT,
    status VARCHAR(8) NOT NULL,
    is_otc BOOLEAN,
    imported_at BIGINT NOT NULL,
    PRIMARY KEY (id),
    CONSTRAINT uq_trade_origin UNIQUE (user_id, balance_id, instrument_type, external_id),
    CONSTRAINT ck_trade_status CHECK (status in ('open','closed')),
    CONSTRAINT ck_trade_closed_complete CHECK (status = 'open' or (closed_at is not null and net_pnl is not null)),
    FOREIGN KEY(user_id) REFERENCES users (id) ON DELETE CASCADE
);
CREATE INDEX ix_trades_open ON trades (user_id) WHERE status = 'open';
CREATE INDEX ix_trades_user_closed ON trades (user_id, closed_at);
