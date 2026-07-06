import sys

sys.stdout.reconfigure(encoding="utf-8")

from app.database.connection import SessionLocal
from app.database.models import Listing
from app.services.listing_repository import save_listings
from app.services.scraper_service import scrape_arabam_listings

DEFAULT_URL = "https://www.arabam.com/ikinci-el/otomobil/bmw-2-serisi-216d-gran-coupe"


def main():
    search_url = sys.argv[1] if len(sys.argv) > 1 else DEFAULT_URL

    print(f"Scraping: {search_url}")
    listings = scrape_arabam_listings(search_url, max_pages=1)
    print(f"Scraper'dan gelen ilan sayisi: {len(listings)}")

    db_session = SessionLocal()
    try:
        result = save_listings(listings, db_session)
        print(f"\nsave_listings sonucu: {result}")

        total = db_session.query(Listing).count()
        print(f"listings tablosundaki toplam satir sayisi: {total}")
    finally:
        db_session.close()


if __name__ == "__main__":
    main()
