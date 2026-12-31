CREATE TABLE IF NOT EXISTS app_meta (
    key TEXT PRIMARY KEY,
    value TEXT
);

CREATE TABLE IF NOT EXISTS login_attempts (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    attempted_at TEXT,
    success INTEGER CHECK (success IN (0, 1))
);

CREATE TABLE IF NOT EXISTS airports (
    iata TEXT PRIMARY KEY,
    name TEXT,
    city TEXT,
    country_code TEXT,
    latitude REAL,
    longitude REAL,
    timezone TEXT
);

CREATE TABLE IF NOT EXISTS trips (
    trip_id TEXT PRIMARY KEY,
    created_at TEXT,
    completed_at TEXT,
    status TEXT CHECK (status IN ('pending', 'running', 'completed', 'partial', 'failed')),
    data_mode TEXT CHECK (data_mode IN ('live', 'mock')),
    raw_request TEXT,
    origin_iata TEXT,
    destination_iata TEXT,
    start_date TEXT,
    end_date TEXT,
    nights INTEGER,
    adults INTEGER,
    rooms INTEGER,
    cabin_class TEXT DEFAULT 'economy',
    flight_budget_inr INTEGER CHECK (flight_budget_inr IS NULL OR flight_budget_inr > 0),
    hotel_budget_inr INTEGER CHECK (hotel_budget_inr IS NULL OR hotel_budget_inr > 0),
    total_limit_inr INTEGER,
    preferences_json TEXT,
    duration_ms INTEGER,
    FOREIGN KEY (origin_iata) REFERENCES airports(iata),
    FOREIGN KEY (destination_iata) REFERENCES airports(iata)
);

CREATE TABLE IF NOT EXISTS agent_runs (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    trip_id TEXT NOT NULL,
    agent_name TEXT,
    status TEXT CHECK (status IN ('success', 'partial', 'failed')),
    attempts INTEGER,
    started_at TEXT,
    finished_at TEXT,
    result_count INTEGER,
    warnings_json TEXT,
    error_message TEXT,
    FOREIGN KEY (trip_id) REFERENCES trips(trip_id) ON DELETE CASCADE
);

CREATE TABLE IF NOT EXISTS weather_reports (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    trip_id TEXT NOT NULL,
    kind TEXT CHECK (kind IN ('forecast', 'climate_estimate')),
    temp_min_c REAL,
    temp_max_c REAL,
    rain_mm_per_day REAL,
    rain_probability_pct REAL,
    humidity_pct REAL,
    wind_kmh REAL,
    alerts_json TEXT,
    suitability_score INTEGER CHECK (suitability_score IS NULL OR suitability_score BETWEEN 0 AND 100),
    confidence TEXT CHECK (confidence IN ('high', 'medium', 'low')),
    advice_text TEXT,
    source TEXT,
    checked_at TEXT,
    FOREIGN KEY (trip_id) REFERENCES trips(trip_id) ON DELETE CASCADE
);

CREATE TABLE IF NOT EXISTS flight_offers (
    offer_id TEXT NOT NULL,
    trip_id TEXT NOT NULL,
    provider TEXT,
    airlines TEXT,
    flight_numbers TEXT,
    out_depart_at TEXT,
    out_arrive_at TEXT,
    ret_depart_at TEXT,
    ret_arrive_at TEXT,
    stops INTEGER,
    total_minutes INTEGER,
    layovers_json TEXT,
    price_inr INTEGER,
    baggage_note TEXT,
    extensions_json TEXT,
    booking_token TEXT,
    departure_token TEXT,
    booking_url TEXT,
    checked_at TEXT,
    status TEXT CHECK (status IN ('available', 'stale', 'unavailable')),
    FOREIGN KEY (trip_id) REFERENCES trips(trip_id) ON DELETE CASCADE,
    PRIMARY KEY (trip_id, offer_id)
);

