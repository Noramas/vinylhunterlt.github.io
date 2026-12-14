import re
import time
from html import unescape
from urllib.request import Request, urlopen
from urllib.robotparser import RobotFileParser
from urllib.parse import urljoin, urlsplit

BASE = "https://muzikumas.lt"
AGENT = "VinylHunterLT/0.5"

def fetch(url):
    with urlopen(Request(url, headers={"User-Agent": AGENT}), timeout=30) as r:
        if urlsplit(r.geturl()).hostname not in ("muzikumas.lt", "www.muzikumas.lt"):
            raise RuntimeError("Unexpected redirect")
        return r.read().decode("utf-8", "replace")

def clean(s):
    return " ".join(unescape(re.sub(r"<[^>]+>", "", s)).split())

def check_muzikumas(source):
    rules = fetch(BASE + "/robots.txt")
    if not re.search(r"^User-agent:", rules, re.M | re.I):
        raise RuntimeError("Invalid robots.txt")
    robots = RobotFileParser()
    robots.parse(rules.splitlines())
    rate = robots.request_rate(AGENT)
    delay = max(10, robots.crawl_delay(AGENT) or 0,
                rate.seconds / rate.requests if rate and rate.requests else 0)
    records = {}
    seen = set()
    for n in range(1, 301):
        url = BASE + ("/lietuviska-muzika/" if source.get("lt_only") else "/vinilines-ploksteles/") + "?product-page=" + str(n)
        if not robots.can_fetch(AGENT, url):
            raise RuntimeError("Restricted by robots.txt")
        time.sleep(delay)
        page = fetch(url)
        cards = re.findall(r'<li\b[^>]*class="([^"]*\btype-product\b[^"]*)"[^>]*>(.*?)</li>', page, re.S | re.I)
        if not cards:
            raise RuntimeError("No product cards")
        ids = set()
        for classes, card in cards:
            c = set(classes.split())
            pid = re.search(r"\bpost-(\d+)\b", classes)
            if not pid:
                raise RuntimeError("Missing product ID")
            pid = pid.group(1)
            ids.add(pid)
            if source.get("lt_only") and ("product_cat-cd" in c or not any(re.fullmatch(r"product_cat-(?:\d+)?lp", flag) for flag in c)):
                continue
            if not {"instock", "purchasable", "product-type-simple"} <= c or "onbackorder" in c:
                continue
            if "add_to_cart_button" not in card:
                continue
            if any(w in clean(card).lower() for w in ("atvyksta", "užsakoma", "preorder", "pre-order", "išankstinis užsakymas")):
                continue
            title = re.search(r'<h2\b[^>]*>(.*?)</h2>', card, re.S)
            link = re.search(r'<a\b[^>]*href="([^"]+)"', card)
            image = re.search(r'data-lazy-src="([^"]+)"', card)
            price = re.findall(r'<bdi\b[^>]*>(.*?)</bdi>', card, re.S)
            if not title or not link or not price:
                raise RuntimeError("Missing product fields: " + pid)
            name = clean(title.group(1))
            amount = float(re.sub(r"[^\d,\.]", "", clean(price[-1])).replace(",", "."))
            if amount <= 0:
                raise RuntimeError("Invalid price")
            parts = re.match(r"^(.*?)\s*[‘“'](.+)[’”']\s*(.*)$", name)
            artist, album = (parts.group(1).strip(), parts.group(2).strip() + (" " + parts.group(3) if parts.group(3) else "")) if parts else (name, "")
            key = source["name"] + ":" + pid
            records[key] = dict(id=key, artist=artist, album=album, price=f"{amount:.2f} €",
                price_value=amount, type="nauji", label="Nauja plokštelė",
                country_group="lt" if {"product_cat-lt", "product_tag-lietuviska-muzika"} & c else "foreign",
                condition="", sleeve_condition="", year="", record_label="", source=source["name"],
                url=urljoin(BASE, unescape(link.group(1))), image=urljoin(BASE, unescape(image.group(1))) if image else "")
        if not ids - seen:
            raise RuntimeError("Repeated catalog page")
        seen.update(ids)
        print("PAGE", n, "PRODUCTS", len(ids), "AVAILABLE", len(records), flush=True)
        if not re.search(r'class="[^"]*\bnext page-numbers\b', page):
            break
    else:
        raise RuntimeError("Page limit reached")
    if not records:
        raise RuntimeError("No available products")
    return list(records.values())

if __name__ == "__main__":
    records = check_muzikumas({"name": "Muzikumas"})
    print("TOTAL", len(records), "LT", sum(r["country_group"] == "lt" for r in records))
    for r in records[:10]:
        print(r)
