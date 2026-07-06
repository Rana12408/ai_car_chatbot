from sqlalchemy.orm import Session

from app.database.models import Listing, UserAlert

BRAND_SCORE = 40
MODEL_SCORE = 30
PRICE_SCORE = 10
KM_SCORE = 10
CITY_SCORE = 10


def score_listing(alert: UserAlert, listing: Listing) -> dict:
    title = (listing.title or "").lower()
    breakdown = {}

    if alert.brand:
        breakdown["brand"] = alert.brand.lower() in title
    else:
        breakdown["brand"] = True

    if alert.model:
        breakdown["model"] = alert.model.lower() in title
    else:
        breakdown["model"] = True

    if alert.price_min is None and alert.price_max is None:
        breakdown["price"] = True
    else:
        price = listing.price
        if price is None:
            breakdown["price"] = False
        else:
            above_min = alert.price_min is None or price >= alert.price_min
            below_max = alert.price_max is None or price <= alert.price_max
            breakdown["price"] = above_min and below_max

    if alert.km_max is None:
        breakdown["km"] = True
    else:
        breakdown["km"] = listing.km is not None and listing.km <= alert.km_max

    if alert.city:
        breakdown["city"] = (
            listing.city is not None and alert.city.lower() == listing.city.lower()
        )
    else:
        breakdown["city"] = True

    total_score = (
        (BRAND_SCORE if breakdown["brand"] else 0)
        + (MODEL_SCORE if breakdown["model"] else 0)
        + (PRICE_SCORE if breakdown["price"] else 0)
        + (KM_SCORE if breakdown["km"] else 0)
        + (CITY_SCORE if breakdown["city"] else 0)
    )

    return {"total_score": total_score, "breakdown": breakdown}


def find_matches(alert: UserAlert, db_session: Session, min_score: int = 70) -> list[dict]:
    listings = db_session.query(Listing).all()

    matches = []
    for listing in listings:
        result = score_listing(alert, listing)
        if result["total_score"] >= min_score:
            matches.append(
                {
                    "listing": listing,
                    "score": result["total_score"],
                    "breakdown": result["breakdown"],
                }
            )

    matches.sort(key=lambda m: m["score"], reverse=True)
    return matches
