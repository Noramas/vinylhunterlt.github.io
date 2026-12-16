import re
import time
from html import unescape
from urllib.parse import urljoin, urlsplit, parse_qs
from urllib.request import Request, urlopen
from urllib.robotparser import RobotFileParser
from muzikumas import clean

BASE = "https://vinylomania.lt"
AGENT = "VinylHunterLT/0.5"

def fetch(url):
    with urlopen(Request(url, headers={"User-Agent": AGENT}), timeout=30) as r:
        if urlsplit(r.geturl()).hostname != "vinylomania.lt":
            raise RuntimeError("Unexpected redirect")
        return r.read().decode("utf-8", "replace")

def read_stock(html):
    for classes, body in re.findall(r'<p\b[^>]*class="([^"]*)"[^>]*>(.*?)</p>', html, re.S):
        if {"stock", "in-stock"} <= set(classes.split()):
            match = re.search(r'\bLiko\s+(\d+)\b', clean(body), re.I)
            if match:
                return int(match.group(1))
    return None

def check_vinylomania(source, page_limit=None):
    rules = fetch(BASE + "/robots.txt")
    if not re.search(r"^User-agent:", rules, re.M | re.I):
        raise RuntimeError("Invalid robots response")
    robots = RobotFileParser()
    robots.parse(rules.splitlines())
    rate = robots.request_rate(AGENT)
    delay = max(15, robots.crawl_delay(AGENT) or 0, rate.seconds / rate.requests if rate and rate.requests else 0)
    records = {}
    all_ids = set()
    for kind, label in (("naujas", "nauji"), ("naudota,naudota-en", "naudoti")):
        url = BASE + ("/produkto-kategorija/lietuviu/" if source.get("lt_only") else "/prekes/") + "?orderby=id&filter_formatas=lp,2lp,lpcd&query_type_formatas=or&filter_bukle=" + kind + "&query_type_bukle=or"
        visited = set()
        seen = set()
        last_id = -1
        expected = None
        while url:
            q = parse_qs(urlsplit(url).query)
            if url in visited or len(visited) >= 600 or urlsplit(url).hostname != "vinylomania.lt" or q.get("orderby") != ["id"] or q.get("filter_bukle") != [kind] or q.get("filter_formatas") != ["lp,2lp,lpcd"]:
                raise RuntimeError("Invalid pagination")
            if not robots.can_fetch(AGENT, url):
                raise RuntimeError("Restricted by robots.txt")
            visited.add(url)
            time.sleep(delay)
            html = fetch(url)
            count = re.search(r'<p[^>]*class="[^"]*woocommerce-result-count[^"]*"[^>]*>(.*?)</p>', html, re.S)
            total = re.search(r'of\s+(\d+)\s+results', clean(count.group(1))) if count else None
            if not total:
                raise RuntimeError("Missing catalog count")
            if expected is None:
                expected = int(total.group(1))
            elif expected != int(total.group(1)):
                raise RuntimeError("Catalog changed during scan")
            cards = re.findall(r'<li\b[^>]*class="([^"]*\btype-product\b[^"]*)"[^>]*>(.*?)</li>', html, re.S)
            if not cards:
                raise RuntimeError("Missing product cards")
            for classes, card in cards:
                flags = set(classes.split())
                pid = re.search(r'\bpost-(\d+)\b', classes)
                if not pid:
                    raise RuntimeError("Missing product ID")
                key = source["name"] + ":" + pid.group(1)
                if int(pid.group(1)) <= last_id:
                    raise RuntimeError(f"Unstable ID order: {kind} page {len(visited)} ID {key} after {last_id}")
                last_id = int(pid.group(1))
                if key in all_ids:
                    raise RuntimeError(f"Repeated product or overlapping filters: {kind} page {len(visited)} ID {key}")
                all_ids.add(key)
                seen.add(key)
                if not {"instock", "purchasable", "product-type-simple"} <= flags or "add_to_cart_button" not in card or "onbackorder" in flags:
                    continue
                if any(w in clean(card).lower() for w in ("atvyksta", "užsakoma", "preorder", "pre-order", "išankstinis")):
                    continue
                title = re.search(r'<h6\b[^>]*>(.*?)</h6>', card, re.S)
                link = re.search(r'<a\b[^>]*itemprop="url"[^>]*href="([^"]+)"', card)
                prices = re.findall(r'<span\b[^>]*class="[^"]*woocommerce-Price-amount\b[^"]*"[^>]*>(?:<[^>]+>)*([^<]+)(?:</span>)?', card)
                price_block = re.search(r'<span class="price">(.*?)</a>', card, re.S)
                amounts = re.findall(r'(?:€|&euro;|&#8364;)\s*</span>\s*([\d.,]+)', price_block.group(1)) if price_block else []
                image = re.search(r'<img\b[^>]*?\s+src="([^"]+)"', card)
                if not title or not link or not amounts:
                    raise RuntimeError("Missing product data: " + key)
                name = clean(title.group(1)).replace("\u200e", "").replace("\u200f", "")
                parts = re.split(r'\s+[–—-]\s+', name, maxsplit=1)
                artist, album = parts if len(parts) == 2 else ("", name)
                amount = float(amounts[-1].replace(",", "."))
                if amount <= 0:
                    raise RuntimeError("Invalid price")
                product_url = urljoin(url, unescape(link.group(1)))
                stock = read_stock(card)
                if source.get("check_stock", True) and stock is None and "product_cat-lietuviu" in flags and urlsplit(product_url).hostname == "vinylomania.lt" and robots.can_fetch(AGENT, product_url):
                    time.sleep(delay)
                    try:
                        stock = read_stock(fetch(product_url))
                    except Exception as exc:
                        print("VINYLOMANIA STOCK", key, str(exc), flush=True)
                records[key] = dict(stock=stock, id=key, artist=artist, album=album, price=f"{amount:.2f} €", price_value=amount,
                    type=label, label="Nauja plokštelė" if label=="nauji" else "Naudota plokštelė",
                    country_group="lt" if "product_cat-lietuviu" in flags else "foreign",
                    condition="", sleeve_condition="", year="", record_label="", source=source["name"],
                    url=urljoin(url, unescape(link.group(1))), image=urljoin(url, unescape(image.group(1))) if image else "")
            print("VINYLOMANIA", kind, "PAGE", len(visited), "CARDS", len(cards), "TOTAL", expected, flush=True)
            if page_limit and len(visited) >= page_limit:
                break
            nxt = re.search(r'<a\b[^>]*class="[^"]*\bnext page-numbers\b[^"]*"[^>]*href="([^"]+)"', html)
            url = urljoin(url, unescape(nxt.group(1))) if nxt else None
        if not page_limit and len(seen) != expected:
            raise RuntimeError("Incomplete catalog")
    return list(records.values())
