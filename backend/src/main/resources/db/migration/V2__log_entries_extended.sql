-- Extend log_entries with format metadata and HTTP fields for Nginx logs

ALTER TABLE log_entries
    ADD COLUMN IF NOT EXISTS raw_line      TEXT,
    ADD COLUMN IF NOT EXISTS format        VARCHAR(50) NOT NULL DEFAULT 'PLAIN',
    ADD COLUMN IF NOT EXISTS source_ip     VARCHAR(50),
    ADD COLUMN IF NOT EXISTS http_method   VARCHAR(10),
    ADD COLUMN IF NOT EXISTS http_path     VARCHAR(2000),
    ADD COLUMN IF NOT EXISTS http_status   INTEGER,
    ADD COLUMN IF NOT EXISTS response_time_ms BIGINT;

-- Additional search indexes
CREATE INDEX IF NOT EXISTS idx_log_entries_level      ON log_entries (level);
CREATE INDEX IF NOT EXISTS idx_log_entries_request_id ON log_entries (request_id);
CREATE INDEX IF NOT EXISTS idx_log_entries_format     ON log_entries (format);
