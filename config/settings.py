import os
from dotenv import load_dotenv

load_dotenv()

SERPAPI_KEY: str = os.getenv("SERPAPI_KEY", "")
DATA_MODE: str = os.getenv("DATA_MODE", "mock")

DB_PATH = "data/tripgenie.db"

WEIGHTS = {
    "flight_value": 0.30,
    "hotel_value": 0.30,
    "flight_convenience": 0.20,
    "hotel_quality": 0.20,
    "weather": 0.0,
}

MAX_FLIGHTS = 10
MAX_HOTELS = 10
FLIGHT_FRESH_MINUTES = 30
HOTEL_FRESH_MINUTES = 60
PROVIDER_TIMEOUT_S = 20
PROVIDER_RETRIES = 2
TRIP_RETENTION_DAYS = 90
QUOTA_WARN_AT = 25
AGENT_AI_SUMMARIES = False
FLIGHT_PRICE_IS_TOTAL = True