CREATE TABLE IF NOT EXISTS hotel_offers (
    offer_id TEXT NOT NULL,
    trip_id TEXT NOT NULL,
    provider TEXT,
    property_token TEXT,
    name TEXT,
    hotel_class INTEGER,
    overall_rating REAL,
    reviews_count INTEGER,
    rating_source TEXT,
    location_rating REAL,
    latitude REAL,
    longitude REAL,
    nearby_json TEXT,
    amenities_json TEXT,
    breakfast_included INTEGER CHECK (breakfast_included IN (0, 1) OR breakfast_included IS NULL),
    free_cancellation INTEGER CHECK (free_cancellation IN (0, 1) OR free_cancellation IS NULL),
    rate_per_night_inr INTEGER,
    total_price_inr INTEGER,
    total_is_estimated INTEGER CHECK (total_is_estimated IN (0, 1) OR total_is_estimated IS NULL),
    taxes_included TEXT CHECK (taxes_included IN ('yes', 'no', 'unknown') OR taxes_included IS NULL),
    price_source TEXT,
    booking_url TEXT,
    checked_at TEXT,
    status TEXT CHECK (status IN ('available', 'stale', 'unavailable')),
    FOREIGN KEY (trip_id) REFERENCES trips(trip_id) ON DELETE CASCADE,
    PRIMARY KEY (trip_id, offer_id)
);

CREATE TABLE IF NOT EXISTS combinations (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    trip_id TEXT NOT NULL,
    flight_offer_id TEXT NOT NULL,
    hotel_offer_id TEXT NOT NULL,
    total_inr INTEGER,
    within_budget INTEGER CHECK (within_budget IN (0, 1)),
    over_budget_inr INTEGER,
    score_flight_value REAL,
    score_hotel_value REAL,
    score_flight_convenience REAL,
    score_hotel_quality REAL,
    overall_score REAL,
    missing_data_json TEXT,
    rank INTEGER,
    FOREIGN KEY (trip_id) REFERENCES trips(trip_id) ON DELETE CASCADE,
    FOREIGN KEY (trip_id, flight_offer_id) REFERENCES flight_offers(trip_id, offer_id) ON DELETE CASCADE,
    FOREIGN KEY (trip_id, hotel_offer_id) REFERENCES hotel_offers(trip_id, offer_id) ON DELETE CASCADE
);

CREATE TABLE IF NOT EXISTS recommendations (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    trip_id TEXT NOT NULL,
    combination_id INTEGER,
    label TEXT CHECK (label IN ('best_overall', 'cheapest', 'most_comfortable', 'over_budget')),
    position INTEGER,
    explanation TEXT,
    explanation_source TEXT CHECK (explanation_source IN ('ai', 'template')),
    shown_at TEXT,
    FOREIGN KEY (trip_id) REFERENCES trips(trip_id) ON DELETE CASCADE,
    FOREIGN KEY (combination_id) REFERENCES combinations(id) ON DELETE CASCADE
);

CREATE TABLE IF NOT EXISTS provider_calls (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    trip_id TEXT,
    provider TEXT,
    endpoint TEXT,
    request_hash TEXT,
    http_status INTEGER,
    from_cache INTEGER CHECK (from_cache IN (0, 1)),
    counts_against_quota INTEGER CHECK (counts_against_quota IN (0, 1)),
    duration_ms INTEGER,
    called_at TEXT,
    error_message TEXT,
    FOREIGN KEY (trip_id) REFERENCES trips(trip_id) ON DELETE SET NULL
);

CREATE TABLE IF NOT EXISTS api_cache (
    request_hash TEXT PRIMARY KEY,
    provider TEXT,
    params_json TEXT,
    response_json TEXT,
    fetched_at TEXT,
    expires_at TEXT
);

CREATE TABLE IF NOT EXISTS llm_calls (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    trip_id TEXT,
    purpose TEXT,
    model TEXT,
    prompt_chars INTEGER,
    response_chars INTEGER,
    duration_ms INTEGER,
    valid_output INTEGER,
    retried INTEGER,
    used_fallback INTEGER CHECK (used_fallback IN (0, 1)),
    created_at TEXT,
    FOREIGN KEY (trip_id) REFERENCES trips(trip_id) ON DELETE SET NULL
);

CREATE INDEX IF NOT EXISTS idx_flight_offers_trip_id
    ON flight_offers(trip_id);

CREATE INDEX IF NOT EXISTS idx_hotel_offers_trip_id
    ON hotel_offers(trip_id);

CREATE INDEX IF NOT EXISTS idx_combinations_trip_rank
    ON combinations(trip_id, rank);

CREATE INDEX IF NOT EXISTS idx_provider_calls_called_at
    ON provider_calls(called_at);

CREATE INDEX IF NOT EXISTS idx_api_cache_expires_at
    ON api_cache(expires_at);

CREATE INDEX IF NOT EXISTS idx_airports_city
    ON airports(city);
