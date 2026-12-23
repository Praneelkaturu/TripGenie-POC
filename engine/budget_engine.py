from core.schemas import FlightOffer, HotelOffer, TripRequest


def flight_within_budget(f: FlightOffer, req: TripRequest) -> bool:
    return f.price_inr <= req.flight_budget_inr


def hotel_within_budget(h: HotelOffer, req: TripRequest) -> bool:
    return h.total_price_inr <= req.hotel_budget_inr


def check_pair(
    f: FlightOffer,
    h: HotelOffer,
    req: TripRequest,
) -> tuple[bool, int]:
    flight_over = max(0, f.price_inr - req.flight_budget_inr)
    hotel_over = max(0, h.total_price_inr - req.hotel_budget_inr)

    total_over = 0

    if req.total_limit_inr is not None:
        combined_total = f.price_inr + h.total_price_inr
        total_over = max(0, combined_total - req.total_limit_inr)

    over_budget_inr = max(flight_over, hotel_over, total_over)

    return over_budget_inr == 0, over_budget_inr
