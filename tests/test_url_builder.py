import sys
from unittest.mock import patch

sys.stdout.reconfigure(encoding="utf-8")

from app.database.connection import SessionLocal
from app.database.models import BrandModelUrlCache
from app.services import scraper_service
from app.services.scraper_service import build_arabam_search_url, scrape_arabam_listings


def _delete_cache_entry(brand: str, model: str) -> None:
    norm_brand, norm_model = scraper_service._cache_key(brand, model)
    db = SessionLocal()
    try:
        db.query(BrandModelUrlCache).filter(
            BrandModelUrlCache.brand == norm_brand,
            BrandModelUrlCache.model == norm_model,
        ).delete()
        db.commit()
    finally:
        db.close()


def test_cache_hit_skips_autocomplete():
    print("\n=== TEST: ikinci cagri cache'ten gelmeli, autocomplete tekrar cagrilmamali ===")
    brand, model = "TestMarka", "TestModel123"
    _delete_cache_entry(brand, model)

    fake_result = (
        "https://www.arabam.com/ikinci-el/otomobil/test-marka-test-model",
        "Otomobil > TestMarka > TestModel123",
        1.0,
    )

    try:
        with patch.object(scraper_service, "_resolve_via_autocomplete", return_value=fake_result) as mock_resolve:
            url1 = scraper_service.build_arabam_search_url(brand, model)
            assert url1 == fake_result[0]
            assert mock_resolve.call_count == 1, "ilk cagride autocomplete cagrilmali"

            url2 = scraper_service.build_arabam_search_url(brand, model)
            assert url2 == fake_result[0]
            assert mock_resolve.call_count == 1, (
                "ikinci cagride cache kullanilmali, autocomplete tekrar cagrilmamali"
            )

        print("OK: ikinci cagri autocomplete'e hic gitmedi (cache-hit)")
    finally:
        _delete_cache_entry(brand, model)


def test_cache_invalidated_on_empty_result():
    print("\n=== TEST: bos scrape sonucu cache'i gecersiz kilmali ===")
    brand, model = "TestMarka", "BosSonuc"
    fake_url = "https://www.arabam.com/ikinci-el/otomobil/bu-kategori-hic-var-olmayan-xyz-999"

    _delete_cache_entry(brand, model)
    norm_brand, norm_model = scraper_service._cache_key(brand, model)
    db = SessionLocal()
    try:
        db.add(
            BrandModelUrlCache(
                brand=norm_brand,
                model=norm_model,
                resolved_url=fake_url,
                match_score=1.0,
                suggestion_text="TEST",
            )
        )
        db.commit()
    finally:
        db.close()

    try:
        assert scraper_service._get_cached_url(brand, model) == fake_url, "on kosul: cache dolu olmali"

        listings = scrape_arabam_listings(fake_url, max_pages=1, brand=brand, model=model)
        print(f"Bos/var-olmayan URL scrape sonucu: {len(listings)} ilan (0 beklenir)")
        assert len(listings) == 0

        remaining = scraper_service._get_cached_url(brand, model)
        assert remaining is None, "bos sonuc sonrasi cache kaydi silinmis olmali"
        print("OK: cache, bos sonuc sonrasi gecersiz kilindi")

        fake_result = (
            "https://www.arabam.com/ikinci-el/otomobil/yeniden-cozulen-url",
            "Otomobil > TestMarka > BosSonuc",
            1.0,
        )
        with patch.object(scraper_service, "_resolve_via_autocomplete", return_value=fake_result) as mock_resolve:
            url_after = scraper_service.build_arabam_search_url(brand, model)
            assert mock_resolve.call_count == 1, "cache silindikten sonra autocomplete'e tekrar dusulmeli"
            assert url_after == fake_result[0]
        print("OK: cache silindikten sonra build_arabam_search_url autocomplete'e tekrar dustu")
    finally:
        _delete_cache_entry(brand, model)


def main():
    cases = [
        ("BMW", "216d"),
        ("Mercedes-Benz", "C200"),
    ]

    urls = []
    for brand, model in cases:
        print(f"\n=== build_arabam_search_url({brand!r}, {model!r}) ===")
        url = build_arabam_search_url(brand, model)
        print("Sonuc URL:", url)
        urls.append((brand, model, url))

    for brand, model, url in urls:
        print(f"\n=== scrape_arabam_listings for {brand} {model} -> {url} ===")
        if not url:
            print("URL uretilemedi, scrape atlaniyor.")
            continue

        listings = scrape_arabam_listings(url, max_pages=1)
        print(f"Bulunan ilan sayisi: {len(listings)}")
        for listing in listings[:3]:
            print(" -", listing)

    print("\n=== build_arabam_search_url page parametresi kontrolu ===")
    brand, model = cases[0]
    page1_url = build_arabam_search_url(brand, model, page=1)
    page2_url = build_arabam_search_url(brand, model, page=2)
    print("page=1 ->", page1_url)
    print("page=2 ->", page2_url)
    assert page1_url and "page=" not in page1_url, "page=1 URL'inde page query'si olmamali"
    assert page2_url and page2_url.endswith("page=2"), "page=2 URL'inde page=2 query'si olmali"
    print("OK: page parametresi dogru URL uretiyor")

    test_cache_hit_skips_autocomplete()
    test_cache_invalidated_on_empty_result()


if __name__ == "__main__":
    main()
