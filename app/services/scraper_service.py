import difflib
import logging
import random
import re
import time
from datetime import datetime
from urllib.parse import parse_qsl, urlencode, urljoin, urlparse, urlunparse

from selenium import webdriver
from selenium.common.exceptions import NoSuchElementException, TimeoutException
from selenium.webdriver.chrome.options import Options
from selenium.webdriver.common.by import By
from selenium.webdriver.support import expected_conditions as EC
from selenium.webdriver.support.ui import WebDriverWait
from sqlalchemy import func

from app.database.connection import SessionLocal
from app.database.models import BrandModelUrlCache

logger = logging.getLogger(__name__)

BASE_URL = "https://www.arabam.com"
USER_AGENT = (
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
    "(KHTML, like Gecko) Chrome/124.0.0.0 Safari/537.36"
)
ROW_SELECTOR = "tr.listing-list-item"
FUEL_KEYWORDS = ("dizel", "benzin", "lpg", "hibrit", "hybrid", "elektrik")
COLOR_WORDS = (
    "beyaz", "siyah", "gri", "kirmizi", "kırmızı", "mavi", "yesil", "yeşil",
    "sari", "sarı", "turuncu", "mor", "bej", "kahverengi", "gumus", "gümüş",
    "lacivert", "fume", "füme", "bordo", "pembe", "turkuaz", "altin", "altın",
)
TURKISH_MONTHS = (
    "ocak", "şubat", "subat", "mart", "nisan", "mayıs", "mayis", "haziran",
    "temmuz", "ağustos", "agustos", "eylül", "eylul", "ekim", "kasım", "kasim",
    "aralık", "aralik",
)
NON_DATA_CLASS_MARKERS = ("pr", "horizontal-half-padder-minus")
PAGE_DELAY_RANGE = (1, 3)  # seconds to sleep between page requests

SEARCH_INPUT_SELECTOR = "#search-input-desktop"
SUGGESTION_LINK_SELECTOR = ".search__result.active .list-item-link"
VEHICLE_SUGGESTION_PREFIX = "Otomobil >"
MIN_SUGGESTION_SCORE = 0.3


def _build_driver() -> webdriver.Chrome:
    options = Options()
    options.add_argument("--headless=new")
    options.add_argument("--window-size=1920,1080")
    options.add_argument("--disable-gpu")
    options.add_argument("--disable-blink-features=AutomationControlled")
    options.add_argument(f"user-agent={USER_AGENT}")
    options.add_experimental_option("excludeSwitches", ["enable-automation"])
    options.add_experimental_option("useAutomationExtension", False)
    return webdriver.Chrome(options=options)


def _parse_number(text: str):
    digits = re.sub(r"[^\d]", "", text)
    return int(digits) if digits else None


def _extract_listing_id(row, url: str) -> str:
    row_id_attr = row.get_attribute("id") or ""
    match = re.search(r"(\d+)$", row_id_attr)
    if match:
        return match.group(1)

    for attr in ("data-imp-id", "data-id", "data-ilan-id", "data-favorite-count-id"):
        value = row.get_attribute(attr)
        if value:
            return value

    match = re.search(r"(\d+)/?$", url.rstrip("/"))
    if match:
        return match.group(1)

    return url


def _classify_cells(texts):
    price = km = year = city = fuel = None

    for text in texts:
        low = text.lower()

        if year is None and re.fullmatch(r"(19|20)\d{2}", text):
            candidate = int(text)
            if 1950 <= candidate <= datetime.now().year + 1:
                year = candidate
                continue

        if any(month in low for month in TURKISH_MONTHS):
            continue

        if price is None and "tl" in low:
            price = _parse_number(text)
            continue

        if "|" in text or "\n" in text:
            if city is None:
                city = re.split(r"[|\n]", text)[0].strip()
            continue

        if fuel is None and any(keyword in low for keyword in FUEL_KEYWORDS):
            fuel = text.split("/")[0].strip()
            continue

        if low in COLOR_WORDS:
            continue

        if km is None and re.search(r"\d", text):
            value = _parse_number(text)
            if value and value >= 1000:
                km = value
                continue

        if city is None and re.fullmatch(r"[A-Za-zÇĞİÖŞÜçğıöşü\s]+", text):
            city = text.strip()
            continue

    return price, km, year, city, fuel


def _extract_seller_type(url: str):
    path = urlparse(url).path
    if "/ilan/sahibinden-satilik" in path:
        return "sahibinden"
    if "/ilan/galeriden-satilik" in path:
        return "galeriden"
    return None


