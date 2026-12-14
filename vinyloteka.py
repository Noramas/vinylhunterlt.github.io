import html
import json
import re
import time
from urllib.request import Request, urlopen
from urllib.parse import urlencode
from urllib.robotparser import RobotFileParser

BASE = "https://vinyloteka.lt"
AGENT = "VinylHunterLT/0.8"

def check_vinyloteka(source):
    def request(url):
        return urlopen(Request(url, headers={"User-Agent": AGENT, "Accept": "application/json, text/plain"}), timeout=60)
    robots = RobotFileParser()
    with request(BASE + "/robots.txt") as response:
        if response.headers.get_content_type() != "text/plain":
            raise RuntimeError("Unexpected robots response")
        robots.parse(response.read().decode("utf-8").splitlines())
    delay = max(10, robots.crawl_delay(AGENT) or 0)
    rate = robots.request_rate(AGENT)
    if rate and rate.requests:
        delay = max(delay, rate.seconds / rate.requests)
    def get(path, params):
        url = BASE + "/wp-json/wc/store/v1/" + path + "?" + urlencode(params)
        if not robots.can_fetch(AGENT, url):
            raise RuntimeError("Robots restriction")
        time.sleep(delay)
        with request(url) as response:
            return json.load(response), response.headers
    def attr(p, key):
        return ", ".join(html.unescape(t["name"]) for a in p.get("attributes", []) if a.get("taxonomy") == key for t in a.get("terms", []))
    results = []
    seen = set()
    expected = None
    for page in range(1, 301):
        products, headers = get("products", {"per_page": 100, "stock_status": "instock", "page": page, **({"category":372} if source.get("lt_only") else {})})
        pages = int(headers["X-WP-TotalPages"])
        total = int(headers["X-WP-Total"])
        if expected is None:
            expected = total
        if total != expected or not isinstance(products, list):
            raise RuntimeError("Catalog changed during scan")
        for p in products:
            pid = p["id"]
            if pid in seen:
                raise RuntimeError("Duplicate product during scan")
            seen.add(pid)
            if not p.get("is_in_stock") or not p.get("is_purchasable") or p.get("is_on_backorder") is not False:
                continue
            fmt = attr(p, "pa_formatas").lower()
            if not re.search(r"\b(?:lp|vinyl|vinilas|vinilinė|7\s*inch|12\s*inch|10\s*inch)\b", fmt):
                continue
            name = html.unescape(p["name"])
            categories = " ".join(html.unescape(c["name"]) + " " + c["slug"] for c in p.get("categories", [])).lower()
            stock = p.get("stock_availability", {}).get("text", "")
            if re.search(r"pre.?order|išankstin|isankstin|pagal užsakym|parduota", name + " " + categories + " " + stock, re.I):
                continue
            prices = p.get("prices", {})
            if prices.get("currency_code") != "EUR" or not str(prices.get("price", "")).isdigit():
                continue
            amount = int(prices["price"]) / 10 ** int(prices["currency_minor_unit"])
            if amount <= 0:
                continue
            condition = attr(p, "pa_bukle")
            used = "naudot" in condition.lower()
            new = "nauj" in condition.lower()
            kind = "naudoti" if used else "nauji" if new else "nepatikslinta"
            country = "lt" if re.search(r"lietuvi|lithuanian", categories) else "foreign"
            parts = re.split(r"\s+[–—-]\s+", name, maxsplit=1)
            link = p["permalink"]
            results.append({"id": source["name"] + ":" + str(pid), "artist": parts[0], "album": parts[1] if len(parts)>1 else "", "price": f"{amount:.2f} €", "price_value": amount, "type": kind, "label": "Naudota plokštelė" if used else "Nauja plokštelė" if new else "Būklė nepatikslinta", "country_group": country, "condition": condition, "sleeve_condition": "", "year": attr(p, "pa_leidimo-metai"), "record_label": attr(p, "pa_irasu-kompanija"), "release_country": attr(p, "pa_leidimo-salis"), "stock": p.get("low_stock_remaining"), "source": source["name"], "url": link, "image": p["images"][0]["src"] if p.get("images") else ""})
        print("Vinyloteka", page, "/", pages, "records", len(results), flush=True)
        if page >= pages:
            break
    else:
        raise RuntimeError("Page limit reached")
    if len(seen) != expected or not results:
        raise RuntimeError("Incomplete catalog")
    return results
