ALTER TABLE agents ADD COLUMN expires_at INTEGER;
ALTER TABLE agents ADD COLUMN expired_at TEXT;
UPDATE agents SET expires_at=CAST(strftime('%s', created_at) AS INTEGER)+86400 WHERE expires_at IS NULL;