def _parse_row(row):
    try:
        link_el = row.find_element(By.CSS_SELECTOR, "a.link-overlay")
    except NoSuchElementException:
        return None

    href = link_el.get_attribute("href")
    if not href:
        return None
    url = href if href.startswith("http") else urljoin(BASE_URL, href)

    listing_id = _extract_listing_id(row, url)

    try:
        title = row.find_element(By.CSS_SELECTOR, "td.listing-modelname h2").text.strip()
    except NoSuchElementException:
        try:
            title = row.find_element(By.CSS_SELECTOR, "td.listing-modelname").text.strip()
        except NoSuchElementException:
            title = None

    texts = []
    for cell in row.find_elements(By.CSS_SELECTOR, "td"):
        classes = (cell.get_attribute("class") or "").split()
        if "listing-modelname" in classes:
            continue
        if any(marker in classes for marker in NON_DATA_CLASS_MARKERS):
            continue
        text = cell.text.strip()
        if text:
            texts.append(text)

    price, km, year, city, fuel = _classify_cells(texts)
    seller_type = _extract_seller_type(url)

    return {
        "listing_id": listing_id,
        "title": title,
        "seller_type": seller_type,
        "price": price,
        "km": km,
        "year": year,
        "city": city,
        "fuel": fuel,
        "url": url,
    }


def _build_page_url(search_url: str, page: int) -> str:
    if page <= 1:
        return search_url

    parsed = urlparse(search_url)
    query_params = dict(parse_qsl(parsed.query))
    query_params["page"] = str(page)
    return urlunparse(parsed._replace(query=urlencode(query_params)))


def _normalize_for_match(text: str) -> str:
    return re.sub(r"[^a-z0-9]+", "", text.lower())


def _score_suggestion(brand: str, model: str, suggestion_text: str) -> float:
    norm_brand = _normalize_for_match(brand)
    norm_model = _normalize_for_match(model)
    norm_text = _normalize_for_match(suggestion_text)

    if norm_brand and norm_model and norm_brand in norm_text and norm_model in norm_text:
        return 1.0

    query = f"{brand} {model}".lower()
    return difflib.SequenceMatcher(None, query, suggestion_text.lower()).ratio()


def _cache_key(brand: str, model: str) -> tuple[str, str]:
    return _normalize_for_match(brand), _normalize_for_match(model)


def _strip_page_param(url: str) -> str:
    parsed = urlparse(url)
    query_params = dict(parse_qsl(parsed.query))
    query_params.pop("page", None)
    return urlunparse(parsed._replace(query=urlencode(query_params)))


def _get_cached_url(brand: str, model: str) -> str | None:
    norm_brand, norm_model = _cache_key(brand, model)
    db_session = SessionLocal()
    try:
        entry = (
            db_session.query(BrandModelUrlCache)
            .filter(
                BrandModelUrlCache.brand == norm_brand,
                BrandModelUrlCache.model == norm_model,
            )
            .first()
        )
        return entry.resolved_url if entry else None
    finally:
        db_session.close()


def _save_cached_url(brand: str, model: str, resolved_url: str, score: float, suggestion_text: str) -> None:
    norm_brand, norm_model = _cache_key(brand, model)
    db_session = SessionLocal()
    try:
        existing = (
            db_session.query(BrandModelUrlCache)
            .filter(
                BrandModelUrlCache.brand == norm_brand,
                BrandModelUrlCache.model == norm_model,
            )
            .first()
        )
        if existing:
            existing.resolved_url = resolved_url
            existing.match_score = score
            existing.suggestion_text = suggestion_text
            existing.resolved_at = func.now()
        else:
            db_session.add(
                BrandModelUrlCache(
                    brand=norm_brand,
                    model=norm_model,
                    resolved_url=resolved_url,
                    match_score=score,
                    suggestion_text=suggestion_text,
                )
            )
        db_session.commit()
    finally:
        db_session.close()


def invalidate_cached_url(brand: str, model: str, expected_url: str | None = None) -> bool:
    """Verilen marka/model icin cache kaydini siler.

    expected_url verilirse, yalnizca cache'teki resolved_url (sayfa parametresi
    haric) bu URL ile eslesiyorsa siler - boylece alakasiz/farkli bir cache
    kaydi yanlislikla silinmez. Silindiyse True, silinecek/eslesen kayit
    yoksa False doner.
    """
    norm_brand, norm_model = _cache_key(brand, model)
    db_session = SessionLocal()
    try:
        entry = (
            db_session.query(BrandModelUrlCache)
            .filter(
                BrandModelUrlCache.brand == norm_brand,
                BrandModelUrlCache.model == norm_model,
            )
            .first()
        )
        if entry is None:
            return False

        if expected_url is not None and _strip_page_param(entry.resolved_url) != _strip_page_param(expected_url):
            return False

        db_session.delete(entry)
        db_session.commit()
        logger.warning(
            "Arabam.com URL cache gecersiz kilindi (bos/hatali sonuc): marka=%r model=%r url=%r",
            brand, model, entry.resolved_url,
        )
        return True
    finally:
        db_session.close()


