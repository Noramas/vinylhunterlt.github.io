import re
import time
from html import unescape
from urllib.parse import urlsplit, urljoin, parse_qs
from urllib.request import Request, urlopen
from urllib.robotparser import RobotFileParser
from muzikumas import clean

BASE = "https://vinilas.lt"
AGENT = "VinylHunterLT/0.5"

def fetch(url):
    with urlopen(Request(url, headers={"User-Agent": AGENT}), timeout=30) as r:
        if urlsplit(r.geturl()).hostname != "vinilas.lt":
            raise RuntimeError("Unexpected redirect")
        return r.read().decode("utf-8", "replace")

def check_vinilas(source, page_limit=None):
    rules = fetch(BASE + "/robots.txt")
    if not re.search(r"^User-agent:", rules, re.M | re.I):
        raise RuntimeError("Invalid robots response")
    robots = RobotFileParser()
    robots.parse(rules.splitlines())
    rate = robots.request_rate(AGENT)
    delay = max(10, robots.crawl_delay(AGENT) or 0, rate.seconds / rate.requests if rate and rate.requests else 0)
    records = {}
    seen_types = {}
    for kind, label in (("nauja", "nauji"), ("naudota", "naudoti")):
        url = BASE + "/e-parduotuve/?filter=1&filter_ploksteles-bukle=" + kind + "&product_cat=vinilas"
        visited = set()
        seen = set()
        while url:
            if url in visited or len(visited) >= 600 or urlsplit(url).hostname != "vinilas.lt":
                raise RuntimeError("Invalid pagination")
            if parse_qs(urlsplit(url).query).get("filter_ploksteles-bukle") != [kind]:
                raise RuntimeError("Condition filter lost")
            if not robots.can_fetch(AGENT, url):
                raise RuntimeError("Restricted by robots.txt")
            visited.add(url)
            time.sleep(delay)
            html = fetch(url)
            cards = re.findall(r'<li\b[^>]*class="([^"]*\btype-product\b[^"]*)"[^>]*>(.*?)</li>', html, re.S)
            if not cards:
                raise RuntimeError("No product cards")
            page_ids = set()
            for classes, card in cards:
                flags = set(classes.split())
                pid = re.search(r'\bpost-(\d+)\b', classes)
                if not pid:
                    raise RuntimeError("Missing product ID")
                key = source["name"] + ":" + pid.group(1)
                page_ids.add(key)
                if "product_cat-vinilas" not in flags:
                    continue
                if key in seen_types and seen_types[key] != kind:
                    raise RuntimeError("Product appears in both condition filters")
                seen_types[key] = kind
                if not {"instock", "purchasable", "product-type-simple"} <= flags or "add_to_cart_button" not in card or "onbackorder" in flags:
                    continue
                if any(w in clean(card).lower() for w in ("atvyksta", "užsakoma", "preorder", "pre-order", "išankstinis")):
                    continue
                title = re.search(r'<h2\b[^>]*>\s*<a\b[^>]*href="([^"]+)"[^>]*>(.*?)</a>\s*</h2>', card, re.S)
                prices = re.findall(r'<bdi\b[^>]*>(.*?)</bdi>', card, re.S)
                image = re.search(r'<img\b[^>]*?\s+src="([^"]+)"', card)
                if not title or not prices:
                    raise RuntimeError("Missing product data")
                name = clean(title.group(2))
                parts = re.split(r'\s+[–—-]\s+', name, maxsplit=1)
                artist, album = parts if len(parts)==2 else ("", name)
                amount = float(re.sub(r"[^\d,.]", "", clean(prices[-1])).replace(",", "."))
                if amount <= 0:
                    raise RuntimeError("Invalid price")
                records[key] = dict(id=key, artist=artist, album=album, price=f"{amount:.2f} €", price_value=amount,
                    type=label, label="Nauja plokštelė" if label=="nauji" else "Naudota plokštelė",
                    country_group="lt" if "product_cat-lietuviska" in flags else "foreign",
                    condition="", sleeve_condition="", year="", record_label="", source=source["name"],
                    url=urljoin(url, unescape(title.group(1))), image=urljoin(url, unescape(image.group(1))) if image else "")
            if not page_ids - seen:
                raise RuntimeError("Repeated catalog page")
            seen.update(page_ids)
            print("VINILAS", kind, "PAGE", len(visited), "CARDS", len(cards), flush=True)
            if page_limit and len(visited) >= page_limit:
                break
            nxt = re.search(r'<a\b[^>]*class="[^"]*\bnext page-numbers\b[^"]*"[^>]*href="([^"]+)"', html)
            url = urljoin(url, unescape(nxt.group(1))) if nxt else None
    return list(records.values())
