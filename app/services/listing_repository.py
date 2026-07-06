import logging

from sqlalchemy import func
from sqlalchemy.orm import Session

from app.database.models import Listing, PriceHistory

logger = logging.getLogger(__name__)

PLATFORM = "arabam"


def save_listings(listings: list[dict], db_session: Session) -> dict:
    stats = {"new": 0, "updated": 0, "price_changed": 0}

    for listing_data in listings:
        listing_id = listing_data.get("listing_id")
        if not listing_id:
            continue

        existing = (
            db_session.query(Listing)
            .filter(Listing.listing_id == listing_id)
            .first()
        )
        new_price = listing_data.get("price")

        if existing is None:
            listing = Listing(
                listing_id=listing_id,
                platform=PLATFORM,
                seller_type=listing_data.get("seller_type"),
                title=listing_data.get("title"),
                price=new_price,
                km=listing_data.get("km"),
                year=listing_data.get("year"),
                fuel=listing_data.get("fuel"),
                city=listing_data.get("city"),
                url=listing_data.get("url"),
            )
            db_session.add(listing)
            db_session.flush()

            db_session.add(PriceHistory(listing_id=listing.id, price=new_price))
            stats["new"] += 1
        else:
            existing.last_seen = func.now()
            stats["updated"] += 1

            if existing.price != new_price:
                existing.price = new_price
                db_session.add(PriceHistory(listing_id=existing.id, price=new_price))
                stats["price_changed"] += 1

    db_session.commit()
    return stats
