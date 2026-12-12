-- Pi health data for /api/status.
ALTER TABLE receiver_state ADD COLUMN health_json TEXT
  CHECK (health_json IS NULL OR json_valid(health_json));

-- Aircraft positions are public, so any distance to the receiver (or an order
-- based on it) lets the receiver be located. Remove every stored distance.
-- The Pi's own SQLite database keeps the full history; nothing is lost there.
UPDATE passes SET closest_distance_km = NULL, closest_at = NULL;
UPDATE daily_stats SET
  closest_icao = NULL,
  closest_callsign = NULL,
  closest_distance_km = NULL,
  closest_at = NULL;
UPDATE receiver_state SET aircraft_json = '[]';
