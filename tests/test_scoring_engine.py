from datetime import date, datetime, timedelta

from core.schemas import (
    FlightOffer,
    HotelOffer,
    TripRequest,
    Label,
)
from engine.scoring_engine import (
    score_flight_value,
    score_hotel_value,
    score_flight_convenience,
    score_hotel_quality,
    score_combinations,
    pick_recommendations,
)


NOW = datetime(2027, 1, 1, 10, 0)


def make_request():
    return TripRequest(
        origin_iata="HYD",
        destination_iata="BKK",
        start_date=date(2027, 3, 10),
        end_date=date(2027, 3, 15),
        adults=1,
        flight_budget_inr=30000,
        hotel_budget_inr=25000,
        total_limit_inr=55000,
    )


def make_flight(offer_id, price, minutes=120, stops=0,
                departure_hour=10, overnight=0, baggage="15 kg checked baggage"):
    departure = NOW.replace(hour=departure_hour)
    return FlightOffer(
        offer_id=offer_id,
        provider="mock",
        airlines=["Test Airlines"],
        flight_numbers=[offer_id],
        out_depart_at=departure,
        out_arrive_at=departure + timedelta(minutes=minutes),
        stops=stops,
        total_minutes=minutes,
        overnight_layovers=overnight,
        price_inr=price,
        baggage_note=baggage,
        checked_at=NOW,
    )


def make_hotel(offer_id, price, rating=4.5, location=4.0,
               stars=4, breakfast=True, cancellation=True):
    return HotelOffer(
        offer_id=offer_id,
        provider="mock",
        name=f"Hotel {offer_id}",
        hotel_class=stars,
        overall_rating=rating,
        location_rating=location,
        breakfast_included=breakfast,
        free_cancellation=cancellation,
        total_price_inr=price,
        checked_at=NOW,
    )


def make_combination(flight, hotel, within_budget=True):
    from core.schemas import Combination

    return Combination(
        flight=flight,
        hotel=hotel,
        total_inr=flight.price_inr + hotel.total_price_inr,
        within_budget=within_budget,
        over_budget_inr=0 if within_budget else 1000,
    )


def test_flight_value_cheapest_flight_scores_100():
    req = make_request()
    cheapest = make_flight("F1", 20000)
    expensive = make_flight("F2", 30000)

    assert score_flight_value(cheapest, [cheapest, expensive], req) == 80


def test_hotel_value_includes_breakfast_bonus():
    req = make_request()
    hotel = make_hotel("H1", 20000, breakfast=True)

    score = score_hotel_value(hotel, [hotel], req)

    assert score == 86


def test_flight_convenience_penalises_stops_overnight_and_early_departure():
    req = make_request()
    best = make_flight("F1", 20000, minutes=120)
    inconvenient = make_flight(
        "F2", 20000, minutes=120, stops=1,
        departure_hour=4, overnight=1,
    )

    score, _ = score_flight_convenience(
        inconvenient, [best, inconvenient], req
    )

    assert score == 65


def test_missing_hotel_ratings_score_below_known_good_ratings():
    req = make_request()
    unknown = make_hotel(
        "H1", 20000, rating=None, location=None, stars=None
    )
    known = make_hotel(
        "H2", 20000, rating=4.5, location=4.5, stars=5
    )

    unknown_score, missing = score_hotel_quality(unknown, req)
    known_score, _ = score_hotel_quality(known, req)

    assert unknown_score < known_score
    assert len(missing) == 3


def test_unknown_baggage_does_not_meet_checked_bag_preference():
    req = make_request()
    req.preferences.checked_bag = True

    flight = make_flight("F1", 20000, baggage=None)

    score, missing = score_flight_convenience(flight, [flight], req)

    assert score == 80
    assert any("baggage" in item.lower() for item in missing)


def test_unmet_hotel_preferences_reduce_quality_score():
    req = make_request()
    req.preferences.breakfast = True
    req.preferences.free_cancellation = True

    hotel = make_hotel(
        "H1", 20000, breakfast=False, cancellation=False
    )

    score, missing = score_hotel_quality(hotel, req)

    assert score == 46
    assert len(missing) == 2


