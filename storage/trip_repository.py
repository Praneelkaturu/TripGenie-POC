import json
import sqlite3
from datetime import datetime, timezone
from typing import Optional

from core.schemas import (
    TripRequest,
    AgentEnvelope,
    WeatherReport,
    FlightOffer,
    HotelOffer,
    Combination,
    Recommendation,
)


def save_trip(
    conn: sqlite3.Connection,
    trip_id: str,
    req: TripRequest,
    status: str,
    data_mode: str,
) -> None:
    """Save a trip request and its initial metadata."""
    created_at = datetime.now(timezone.utc).isoformat()

    conn.execute(
        """
        INSERT INTO trips (
            trip_id, created_at, status, data_mode, raw_request,
            origin_iata, destination_iata, start_date, end_date,
            nights, adults, rooms, cabin_class,
            flight_budget_inr, hotel_budget_inr, total_limit_inr,
            preferences_json
        )
        VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        """,
        (
            trip_id,
            created_at,
            status,
            data_mode,
            req.raw_request,
            req.origin_iata,
            req.destination_iata,
            req.start_date.isoformat(),
            req.end_date.isoformat(),
            req.nights,
            req.adults,
            req.rooms,
            req.cabin_class.value,
            req.flight_budget_inr,
            req.hotel_budget_inr,
            req.total_limit_inr,
            json.dumps(req.preferences.model_dump()),
        ),
    )
    conn.commit()

def update_trip_status(
    conn: sqlite3.Connection,
    trip_id: str,
    status: str,
    duration_ms: Optional[int] = None,
) -> None:
    """Update trip status and optional execution duration."""
    conn.execute(
        """
        UPDATE trips
        SET status = ?, duration_ms = ?,
            completed_at = CASE
                WHEN ? IN ('completed', 'partial', 'failed')
                THEN ?
                ELSE completed_at
            END
        WHERE trip_id = ?
        """,
        (
            status,
            duration_ms,
            status,
            datetime.now(timezone.utc).isoformat(),
            trip_id,
        ),
    )
    conn.commit()

def save_agent_run(
    conn: sqlite3.Connection,
    trip_id: str,
    env: AgentEnvelope,
    attempts: int,
    started_at: datetime,
    finished_at: datetime,
) -> None:
    """Save an agent execution record."""
    conn.execute(
        """
        INSERT INTO agent_runs (
            trip_id, agent_name, status, attempts,
            started_at, finished_at, result_count,
            warnings_json, error_message
        )
        VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
        """,
        (
            trip_id,
            env.agent_name,
            env.status,
            attempts,
            started_at.isoformat(),
            finished_at.isoformat(),
            len(env.results),
            json.dumps(env.warnings),
            env.error,
        ),
    )
    conn.commit()

def save_weather(
    conn: sqlite3.Connection,
    trip_id: str,
    report: WeatherReport,
) -> None:
    """Save weather report for a trip."""
    conn.execute(
        """
        INSERT INTO weather_reports (
            trip_id, kind, temp_min_c, temp_max_c,
            rain_mm_per_day, rain_probability_pct,
            humidity_pct, wind_kmh, alerts_json,
            suitability_score, confidence, advice_text,
            source, checked_at
        )
        VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        """,
        (
            trip_id,
            report.kind,
            report.temp_min_c,
            report.temp_max_c,
            report.rain_mm_per_day,
            report.rain_probability_pct,
            report.humidity_pct,
            report.wind_kmh,
            json.dumps(report.alerts),
            report.suitability_score,
            report.confidence,
            report.advice_text,
            report.source,
            report.checked_at.isoformat(),
        ),
    )
    conn.commit()

