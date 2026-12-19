-- Apply as part of the reviewed rollout BEFORE enabling auto_report_recovery.
CREATE TABLE IF NOT EXISTS report_recovery_state (
    order_id integer NOT NULL,
    phase varchar(20) NOT NULL,
    attempts integer NOT NULL DEFAULT 0 CHECK (attempts >= 0),
    last_attempt_at timestamp without time zone,
    last_reason varchar(80),
    alerted_at timestamp without time zone,
    PRIMARY KEY (order_id, phase)
);
