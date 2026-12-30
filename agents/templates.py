from core.schemas import (
    FlightOffer,
    HotelOffer,
    Recommendation,
    WeatherReport,
)


def _unknown(value) -> str:
    return "unknown" if value is None else str(value)


def _inr(value) -> str:
    if value is None:
        return "unknown"
    return f"INR {value:,}"


def _yes_no(value) -> str:
    if value is None:
        return "unknown"
    return "yes" if value else "no"


def weather_summary(r: WeatherReport) -> str:
    return (
        f"Weather: {r.temp_min_c} to {r.temp_max_c} C; "
        f"rain {_unknown(r.rain_mm_per_day)} mm/day; "
        f"score {r.suitability_score}/100."
    )


def flight_summary(f: FlightOffer) -> str:
    return (
        f"{', '.join(f.airlines)}: {_inr(f.price_inr)}; "
        f"{f.stops} stop(s); "
        f"{f.total_minutes} minutes; "
        f"baggage: {_unknown(f.baggage_note)}."
    )


def hotel_summary(h: HotelOffer) -> str:
    total_text = "estimated total" if h.total_is_estimated else "total"

    return (
        f"{h.name}: {_inr(h.total_price_inr)} {total_text}; "
        f"rating {_unknown(h.overall_rating)}; "
        f"stars {_unknown(h.hotel_class)}; "
        f"breakfast: {_yes_no(h.breakfast_included)}; "
        f"taxes included: {_unknown(h.taxes_included)}."
    )


def pair_explanation(rec: Recommendation) -> str:
    combination = rec.combination

    return (
        f"{rec.label.value.replace('_', ' ').title()}: "
        f"total {_inr(combination.total_inr)}; "
        f"{combination.flight.stops} stop(s); "
        f"hotel rated {_unknown(combination.hotel.overall_rating)}."
    )
