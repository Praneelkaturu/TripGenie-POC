from core.schemas import (
    Combination,
    FlightOffer,
    HotelOffer,
    TripRequest,
    ScoreBreakdown,
    Recommendation,
    Label,
)
from config.settings import WEIGHTS


def _clip(score: float) -> float:
    return round(max(0.0, min(100.0, score)), 2)


def score_flight_value(
    f: FlightOffer,
    flights: list[FlightOffer],
    req: TripRequest,
) -> float:
    cheapest = min((item.price_inr for item in flights), default=f.price_inr)

    price_score = 70 * (cheapest / f.price_inr)
    budget_score = 30 * (max(0, req.flight_budget_inr - f.price_inr)
                          / req.flight_budget_inr)

    return _clip(price_score + budget_score)


def score_hotel_value(
    h: HotelOffer,
    hotels: list[HotelOffer],
    req: TripRequest,
) -> float:
    cheapest = min((item.total_price_inr for item in hotels),
                   default=h.total_price_inr)

    price_score = 70 * (cheapest / h.total_price_inr)
    budget_score = 30 * (
        max(0, req.hotel_budget_inr - h.total_price_inr)
        / req.hotel_budget_inr
    )

    score = price_score + budget_score

    if h.breakfast_included is True:
        score += 10

    return _clip(score)


def _baggage_available(f: FlightOffer) -> bool:
    if not f.baggage_note:
        return False

    note = f.baggage_note.lower()

    if any(word in note for word in ("no checked", "without checked",
                                      "not included", "cabin baggage only")):
        return False

    return "checked" in note or "check-in" in note or "check in" in note


def _hotel_area_matches(h: HotelOffer, area: str) -> bool:
    search_area = area.strip().lower()

    if not search_area:
        return True

    searchable = " ".join([h.name, *h.nearby]).lower()
    return search_area in searchable


def score_flight_convenience(
    f: FlightOffer,
    flights: list[FlightOffer],
    req: TripRequest,
) -> tuple[float, list[str]]:
    missing_data = []

    shortest = min(
        (item.total_minutes for item in flights if item.total_minutes > 0),
        default=f.total_minutes,
    )

    score = (
        100 * shortest / f.total_minutes
        if f.total_minutes > 0
        else 0
    )

    score -= 15 * f.stops
    score -= 10 * f.overnight_layovers

    departure_hour = f.out_depart_at.hour
    if 0 <= departure_hour <= 5:
        score -= 10

    preferences = req.preferences

    if preferences.direct_only and f.stops > 0:
        score -= 20
        missing_data.append("Preference not met: direct flight")

    if preferences.checked_bag and not _baggage_available(f):
        score -= 20
        missing_data.append("Checked baggage unavailable or unknown")

    return _clip(score), missing_data


def score_hotel_quality(
    h: HotelOffer,
    req: TripRequest,
) -> tuple[float, list[str]]:
    missing_data = []

    guest_rating = h.overall_rating
    location_rating = h.location_rating
    hotel_stars = h.hotel_class

    if guest_rating is None:
        guest_score = 40
        missing_data.append("Guest rating unknown")
    else:
        guest_score = _clip((guest_rating / 5) * 100)

    if location_rating is None:
        location_score = 40
        missing_data.append("Location rating unknown")
    else:
        location_score = _clip((location_rating / 5) * 100)

    if hotel_stars is None:
        stars_score = 40
        missing_data.append("Hotel star class unknown")
    else:
        stars_score = _clip((hotel_stars / 5) * 100)

    score = (
        0.60 * guest_score
        + 0.25 * location_score
        + 0.15 * stars_score
    )

    preferences = req.preferences

    if preferences.breakfast and h.breakfast_included is not True:
        score -= 20
        missing_data.append("Breakfast preference not met")

    if preferences.free_cancellation and h.free_cancellation is not True:
        score -= 20
        missing_data.append("Free cancellation unavailable or unknown")

    if preferences.min_stars is not None:
        if hotel_stars is None or hotel_stars < preferences.min_stars:
            score -= 20
            missing_data.append("Minimum hotel stars preference not met")

    if preferences.min_rating is not None:
        if guest_rating is None or guest_rating < preferences.min_rating:
            score -= 20
            missing_data.append("Minimum guest rating preference not met")

    if preferences.area:
        if not _hotel_area_matches(h, preferences.area):
            score -= 20
            missing_data.append("Preferred hotel area not matched")

    return _clip(score), missing_data


