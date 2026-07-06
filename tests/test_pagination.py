import sys
import time

sys.stdout.reconfigure(encoding="utf-8")

from app.services.scraper_service import build_arabam_search_url, scrape_arabam_listings

MAX_PAGES = 3

CASES = [
    ("BMW", "216d"),
    ("Mercedes-Benz", "C200"),
]


def main():
    total_start = time.perf_counter()

    for brand, model in CASES:
        print(f"\n=== {brand} {model} (max_pages={MAX_PAGES}) ===")
        url = build_arabam_search_url(brand, model)
        print("URL:", url)
        if not url:
            print("URL uretilemedi, atlaniyor.")
            continue

        case_start = time.perf_counter()
        listings = scrape_arabam_listings(url, max_pages=MAX_PAGES)
        elapsed = time.perf_counter() - case_start

        unique_ids = {listing["listing_id"] for listing in listings}
        print(f"Toplam ilan: {len(listings)}")
        print(f"Benzersiz ilan: {len(unique_ids)}")
        print(f"Sure: {elapsed:.1f} sn")

    total_elapsed = time.perf_counter() - total_start
    print(f"\n=== Toplam sure ({len(CASES)} marka/model x max_pages={MAX_PAGES}): {total_elapsed:.1f} sn ===")


if __name__ == "__main__":
    main()