def test_scoring_order_is_deterministic():
    req = make_request()

    f1 = make_flight("F1", 20000)
    f2 = make_flight("F2", 25000)
    h1 = make_hotel("H1", 15000)
    h2 = make_hotel("H2", 20000)

    combos = [
        make_combination(f2, h2),
        make_combination(f1, h1),
        make_combination(f1, h2),
    ]

    first = score_combinations(combos.copy(), req)
    second = score_combinations(combos.copy(), req)

    first_order = [
        (c.flight.offer_id, c.hotel.offer_id) for c in first
    ]
    second_order = [
        (c.flight.offer_id, c.hotel.offer_id) for c in second
    ]

    assert first_order == second_order


def test_three_main_recommendation_labels_use_distinct_pairs():
    req = make_request()

    flights = [
        make_flight("F1", 18000, minutes=120),
        make_flight("F2", 22000, minutes=180),
        make_flight("F3", 25000, minutes=240),
    ]
    hotels = [
        make_hotel("H1", 12000, rating=4.8, stars=5),
        make_hotel("H2", 15000, rating=4.2, stars=4),
        make_hotel("H3", 18000, rating=4.0, stars=3),
    ]

    combos = [
        make_combination(flights[0], hotels[0]),
        make_combination(flights[1], hotels[1]),
        make_combination(flights[2], hotels[2]),
    ]

    ranked = score_combinations(combos, req)
    recommendations = pick_recommendations(ranked, req)

    main = [
        item for item in recommendations
        if item.label != Label.OVER_BUDGET
    ]
    pairs = [
        (item.combination.flight.offer_id,
         item.combination.hotel.offer_id)
        for item in main
    ]

    assert len(main) == 3
    assert len(set(pairs)) == 3
    assert {item.label for item in main} == {
        Label.BEST_OVERALL,
        Label.CHEAPEST,
        Label.MOST_COMFORTABLE,
    }


def test_over_budget_pairs_do_not_receive_main_labels():
    req = make_request()

    f1 = make_flight("F1", 20000)
    f2 = make_flight("F2", 30000)
    h1 = make_hotel("H1", 20000)
    h2 = make_hotel("H2", 26000)

    combos = [
        make_combination(f1, h1, True),
        make_combination(f2, h1, True),
        make_combination(f1, h2, False),
    ]

    ranked = score_combinations(combos, req)
    recommendations = pick_recommendations(ranked, req)

    for item in recommendations:
        if not item.combination.within_budget:
            assert item.label == Label.OVER_BUDGET


def test_unknown_free_cancellation_is_reported_without_penalty():
    req = make_request()
    hotel_unknown = make_hotel('unknown', 10000, cancellation=None)
    hotel_known = make_hotel('known', 10000, cancellation=True)

    unknown_score, missing_data = score_hotel_quality(hotel_unknown, req)
    known_score, _ = score_hotel_quality(hotel_known, req)

    assert unknown_score == known_score
    assert "Free cancellation unknown; treated as not free" in missing_data


def test_over_budget_alternatives_enforce_exact_ten_percent_boundary():
    req = make_request()

    eligible = make_combination(
        make_flight("F1", 33000),
        make_hotel("H1", 27500),
        False,
    )
    flight_too_expensive = make_combination(
        make_flight("F2", 33001),
        make_hotel("H2", 27500),
        False,
    )
    hotel_too_expensive = make_combination(
        make_flight("F3", 33000),
        make_hotel("H3", 27501),
        False,
    )

    ranked = score_combinations(
        [eligible, flight_too_expensive, hotel_too_expensive], req
    )
    recommendations = pick_recommendations(ranked, req)

    over_budget = [
        item for item in recommendations
        if item.label == Label.OVER_BUDGET
    ]

    assert len(over_budget) == 1
    assert over_budget[0].combination.flight.offer_id == "F1"


def test_over_budget_alternative_respects_total_limit_boundary():
    req = make_request()
    req.total_limit_inr = 50000

    eligible = make_combination(
        make_flight("F1", 30000),
        make_hotel("H1", 25000),
        False,
    )
    too_expensive = make_combination(
        make_flight("F2", 30000),
        make_hotel("H2", 25001),
        False,
    )

    ranked = score_combinations([eligible, too_expensive], req)
    recommendations = pick_recommendations(ranked, req)

    over_budget = [
        item for item in recommendations
        if item.label == Label.OVER_BUDGET
    ]

    assert len(over_budget) == 1
    assert over_budget[0].combination.flight.offer_id == "F1"
