from core.schemas import FlightOffer, HotelOffer, TripRequest, Combination
from engine.budget_engine import check_pair


def make_pairs(
    flights: list[FlightOffer],
    hotels: list[HotelOffer],
    req: TripRequest,
) -> list[Combination]:

    if len(flights) > 10:
        raise ValueError("Maximum of 10 flight offers allowed")

    if len(hotels) > 10:
        raise ValueError("Maximum of 10 hotel offers allowed")

    combinations = []

    for flight in flights:
        for hotel in hotels:
            total_inr = flight.price_inr + hotel.total_price_inr

            within_budget, over_budget_inr = check_pair(
                flight,
                hotel,
                req,
            )

            combination = Combination(
                flight=flight,
                hotel=hotel,
                total_inr=total_inr,
                within_budget=within_budget,
                over_budget_inr=over_budget_inr,
            )

            combinations.append(combination)

    return combinations
