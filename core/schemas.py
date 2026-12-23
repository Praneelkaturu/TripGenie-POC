from datetime import date, datetime
from enum import Enum
from typing import Literal, Optional, Union
from pydantic import BaseModel, Field


class CabinClass(str, Enum):
    ECONOMY = "economy"
    PREMIUM_ECONOMY = "premium_economy"
    BUSINESS = "business"
    FIRST = "first"


class OfferStatus(str, Enum):
    AVAILABLE = "available"
    STALE = "stale"
    UNAVAILABLE = "unavailable"


class Label(str, Enum):
    BEST_OVERALL = "best_overall"
    CHEAPEST = "cheapest"
    MOST_COMFORTABLE = "most_comfortable"
    OVER_BUDGET = "over_budget"


class Airport(BaseModel):
    iata: str
    name: str
    city: str
    country_code: str
    latitude: float
    longitude: float
    timezone: str


class Preferences(BaseModel):
    direct_only: bool = False
    checked_bag: bool = False
    breakfast: bool = False
    free_cancellation: bool = False
    min_stars: Optional[int] = None
    min_rating: Optional[float] = None
    area: Optional[str] = None


class TripRequest(BaseModel):
    origin_iata: str
    destination_iata: str
    start_date: date
    end_date: date
    adults: int
    rooms: int = 1
    flight_budget_inr: int
    hotel_budget_inr: int
    total_limit_inr: Optional[int] = None
    cabin_class: CabinClass = CabinClass.ECONOMY
    preferences: Preferences = Field(default_factory=Preferences)
    raw_request: Optional[str] = None

    @property
    def nights(self) -> int:
        return (self.end_date - self.start_date).days


class FlightOffer(BaseModel):
    offer_id: str
    provider: str
    airlines: list[str]
    flight_numbers: list[str]
    out_depart_at: datetime
    out_arrive_at: datetime
    ret_depart_at: Optional[datetime] = None
    ret_arrive_at: Optional[datetime] = None
    stops: int
    total_minutes: int
    overnight_layovers: int = 0
    price_inr: int
    currency: Literal["INR"] = "INR"
    baggage_note: Optional[str] = None
    booking_token: Optional[str] = None
    departure_token: Optional[str] = None
    booking_url: Optional[str] = None
    checked_at: datetime
    status: OfferStatus = OfferStatus.AVAILABLE


class HotelOffer(BaseModel):
    offer_id: str
    provider: str
    property_token: Optional[str] = None
    name: str
    hotel_class: Optional[int] = None
    overall_rating: Optional[float] = None
    reviews_count: Optional[int] = None
    rating_source: Optional[str] = None
    location_rating: Optional[float] = None
    latitude: Optional[float] = None
    longitude: Optional[float] = None
    amenities: list[str] = []
    nearby: list[str] = []
    breakfast_included: Optional[bool] = None
    free_cancellation: Optional[bool] = None
    rate_per_night_inr: Optional[int] = None
    total_price_inr: int
    total_is_estimated: bool = False
    taxes_included: Literal["yes", "no", "unknown"] = "unknown"
    currency: Literal["INR"] = "INR"
    price_source: Optional[str] = None
    booking_url: Optional[str] = None
    checked_at: datetime
    status: OfferStatus = OfferStatus.AVAILABLE


class WeatherReport(BaseModel):
    kind: Literal["forecast", "climate_estimate"]
    temp_min_c: float
    temp_max_c: float
    rain_mm_per_day: float
    rain_probability_pct: Optional[float] = None
    humidity_pct: Optional[float] = None
    wind_kmh: Optional[float] = None
    alerts: list[str] = []
    suitability_score: int = 0
    confidence: Literal["high", "medium", "low"]
    advice_text: str = ""
    source: str = "open-meteo"
    checked_at: datetime


class AgentEnvelope(BaseModel):
    agent_name: Literal["weather_agent", "flight_agent", "hotel_agent"]
    status: Literal["success", "partial", "failed"]
    search_timestamp: datetime
    currency: Literal["INR"] = "INR"
    data_mode: Literal["live", "mock"]
    results: list[Union[FlightOffer, HotelOffer, WeatherReport]] = []
    summary: str = ""
    warnings: list[str] = []
    source_urls: list[str] = []
    error: Optional[str] = None


class ScoreBreakdown(BaseModel):
    flight_value: float
    hotel_value: float
    flight_convenience: float
    hotel_quality: float
    overall: float
    missing_data: list[str] = []


class Combination(BaseModel):
    flight: FlightOffer
    hotel: HotelOffer
    total_inr: int
    within_budget: bool
    over_budget_inr: int = 0
    scores: Optional[ScoreBreakdown] = None
    rank: Optional[int] = None


class Recommendation(BaseModel):
    combination: Combination
    label: Label
    position: int
    explanation: str = ""
    explanation_source: Literal["ai", "template"] = "template"