def save_offers(
    conn: sqlite3.Connection,
    trip_id: str,
    flights: list[FlightOffer],
    hotels: list[HotelOffer],
) -> None:
    """Save flight and hotel offers."""
    with conn:
        for flight in flights:
            conn.execute(
                """
                INSERT INTO flight_offers (
                    offer_id, trip_id, provider, airlines,
                    flight_numbers, out_depart_at, out_arrive_at,
                    ret_depart_at, ret_arrive_at, stops,
                    total_minutes, layovers_json, price_inr,
                    baggage_note, booking_token, departure_token,
                    booking_url, checked_at, status
                )
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    flight.offer_id, trip_id, flight.provider,
                    json.dumps(flight.airlines),
                    json.dumps(flight.flight_numbers),
                    flight.out_depart_at.isoformat(),
                    flight.out_arrive_at.isoformat(),
                    flight.ret_depart_at.isoformat() if flight.ret_depart_at else None,
                    flight.ret_arrive_at.isoformat() if flight.ret_arrive_at else None,
                    flight.stops, flight.total_minutes,
                    json.dumps({"overnight_layovers": flight.overnight_layovers}),
                    flight.price_inr, flight.baggage_note,
                    flight.booking_token, flight.departure_token,
                    flight.booking_url, flight.checked_at.isoformat(),
                    flight.status.value,
                ),
            )

        for hotel in hotels:
            conn.execute(
                """
                INSERT INTO hotel_offers (
                    offer_id, trip_id, provider, property_token, name,
                    hotel_class, overall_rating, reviews_count,
                    rating_source, location_rating, latitude, longitude,
                    nearby_json, amenities_json, breakfast_included,
                    free_cancellation, rate_per_night_inr, total_price_inr,
                    total_is_estimated, taxes_included, price_source,
                    booking_url, checked_at, status
                )
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    hotel.offer_id, trip_id, hotel.provider,
                    hotel.property_token, hotel.name, hotel.hotel_class,
                    hotel.overall_rating, hotel.reviews_count,
                    hotel.rating_source, hotel.location_rating,
                    hotel.latitude, hotel.longitude,
                    json.dumps(hotel.nearby),
                    json.dumps(hotel.amenities),
                    None if hotel.breakfast_included is None else int(hotel.breakfast_included),
                    None if hotel.free_cancellation is None else int(hotel.free_cancellation),
                    hotel.rate_per_night_inr, hotel.total_price_inr,
                    int(hotel.total_is_estimated), hotel.taxes_included,
                    hotel.price_source, hotel.booking_url,
                    hotel.checked_at.isoformat(), hotel.status.value,
                ),
            )

def save_combinations(
    conn: sqlite3.Connection,
    trip_id: str,
    combos: list[Combination],
) -> dict[tuple[str, str], int]:
    """Save combinations and return their database IDs."""
    combo_ids = {}

    with conn:
        for combo in combos:
            scores = combo.scores

            cursor = conn.execute(
                """
                INSERT INTO combinations (
                    trip_id, flight_offer_id, hotel_offer_id,
                    total_inr, within_budget, over_budget_inr,
                    score_flight_value, score_hotel_value,
                    score_flight_convenience, score_hotel_quality,
                    overall_score, missing_data_json, rank
                )
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    trip_id,
                    combo.flight.offer_id,
                    combo.hotel.offer_id,
                    combo.total_inr,
                    int(combo.within_budget),
                    combo.over_budget_inr,
                    scores.flight_value if scores else None,
                    scores.hotel_value if scores else None,
                    scores.flight_convenience if scores else None,
                    scores.hotel_quality if scores else None,
                    scores.overall if scores else None,
                    json.dumps(scores.missing_data if scores else []),
                    combo.rank,
                ),
            )

            combo_ids[(combo.flight.offer_id, combo.hotel.offer_id)] = cursor.lastrowid

    return combo_ids

def save_recommendations(
    conn: sqlite3.Connection,
    trip_id: str,
    recs: list[Recommendation],
    combo_ids: dict[tuple[str, str], int],
) -> None:
    """Save recommendations linked to their combinations."""
    shown_at = datetime.now(timezone.utc).isoformat()

    with conn:
        for rec in recs:
            key = (
                rec.combination.flight.offer_id,
                rec.combination.hotel.offer_id,
            )
            combination_id = combo_ids.get(key)

            if combination_id is None:
                raise ValueError(
                    f"Combination not found for flight {key[0]} "
                    f"and hotel {key[1]}"
                )

            conn.execute(
                """
                INSERT INTO recommendations (
                    trip_id, combination_id, label,
                    position, explanation, explanation_source, shown_at
                )
                VALUES (?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    trip_id,
                    combination_id,
                    rec.label.value,
                    rec.position,
                    rec.explanation,
                    rec.explanation_source,
                    shown_at,
                ),
            )

