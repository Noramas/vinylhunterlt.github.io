
import json
import re
import time
import html
from urllib.request import Request, urlopen
from urllib.parse import urlencode
from urllib.robotparser import RobotFileParser

BASE = "https://vinilonamai.lt/"
AGENT = "VinylHunterLT/0.8"
DELAY = 10

NEW_CATEGORIES = {
    49, 50, 51, 53, 54, 55, 58, 66,
    70, 71, 72, 74, 75, 87, 91, 97,
    107, 111, 105
}

USED_CATEGORIES = {
    77, 78, 79, 80, 81, 82, 83, 84,
    85, 86, 88, 90, 95, 96, 101,
    102, 103
}

LT_CATEGORIES = {58, 84}


# Vinilo namai also puts CDs into shared genre categories (e.g. Christmas).
CD_CODE = re.compile(r"^CD(?:N)?[-_]?\d", re.I)
CD_CATEGORY = re.compile(r"(?:^|[-_\s])cd(?:s|new|old)?(?:$|[-_\s])", re.I)

def cd_image(url):
    from urllib.parse import urlsplit, unquote
    filename = unquote(urlsplit(str(url or "")).path.rsplit("/", 1)[-1])
    return bool(CD_CODE.match(filename))

def is_cd_product(product):
    if CD_CODE.match(str(product.get("sku") or "").strip()):
        return True
    for category in product.get("categories", []):
        slug = str(category.get("slug") or "")
        name = str(category.get("name") or "")
        if CD_CATEGORY.search(slug) or CD_CATEGORY.search(name) or "compact disc" in name.lower():
            return True
    return any(cd_image(image.get("src")) for image in product.get("images", []))

def is_cd_record(record):
    return record.get("source") == "Vinilo namai" and cd_image(record.get("image"))

def clean(text):
    text = html.unescape(str(text or ""))
    text = re.sub(r"<[^>]+>", "", text)
    return text.replace("\u200e", "").strip()


def table_value(product, field):
    description = product.get("short_description", "")

    rows = re.findall(
        r"<tr\b[^>]*>(.*?)</tr>",
        description,
        re.I | re.S
    )

    for row in rows:
        th = re.search(
            r"<th\b[^>]*>(.*?)</th>", row, re.I | re.S
        )
        td = re.search(
            r"<td\b[^>]*>(.*?)</td>", row, re.I | re.S
        )

        if th and td:
            if clean(th.group(1)).rstrip(":").lower() == field.lower():
                return clean(td.group(1))

    return ""


def check_vinilonamai(source):
    robots = RobotFileParser()
    robots_url = BASE + "robots.txt"

    request = Request(
        robots_url,
        headers={"User-Agent": AGENT}
    )

    with urlopen(request, timeout=30) as response:
        content = response.read().decode(
            "utf-8", errors="replace"
        )

        if response.headers.get_content_type() != "text/plain":
            if response.headers.get_content_type() == "text/html" and re.search(r"<(?:!doctype\s+html|html\b)", content, re.I):
                print("Vinilo namai: robots.txt grazina HTML, taisykles nepaskelbtos", flush=True)
                content = ""
            else:
                raise RuntimeError("Vinilo namai: neatpazintas robots.txt atsakymas")

    robots.parse(content.splitlines())

    delay = max(
        DELAY,
        robots.crawl_delay(AGENT) or 0
    )

    rate = robots.request_rate(AGENT)
    if rate and rate.requests:
        delay = max(delay, rate.seconds / rate.requests)

    results = {}
    seen_products = set()

    for category in ((58, 84) if source.get("lt_only") else (58, 84, 49, 77, 105)):
        seen_pages = set()

        for page in range(1, 31):
            params = {
                "rest_route": "/wc/store/v1/products",
                "category": category,
                "stock_status": "instock",
                "per_page": 100,
                "orderby": "id",
                "order": "asc",
                "page": page
            }

            url = BASE + "?" + urlencode(params)

            if not robots.can_fetch(AGENT, url):
                raise RuntimeError(
                    "Robots.txt riboja API prieiga"
                )

            time.sleep(delay)

            request = Request(
                url,
                headers={
                    "User-Agent": AGENT,
                    "Accept": "application/json"
                }
            )

            with urlopen(request, timeout=60) as response:
                products = json.loads(response.read())
                total_pages = response.headers.get(
                    "X-WP-TotalPages"
                )

            if not isinstance(products, list):
                raise RuntimeError("Netinkamas API atsakymas")

            page_ids = tuple(p["id"] for p in products)

            if page_ids in seen_pages:
                raise RuntimeError("Kartojasi API puslapis")

            seen_pages.add(page_ids)

            for p in products:
                if not p.get("is_in_stock"):
                    continue

                if not p.get("is_purchasable"):
                    continue

                if p.get("is_on_backorder"):
                    continue

                if is_cd_product(p):
                    continue

                categories = {
                    c["id"] for c in p.get("categories", [])
                }

                if not categories.intersection(
                    NEW_CATEGORIES | USED_CATEGORIES
                ):
                    continue

                name = clean(p["name"])

                if "PARDUOTA" in name.upper():
                    continue

                if p["id"] in seen_products:
                    continue

                link = p["permalink"]

                key = source["name"] + ":" + link

                parts = re.split(
                    r"\s+[–—-]\s+", name, maxsplit=1
                )

                prices = p["prices"]

                amount = int(prices["price"]) / (
                    10 ** int(prices["currency_minor_unit"])
                )

                if categories.intersection(USED_CATEGORIES):
                    record_type = "naudoti"
                    label = "Naudota plokštelė"
                else:
                    record_type = "nauji"
                    label = "Nauja plokštelė"

                country = (
                    "lt"
                    if category in LT_CATEGORIES or categories.intersection(LT_CATEGORIES)
                    else "foreign"
                )

                results[key] = {
                    "id": key,
                    "artist": parts[0],
                    "album": parts[1] if len(parts) > 1 else "",
                    "price": f"{amount:.2f} €",
                    "price_value": amount,
                    "type": record_type,
                    "label": label,
                    "country_group": country,
                    "condition": table_value(
                        p, "Plokštelės būklė"
                    ),
                    "sleeve_condition": table_value(
                        p, "Viršelio būklė"
                    ),
                    "year": table_value(p, "Metai"),
                    "record_label": "",
                    "release_country": table_value(p, "Šalis"),
                    "catalog_number": table_value(p, "Leidimo Nr."),
                    "stock": p.get("low_stock_remaining"),
                    "source": source["name"],
                    "url": link,
                    "image": (
                        p["images"][0]["src"]
                        if p.get("images") else ""
                    )
                }

                seen_products.add(p["id"])

            print(
                "Vinilo namai:",
                "category", category,
                "page", page,
                "records", len(results),
                flush=True
            )

            if total_pages is not None:
                if page >= int(total_pages):
                    break
            elif len(products) < 100:
                break

        else:
            raise RuntimeError("Pasiekta puslapiu riba")

    if not results:
        raise RuntimeError("Vinilo namai: produktu nerasta")

    print(
        "Vinilo namai total:", len(results),
        "LT:", sum(
            r["country_group"] == "lt"
            for r in results.values()
        ),
        flush=True
    )

    return list(results.values())