def score_combinations(
    combos: list[Combination],
    req: TripRequest,
) -> list[Combination]:
    flights = list({c.flight.offer_id: c.flight for c in combos}.values())
    hotels = list({c.hotel.offer_id: c.hotel for c in combos}.values())

    for combo in combos:
        flight_value = score_flight_value(combo.flight, flights, req)
        hotel_value = score_hotel_value(combo.hotel, hotels, req)

        flight_convenience, flight_missing = score_flight_convenience(
            combo.flight, flights, req
        )
        hotel_quality, hotel_missing = score_hotel_quality(combo.hotel, req)

        overall = (
            flight_value * WEIGHTS["flight_value"]
            + hotel_value * WEIGHTS["hotel_value"]
            + flight_convenience * WEIGHTS["flight_convenience"]
            + hotel_quality * WEIGHTS["hotel_quality"]
        )

        combo.scores = ScoreBreakdown(
            flight_value=flight_value,
            hotel_value=hotel_value,
            flight_convenience=flight_convenience,
            hotel_quality=hotel_quality,
            overall=_clip(overall),
            missing_data=flight_missing + hotel_missing,
        )

    return sorted(
        combos,
        key=lambda c: (
            -(c.scores.overall if c.scores else 0),
            c.total_inr,
            c.flight.offer_id,
            c.hotel.offer_id,
        ),
    )


def pick_recommendations(
    combos: list[Combination],
) -> list[Recommendation]:
    within_budget = [c for c in combos if c.within_budget]
    over_budget = [c for c in combos if not c.within_budget]

    selected = []
    used_ids = set()

    def add_recommendation(combo: Combination, label: Label) -> None:
        pair_id = (combo.flight.offer_id, combo.hotel.offer_id)
        used_ids.add(pair_id)
        selected.append(
            Recommendation(
                combination=combo,
                label=label,
                position=len(selected) + 1,
            )
        )

    if within_budget:
        best = within_budget[0]
        add_recommendation(best, Label.BEST_OVERALL)

        cheapest = min(
            within_budget,
            key=lambda c: (
                c.total_inr,
                c.flight.offer_id,
                c.hotel.offer_id,
            ),
        )
        if (cheapest.flight.offer_id, cheapest.hotel.offer_id) not in used_ids:
            add_recommendation(cheapest, Label.CHEAPEST)

        comfortable = max(
            within_budget,
            key=lambda c: (
                (c.scores.flight_convenience if c.scores else 0)
                + (c.scores.hotel_quality if c.scores else 0),
                -c.total_inr,
                c.flight.offer_id,
                c.hotel.offer_id,
            ),
        )
        if (comfortable.flight.offer_id, comfortable.hotel.offer_id) not in used_ids:
            add_recommendation(comfortable, Label.MOST_COMFORTABLE)

    # Fill any unassigned main label with the next distinct within-budget pair.
    for label in (Label.BEST_OVERALL, Label.CHEAPEST, Label.MOST_COMFORTABLE):
        if sum(1 for item in selected if item.label == label) == 0:
            for combo in within_budget:
                pair_id = (combo.flight.offer_id, combo.hotel.offer_id)
                if pair_id not in used_ids:
                    add_recommendation(combo, label)
                    break

    # Over-budget alternatives are separate and limited to 10% above the
    # applicable total trip budget.
    if within_budget:
        reference_budget = max(c.total_inr for c in within_budget)
    else:
        reference_budget = min(
            (c.total_inr for c in over_budget),
            default=0,
        )

    eligible_over_budget = [
        c for c in over_budget
        if reference_budget > 0
        and c.total_inr <= reference_budget * 1.10
    ]

    for combo in eligible_over_budget[:3]:
        add_recommendation(combo, Label.OVER_BUDGET)

    return selected
