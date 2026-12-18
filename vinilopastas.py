"""Vinilo paštas public WooCommerce Store API integration."""
import html
import json
import re
import time
from urllib.parse import urlencode, urlsplit
from urllib.request import Request, urlopen
from urllib.robotparser import RobotFileParser

BASE = "https://vinilopastas.lt"
AGENT = "VinylHunterLT/0.8"
LT_CATEGORY = 1757
NEW_CATEGORY = 3886
USED_CATEGORY = 3893
OTHER_CATEGORIES = {154, 155}  # accessories and turntables
VINYL_FORMAT = re.compile(r"\b(?:\d+\s*x?\s*)?(?:lp|ep)\b|\bvinyl\b|\bvinil\w*|\b(?:7|10|12)\s*(?:inch|[\"″])", re.I)

def clean(value):
    return html.unescape(re.sub(r"<[^>]*>", "", str(value or ""))).replace("\u200e", "").strip()

def attr(product, name):
    return ", ".join(clean(term.get("name")) for a in product.get("attributes", [])
                     if clean(a.get("name")).casefold() == name.casefold()
                     for term in a.get("terms", []))

def parse_product(p, source):
    if not p.get("is_in_stock") or not p.get("is_purchasable") or p.get("is_on_backorder") is not False:
        return None
    cats = {c["id"] for c in p.get("categories", [])}
    if cats & OTHER_CATEGORIES or not cats & {NEW_CATEGORY, USED_CATEGORY}:
        return None
    if source.get("lt_only") and LT_CATEGORY not in cats:
        return None
    fmt = attr(p, "Formatas")
    # Explicit format wins; when missing, require both vendor vinyl SKU and a vinyl category.
    if fmt:
        if not VINYL_FORMAT.search(fmt):
            return None
    elif not re.fullmatch(r"VNLP-\d+", str(p.get("sku") or ""), re.I):
        return None
    name = clean(p.get("name"))
    stock_text = clean(p.get("stock_availability", {}).get("text"))
    if not name or re.search(r"pre.?order|išankstin|isankstin|pagal užsakym|išparduota|parduota", name + " " + stock_text, re.I):
        return None
    prices = p.get("prices", {})
    if prices.get("currency_code") != "EUR" or not str(prices.get("price", "")).isdigit():
        return None
    minor = prices.get("currency_minor_unit")
    if type(minor) is not int or not 0 <= minor <= 4 or prices.get("price_range"):
        return None
    amount = int(prices["price"]) / 10 ** minor
    if amount <= 0:
        return None
    link = p.get("permalink", "")
    if urlsplit(link).hostname != "vinilopastas.lt":
        return None
    parts = re.split(r"\s+[–—-]\s+", name, maxsplit=1)
    if len(parts) == 1:
        parts = re.split(r"[–—]", name, maxsplit=1)
    if len(parts) == 1 and "-" in name:
        parts = name.rsplit("-", 1)
    used = USED_CATEGORY in cats
    return {
        "id": source["name"] + ":" + str(p["id"]),
        "artist": parts[0].strip(),
        "album": parts[1].strip() if len(parts) > 1 else "",
        "price": f"{amount:.2f} €", "price_value": amount,
        "type": "naudoti" if used else "nauji",
        "label": "Naudota plokštelė" if used else "Nauja plokštelė",
        "country_group": "lt" if LT_CATEGORY in cats else "foreign",
        "condition": attr(p, "Būklė"), "sleeve_condition": "",
        "year": attr(p, "Pagaminimo metai"),
        "record_label": attr(p, "Išleido įrašų kompanija"),
        "stock": p.get("low_stock_remaining") if type(p.get("low_stock_remaining")) is int else None,
        "source": source["name"], "url": link,
        "image": p["images"][0].get("src", "") if p.get("images") else "",
    }

def check_vinilopastas(source):
    def request(url):
        response = urlopen(Request(url, headers={"User-Agent": AGENT, "Accept": "application/json, text/plain"}), timeout=60)
        if urlsplit(response.geturl()).hostname != "vinilopastas.lt":
            response.close()
            raise RuntimeError("Unexpected redirect")
        return response

    robots = RobotFileParser()
    with request(BASE + "/robots.txt") as response:
        if response.headers.get_content_type() != "text/plain":
            raise RuntimeError("Unexpected robots response")
        robots.parse(response.read().decode("utf-8").splitlines())
    delay = max(10, robots.crawl_delay(AGENT) or 0)
    rate = robots.request_rate(AGENT)
    if rate and rate.requests:
        delay = max(delay, rate.seconds / rate.requests)
    results, seen = [], set()
    expected = None
    for page in range(1, 101):
        params = {"per_page": 100, "stock_status": "instock", "page": page, "orderby": "id", "order": "asc"}
        if source.get("lt_only"):
            params["category"] = LT_CATEGORY
        url = BASE + "/wp-json/wc/store/v1/products?" + urlencode(params)
        if not robots.can_fetch(AGENT, url):
            raise RuntimeError("Robots restriction")
        time.sleep(delay)
        with request(url) as response:
            products = json.load(response)
            pages = int(response.headers["X-WP-TotalPages"])
            total = int(response.headers["X-WP-Total"])
        if not isinstance(products, list) or (expected is not None and total != expected):
            raise RuntimeError("Catalog changed during scan")
        expected = total
        for p in products:
            pid = p["id"]
            if pid in seen:
                raise RuntimeError("Duplicate product during scan")
            seen.add(pid)
            record = parse_product(p, source)
            if record:
                results.append(record)
        print("Vinilo paštas", page, "/", pages, "records", len(results), flush=True)
        if page >= pages:
            break
    else:
        raise RuntimeError("Page limit reached")
    if len(seen) != expected or not results:
        raise RuntimeError("Incomplete or empty catalog")
    return results
