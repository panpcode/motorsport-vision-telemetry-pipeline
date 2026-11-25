-- Remember the last 1000 inserts, so the ingester can retry a batch with the same
-- insert_deduplication_token without writing it twice.
ALTER TABLE motorsport.telemetry MODIFY SETTING non_replicated_deduplication_window = 1000;
ALTER TABLE motorsport.cv_events MODIFY SETTING non_replicated_deduplication_window = 1000;
