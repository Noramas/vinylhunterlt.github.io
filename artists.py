import re
import time
from urllib.parse import urlsplit, urljoin
from urllib.request import Request, urlopen
from urllib.robotparser import RobotFileParser
from muzikumas import clean

AGENT = "VinylHunterLT/0.5"
SHOPS = [
    ("G&G Sindikatas", "G&G Sindikatas", "https://atributika.sindikatas.com/parduotuve/"),
    ("Muzikos herojai", "Kastetas", "https://www.muzikosherojai.lt/kastetas/"),
    ("Muzikos herojai", "Giedrė", "https://www.muzikosherojai.lt/giedre/"),
    ("Muzikos herojai", "Baltic Balkan", "https://www.muzikosherojai.lt/baltic-balkan/"),
    ("Muzikos herojai", "Happyendless", "https://www.muzikosherojai.lt/happyendless/"),
    ("Muzikos herojai", "SHWR", "https://www.muzikosherojai.lt/shwr/"),
]

def fetch(url):
    with urlopen(Request(url, headers={"User-Agent": AGENT}), timeout=30) as r:
        if urlsplit(r.geturl()).hostname != urlsplit(url).hostname:
            raise RuntimeError("Unexpected redirect")
        return r.read().decode("utf-8", "replace")

def check_artists(source):
    records = {}
    for seller, artist, start in SHOPS:
        if source.get("artist_shop") and start != source["artist_shop"]:
            continue
        time.sleep(10)
        base = urlsplit(start)
        rules = fetch(base.scheme + "://" + base.netloc + "/robots.txt")
        if not re.search(r"^User-agent:", rules, re.M | re.I):
            raise RuntimeError("Invalid robots.txt: " + seller)
        robots = RobotFileParser()
        robots.parse(rules.splitlines())
        rate = robots.request_rate(AGENT)
        delay = max(10, robots.crawl_delay(AGENT) or 0, rate.seconds / rate.requests if rate and rate.requests else 0)
        url = start
        visited = set()
        while url:
            if url in visited or len(visited) >= 30 or urlsplit(url).hostname != base.hostname:
                raise RuntimeError("Invalid pagination: " + seller)
            visited.add(url)
            if not robots.can_fetch(AGENT, url):
                raise RuntimeError("Restricted by robots.txt: " + seller)
            time.sleep(delay)
            page = fetch(url)
            cards = re.findall(r'<li\b[^>]*class="([^"]*\btype-product\b[^"]*)"[^>]*>(.*?)</li>', page, re.S)
            if not cards:
                raise RuntimeError("No product cards: " + seller)
            for classes, card in cards:
                title = re.search(r'<h2\b[^>]*>(.*?)</h2>', card, re.S)
                if not title:
                    raise RuntimeError("Missing title: " + seller)
                album = clean(title.group(1))
                if not re.search(r'\b(?:\d*LP|vinilas|vinilinė)\b', album, re.I):
                    continue
                if not {"instock", "purchasable", "product-type-simple"} <= set(classes.split()) or "add_to_cart_button" not in card:
                    continue
                if any(w in clean(card).lower() for w in ("atvyksta", "užsakoma", "preorder", "pre-order", "išankstinis")):
                    continue
                pid = re.search(r'\bpost-(\d+)\b', classes)
                link = re.search(r'<a\b[^>]*href="([^"]+)"', card)
                image = re.search(r'<img\b[^>]*?\s+src="([^"]+)"', card)
                if seller == "Muzikos herojai" and image:
                    image_url = re.sub(r"-300x300(?=\.[a-zA-Z]+$)", "", image.group(1))
                else:
                    image_url = image.group(1) if image else ""
                prices = re.findall(r'<bdi\b[^>]*>(.*?)</bdi>', card, re.S)
                if not pid or not link or not prices:
                    raise RuntimeError("Missing product data: " + seller)
                amount = float(re.sub(r"[^\d,.]", "", clean(prices[-1])).replace(",", "."))
                if amount <= 0:
                    raise RuntimeError("Invalid price")
                key = source["name"] + ":" + base.hostname + ":" + pid.group(1)
                records[key] = dict(id=key, artist=artist, album=album, price=f"{amount:.2f} €", price_value=amount,
                    type="nauji", label="Nauja plokštelė", country_group="lt", condition="", sleeve_condition="",
                    year="", record_label="", source=source["name"], seller=seller,
                    url=urljoin(url, link.group(1)), image=urljoin(url, image_url) if image_url else "")
            next_link = re.search(r'<a\b(?=[^>]*class="[^"]*\bnext page-numbers\b)[^>]*href="([^"]+)"', page)
            url = urljoin(url, next_link.group(1)) if next_link else None
        print("ARTIST SHOP", seller, "PAGES", len(visited), flush=True)
    return list(records.values())
