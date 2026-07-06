import json
import sys

sys.stdout.reconfigure(encoding="utf-8")

from app.services.scraper_service import scrape_arabam_listings

DEFAULT_URL = "https://www.arabam.com/ikinci-el/otomobil/bmw-2-serisi-216d-gran-coupe"
DEFAULT_MAX_PAGES = 3


def main():
    search_url = sys.argv[1] if len(sys.argv) > 1 else DEFAULT_URL
    max_pages = int(sys.argv[2]) if len(sys.argv) > 2 else DEFAULT_MAX_PAGES

    print(f"Scraping: {search_url}")
    print(f"Max pages: {max_pages}")

    listings = scrape_arabam_listings(search_url, max_pages=max_pages)

    unique_ids = {listing["listing_id"] for listing in listings}
    print(f"\nTaranan sayfa sayisi (max_pages): {max_pages}")
    print(f"Toplam bulunan ilan sayisi: {len(listings)}")
    print(f"Benzersiz (duplicate temizlenmis) ilan sayisi: {len(unique_ids)}")
    print(json.dumps(listings, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