def _resolve_via_autocomplete(brand: str, model: str, timeout: int = 10):
    """Arabam.com anasayfasindaki hizli arama kutusuna marka+model yazip,
    aciklanan oneriler arasindan en yakin eslesen arac kategorisi
    (url, suggestion_text, score) uclusunu dondurur; bulamazsa None.

    Not: Arabam.com'un anasayfasinda artik klasik marka/model dropdown widget'i
    yok; bunun yerine otomatik tamamlamali (autocomplete) tek bir arama kutusu var.
    Bu fonksiyon o kutuyu kullanarak ayni sonuca ulasir.
    """
    driver = _build_driver()
    try:
        driver.get(BASE_URL)

        try:
            search_box = WebDriverWait(driver, timeout).until(
                EC.element_to_be_clickable((By.CSS_SELECTOR, SEARCH_INPUT_SELECTOR))
            )
        except TimeoutException:
            logger.warning(
                "Arabam.com arama kutusu bulunamadi: marka=%r model=%r", brand, model
            )
            return None

        search_box.click()
        search_box.send_keys(f"{brand} {model}")

        try:
            WebDriverWait(driver, timeout).until(
                EC.presence_of_element_located((By.CSS_SELECTOR, SUGGESTION_LINK_SELECTOR))
            )
        except TimeoutException:
            logger.warning(
                "Arabam.com arama onerisi bulunamadi: marka=%r model=%r", brand, model
            )
            return None

        candidates = []
        for link in driver.find_elements(By.CSS_SELECTOR, SUGGESTION_LINK_SELECTOR):
            text = link.text.strip()
            href = link.get_attribute("href")
            if href and text.startswith(VEHICLE_SUGGESTION_PREFIX):
                candidates.append((text, href))

        if not candidates:
            logger.warning(
                "Arabam.com'da arac kategorisi onerisi yok: marka=%r model=%r", brand, model
            )
            return None

        best_text, best_href = max(
            candidates, key=lambda item: _score_suggestion(brand, model, item[0])
        )
        best_score = _score_suggestion(brand, model, best_text)

        if best_score < MIN_SUGGESTION_SCORE:
            logger.warning(
                "Arabam.com'da yeterince yakin eslesme bulunamadi: marka=%r model=%r "
                "en_yakin=%r (skor=%.2f)",
                brand, model, best_text, best_score,
            )
            return None

        return best_href, best_text, best_score
    finally:
        driver.quit()


def build_arabam_search_url(brand: str, model: str, page: int = 1, timeout: int = 10) -> str | None:
    cached_url = _get_cached_url(brand, model)
    if cached_url:
        result_url = _build_page_url(cached_url, page)
        logger.info(
            "Arabam.com arama URL'si cache'ten kullanildi: marka=%r model=%r sayfa=%d -> %s",
            brand, model, page, result_url,
        )
        return result_url

    resolved = _resolve_via_autocomplete(brand, model, timeout)
    if resolved is None:
        return None

    best_href, best_text, best_score = resolved
    _save_cached_url(brand, model, best_href, best_score, best_text)

    result_url = _build_page_url(best_href, page)
    logger.info(
        "Arabam.com arama URL'si olusturuldu: marka=%r model=%r sayfa=%d -> %s (%r, skor=%.2f)",
        brand, model, page, result_url, best_text, best_score,
    )
    return result_url


def scrape_arabam_listings(
    search_url: str,
    timeout: int = 10,
    max_pages: int = 3,
    brand: str | None = None,
    model: str | None = None,
):
    """search_url'i sayfalayarak ilanlari toplar.

    brand/model verilirse ve ILK sayfa bos/hatali donerse (site degismis,
    cache'teki URL artik gecersiz olmus olabilir), BrandModelUrlCache'teki
    ilgili kayit silinir ki bir sonraki build_arabam_search_url cagrisi
    autocomplete'e yeniden dussun. Sonraki sayfalarin bos donmesi normal
    sayfalama sonu oldugu icin bu invalidasyonu tetiklemez.
    """
    driver = _build_driver()
    all_listings = []
    seen_ids = set()
    try:
        for page in range(1, max_pages + 1):
            page_url = _build_page_url(search_url, page)
            driver.get(page_url)
            try:
                WebDriverWait(driver, timeout).until(
                    EC.presence_of_element_located((By.CSS_SELECTOR, ROW_SELECTOR))
                )
            except TimeoutException:
                logger.info("No listing rows on page %d (%s), stopping pagination", page, page_url)
                if page == 1 and brand and model:
                    invalidate_cached_url(brand, model, expected_url=search_url)
                break

            rows = driver.find_elements(By.CSS_SELECTOR, ROW_SELECTOR)
            if not rows:
                logger.info("No listing rows on page %d, stopping pagination", page)
                if page == 1 and brand and model:
                    invalidate_cached_url(brand, model, expected_url=search_url)
                break

            page_listings = [_parse_row(row) for row in rows]
            page_listings = [listing for listing in page_listings if listing]
            if not page_listings:
                logger.info("No parsable listings on page %d, stopping pagination", page)
                if page == 1 and brand and model:
                    invalidate_cached_url(brand, model, expected_url=search_url)
                break

            for listing in page_listings:
                listing_id = listing["listing_id"]
                if listing_id in seen_ids:
                    continue
                seen_ids.add(listing_id)
                all_listings.append(listing)

            logger.info("Page %d: %d listings found (%d unique so far)", page, len(page_listings), len(all_listings))

            if page < max_pages:
                time.sleep(random.uniform(*PAGE_DELAY_RANGE))

        return all_listings
    finally:
        driver.quit()
