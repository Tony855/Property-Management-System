# Utility meter reading integrity

- Each meter reading is serialized by locking its utility_meters row with SELECT FOR UPDATE.
- A reading date must be strictly later than the most recent accepted reading date for that meter.
- A reading value cannot be lower than the most recent accepted value. Meter replacement/reset is not inferred; it requires a separately audited meter-replacement workflow.
- Reading, generated invoice, and last_reading update commit in one database transaction. Any validation or persistence error rolls back all three.
- PostgreSQL enforces a unique (meter_id, reading_date) key as a final duplicate barrier.
- Migration 0005_utility_reading_integrity refuses to proceed if legacy duplicate meter/date records exist. It reports sample keys and never deletes or rewrites billing data. Operators must reconcile those records explicitly before retrying.
- There is currently no utility-reading correction/refund endpoint. Corrections must not be implemented by editing or deleting historical readings; a separate audited adjustment/credit-note workflow is required.