def list_trips(
    conn: sqlite3.Connection,
    limit: int = 20,
) -> list[dict]:
    """Return recent trips, newest first."""
    rows = conn.execute(
        """
        SELECT *
        FROM trips
        ORDER BY created_at DESC
        LIMIT ?
        """,
        (limit,),
    ).fetchall()

    return [dict(row) for row in rows]

def load_trip(
    conn: sqlite3.Connection,
    trip_id: str,
) -> Optional[dict]:
    """Load a trip with its request, weather and recommendations."""
    trip_row = conn.execute(
        "SELECT * FROM trips WHERE trip_id = ?",
        (trip_id,),
    ).fetchone()

    if trip_row is None:
        return None

    trip = dict(trip_row)

    request = TripRequest(
        origin_iata=trip["origin_iata"],
        destination_iata=trip["destination_iata"],
        start_date=trip["start_date"],
        end_date=trip["end_date"],
        adults=trip["adults"],
        rooms=trip["rooms"],
        flight_budget_inr=trip["flight_budget_inr"],
        hotel_budget_inr=trip["hotel_budget_inr"],
        total_limit_inr=trip["total_limit_inr"],
        cabin_class=trip["cabin_class"],
        preferences=json.loads(trip["preferences_json"] or "{}"),
        raw_request=trip["raw_request"],
    )

    weather_row = conn.execute(
        """
        SELECT * FROM weather_reports
        WHERE trip_id = ?
        ORDER BY checked_at DESC, id DESC
        LIMIT 1
        """,
        (trip_id,),
    ).fetchone()

    weather = None
    if weather_row:
        weather_data = dict(weather_row)
        weather_data["alerts"] = json.loads(
            weather_data.pop("alerts_json") or "[]"
        )
        weather = WeatherReport(**weather_data)

    recommendation_rows = conn.execute(
        """
        SELECT
            r.label, r.position, r.explanation, r.explanation_source,
            c.total_inr, c.within_budget, c.over_budget_inr, c.rank,
            c.score_flight_value, c.score_hotel_value,
            c.score_flight_convenience, c.score_hotel_quality,
            c.overall_score, c.missing_data_json,
            f.offer_id AS flight_offer_id,
            f.provider AS flight_provider,
            f.airlines, f.flight_numbers,
            f.out_depart_at, f.out_arrive_at,
            f.ret_depart_at, f.ret_arrive_at,
            f.stops, f.total_minutes, f.layovers_json,
            f.price_inr, f.baggage_note,
            f.booking_token, f.departure_token,
            f.booking_url AS flight_booking_url,
            f.checked_at AS flight_checked_at,
            f.status AS flight_status,
            h.offer_id AS hotel_offer_id,
            h.provider AS hotel_provider,
            h.property_token, h.name, h.hotel_class,
            h.overall_rating, h.reviews_count,
            h.rating_source, h.location_rating,
            h.latitude, h.longitude,
            h.nearby_json, h.amenities_json,
            h.breakfast_included, h.free_cancellation,
            h.rate_per_night_inr, h.total_price_inr,
            h.total_is_estimated, h.taxes_included,
            h.price_source,
            h.booking_url AS hotel_booking_url,
            h.checked_at AS hotel_checked_at,
            h.status AS hotel_status
        FROM recommendations r
        JOIN combinations c ON c.id = r.combination_id
        JOIN flight_offers f ON f.offer_id = c.flight_offer_id
        JOIN hotel_offers h ON h.offer_id = c.hotel_offer_id
        WHERE r.trip_id = ?
        ORDER BY r.position
        """,
        (trip_id,),
    ).fetchall()

    recommendations = []
    for row in recommendation_rows:
        data = dict(row)

        flight = FlightOffer(
            offer_id=data["flight_offer_id"],
            provider=data["flight_provider"],
            airlines=json.loads(data["airlines"] or "[]"),
            flight_numbers=json.loads(data["flight_numbers"] or "[]"),
            out_depart_at=data["out_depart_at"],
            out_arrive_at=data["out_arrive_at"],
            ret_depart_at=data["ret_depart_at"],
            ret_arrive_at=data["ret_arrive_at"],
            stops=data["stops"],
            total_minutes=data["total_minutes"],
            overnight_layovers=json.loads(data["layovers_json"] or "{}").get(
                "overnight_layovers", 0
            ),
            price_inr=data["price_inr"],
            baggage_note=data["baggage_note"],
            booking_token=data["booking_token"],
            departure_token=data["departure_token"],
            booking_url=data["flight_booking_url"],
            checked_at=data["flight_checked_at"],
            status=data["flight_status"],
        )

        hotel = HotelOffer(
            offer_id=data["hotel_offer_id"],
            provider=data["hotel_provider"],
            property_token=data["property_token"],
            name=data["name"],
            hotel_class=data["hotel_class"],
            overall_rating=data["overall_rating"],
            reviews_count=data["reviews_count"],
            rating_source=data["rating_source"],
            location_rating=data["location_rating"],
            latitude=data["latitude"],
            longitude=data["longitude"],
            nearby=json.loads(data["nearby_json"] or "[]"),
            amenities=json.loads(data["amenities_json"] or "[]"),
            breakfast_included=(
                None if data["breakfast_included"] is None
                else bool(data["breakfast_included"])
            ),
            free_cancellation=(
                None if data["free_cancellation"] is None
                else bool(data["free_cancellation"])
            ),
            rate_per_night_inr=data["rate_per_night_inr"],
            total_price_inr=data["total_price_inr"],
            total_is_estimated=bool(data["total_is_estimated"]),
            taxes_included=data["taxes_included"],
            price_source=data["price_source"],
            booking_url=data["hotel_booking_url"],
            checked_at=data["hotel_checked_at"],
            status=data["hotel_status"],
        )

        score_values = [
            data["score_flight_value"],
            data["score_hotel_value"],
            data["score_flight_convenience"],
            data["score_hotel_quality"],
            data["overall_score"],
        ]

        scores = None
        if all(value is not None for value in score_values):
            from core.schemas import ScoreBreakdown
            scores = ScoreBreakdown(
                flight_value=score_values[0],
                hotel_value=score_values[1],
                flight_convenience=score_values[2],
                hotel_quality=score_values[3],
                overall=score_values[4],
                missing_data=json.loads(data["missing_data_json"] or "[]"),
            )

        combination = Combination(
            flight=flight,
            hotel=hotel,
            total_inr=data["total_inr"],
            within_budget=bool(data["within_budget"]),
            over_budget_inr=data["over_budget_inr"] or 0,
            scores=scores,
            rank=data["rank"],
        )

        recommendations.append(
            Recommendation(
                combination=combination,
                label=data["label"],
                position=data["position"],
                explanation=data["explanation"] or "",
                explanation_source=data["explanation_source"],
            )
        )

    return {
        "trip": trip,
        "request": request,
        "weather": weather,
        "recommendations": recommendations,
    }

def record_login(conn: sqlite3.Connection, success: bool) -> None:
    """Record a login attempt."""
    conn.execute(
        """
        INSERT INTO login_attempts (attempted_at, success)
        VALUES (?, ?)
        """,
        (
            datetime.now(timezone.utc).isoformat(),
            int(success),
        ),
    )
    conn.commit()

def failures_in_last_minutes(
    conn: sqlite3.Connection,
    minutes: int,
) -> int:
    """Count failed logins within the given time window."""
    cutoff = datetime.now(timezone.utc).timestamp() - (minutes * 60)
    cutoff_iso = datetime.fromtimestamp(
        cutoff, timezone.utc
    ).isoformat()

    row = conn.execute(
        """
        SELECT COUNT(*) AS failure_count
        FROM login_attempts
        WHERE success = 0
          AND attempted_at >= ?
        """,
        (cutoff_iso,),
    ).fetchone()

    return row["failure_count"]
