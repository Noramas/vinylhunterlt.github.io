import re
import time
from html.parser import HTMLParser
from urllib.request import Request, urlopen
from urllib.robotparser import RobotFileParser
from urllib.parse import urljoin

BASE = "https://www.imuzika.lt"
AGENT = "VinylHunterLT/0.5"


class ProductParser(HTMLParser):
    def __init__(self):
        super().__init__()
        self.products = []
        self.current = None

    def handle_starttag(self, tag, attrs):
        a = dict(attrs)
        classes = a.get("class", "").split()

        if tag == "article" and "js-product-miniature" in classes:
            self.current = {
                "id": a.get("data-id-product", ""),
                "name": "",
                "url": "",
                "image": "",
                "price": "",
                "available": False,
                "text": []
            }

        if self.current is None:
            return

        if tag == "a" and "bomba-product-cover" in classes:
            self.current["url"] = a.get("href", "")
            self.current["name"] = a.get("title", "")

        if tag == "img" and "bomba-product-cover-img" in classes:
            self.current["image"] = a.get("src", "").replace(".jpg", ".webp")

        if tag == "button" and a.get("data-button-action") == "add-to-cart":
            self.current["price"] = a.get("data-ga4-price", "")
            self.current["available"] = (
                "disabled" not in a
                and a.get("data-ga4-cur") == "EUR"
            )

    def handle_data(self, data):
        if self.current is not None:
            self.current["text"].append(data.strip())
    def handle_endtag(self, tag):
        if tag == "article" and self.current is not None:
            self.products.append(self.current)
            self.current = None


def fetch(url):
    request = Request(url, headers={
        "User-Agent": AGENT,
        "Accept": "text/html,text/plain"
    })

    with urlopen(request, timeout=30) as response:
        return response.read().decode(
            "utf-8", errors="replace"
        )


def check_imuzika(source):
    lt = scan_imuzika({
        **source,
        "url": BASE + "/27-lp",
        "country_group": "lt"
    })

    if source.get("lt_only"):
        return lt

    foreign = scan_imuzika({
        **source,
        "url": BASE + "/17-vinilines-ploksteles",
        "country_group": "foreign"
    })

    records = {r["id"]: r for r in foreign}
    records.update({r["id"]: r for r in lt})

    return list(records.values())


def scan_imuzika(source):
    robots = RobotFileParser()
    robots.set_url(BASE + "/robots.txt")
    robots.parse(fetch(BASE + "/robots.txt").splitlines())
    rate = robots.request_rate(AGENT)
    delay = max(
        10,
        robots.crawl_delay(AGENT) or 0,
        rate.seconds / rate.requests if rate and rate.requests else 0
    )

    results = []
    seen = set()
    page_ids = set()

    for number in range(1, 301):
        url = source["url"]

        if number > 1:
            url += f"?page={number}"

        if not robots.can_fetch(AGENT, url):
            raise RuntimeError(f"Robots.txt riboja: {url}")

        time.sleep(delay)

        parser = ProductParser()
        parser.feed(fetch(url))

        if not parser.products:
            raise RuntimeError(f"Produktai nerasti: {url}")

        ids = tuple(p["id"] for p in parser.products)

        if ids in page_ids:
            raise RuntimeError("Kartojasi katalogo puslapis")

        page_ids.add(ids)

        print("PAGE:", number, "PRODUCTS:", len(parser.products))

        for p in parser.products:
            if not p["available"]:
                continue

            text = " ".join(p["text"]).lower()
            if any(word in text for word in (
                "atvyksta",
                "užsakoma",
                "preorder",
                "pre-order",
                "išankstinis užsakymas",
                "neturime sandėlyje"
            )):
                continue

            if not all([p["id"], p["name"], p["url"], p["price"]]):
                raise RuntimeError("Nepilni produkto duomenys")

            key = source["name"] + ":" + p["id"]

            if key in seen:
                continue

            seen.add(key)

            amount = float(p["price"].replace(",", "."))

            parts = re.split(
                r":\s*|\s+[–—-]\s+",
                p["name"],
                maxsplit=1
            )

            results.append({
                "id": key,
                "artist": parts[0],
                "album": parts[1] if len(parts) > 1 else "",
                "price": f"{amount:.2f} €",
                "price_value": amount,
                "type": "nauji",
                "label": "Nauja plokštelė",
                "country_group": source.get("country_group", "lt"),
                "condition": "",
                "sleeve_condition": "",
                "year": "",
                "record_label": "",
                "source": source["name"],
                "url": urljoin(BASE, p["url"]),
                "image": urljoin(BASE, p["image"]) if p["image"] else ""
            })

        if len(parser.products) < 36:
            break

    else:
        raise RuntimeError("Pasiekta puslapiu riba")

    if not results:
        raise RuntimeError("Tinkamu pasiulymu nerasta")

    return results


if __name__ == "__main__":
    records = check_imuzika({
        "name": "iMuzika",
        "url": BASE + "/27-lp"
    })

    print("TOTAL RECORDS:", len(records))

    for record in records[:10]:
        print(
            record["artist"],
            record["album"],
            record["price"]
        )
