import json
import re
import time
import html
from urllib.request import Request, urlopen
from urllib.robotparser import RobotFileParser
from urllib.parse import urlencode, urlparse

BASE = "https://vinilozona.lt"
AGENT = "VinylHunterLT/0.8"

VINYL_CATEGORIES = {
    15, 19, 20, 21, 22, 23,
    39, 54, 684, 906
}

CD_CATEGORIES = {24, 56, 946, 947}


def fetch(url):
    time.sleep(3)

    request = Request(url, headers={
        "User-Agent": AGENT
    })

    with urlopen(request, timeout=90) as response:
        return response.read().decode("utf-8")


def clean(text):
    return html.unescape(
        str(text or "")
    ).replace("\u200e", "").strip()


def attribute(product, taxonomy):
    for attr in product.get("attributes", []):
        if attr.get("taxonomy") == taxonomy:
            return ", ".join(
                clean(t["name"])
                for t in attr.get("terms", [])
            )
    return ""


def check_vinilozona(source):
    robots = RobotFileParser()
    robots.parse(
        fetch(BASE + "/robots.txt").splitlines()
    )

    records = []
    seen = set()
    page = 1

    while True:
        params = urlencode({
            "stock_status": "instock",
            "per_page": 100,
            "orderby": "id",
            "order": "asc",
            "page": page,
            **({"category":19} if source.get("lt_only") else {})
        })

        url = BASE + "/wp-json/wc/store/v1/products?" + params

        if not robots.can_fetch(AGENT, url):
            raise RuntimeError("Vinilo zona robots.txt riboja prieiga")

        products = json.loads(fetch(url))

        if not isinstance(products, list):
            raise RuntimeError("Netinkamas Vinilo zona API atsakymas")

        if not products:
            break

        page_ids = {p["id"] for p in products}

        if page_ids & seen:
            raise RuntimeError("Vinilo zona puslapiai kartojasi")

        seen.update(page_ids)

        for p in products:

            if not p.get("is_in_stock"):
                continue

            if not p.get("is_purchasable"):
                continue

            if p.get("is_on_backorder"):
                continue

            name = clean(p["name"])

            if "PARDUOTA" in name.upper():
                continue

            category_ids = {
                c["id"] for c in p.get("categories", [])
            }

            link = p.get("permalink", "")
            link_path = urlparse(link).path.lower()

            description = clean(
                re.sub(
                    r"<[^>]+>", " ",
                    p.get("short_description", "")
                )
            )

            if category_ids & CD_CATEGORIES:
                continue

            if re.search(
                r"/(?:cd|naudoti-cd|nauji-cd|lietuviski-cd)/",
                link_path
            ):
                continue

            if re.search(
                r"Format:\s*(?:\d+\s*x\s*)?(?:CD|Cassette)\b",
                description,
                re.I
            ):
                continue

            is_vinyl = (
                bool(category_ids & VINYL_CATEGORIES)
                or bool(re.search(
                    r"\b(?:Vinyl|LP|vinilas)\b",
                    description,
                    re.I
                ))
                or "/lietuviska/" in link_path
            )

            if not is_vinyl:
                continue

            country = "lt" if (
                19 in category_ids
                or "/lietuviska/" in link_path
            ) else "foreign"

            parts = re.split(
                r"\s+[–—-]\s+", name, maxsplit=1
            )

            condition = attribute(
                p, "pa_ploksteles-bukle"
            )

            sleeve = attribute(
                p, "pa_virselio-bukle"
            )

            year = attribute(p, "pa_metai")
            label = attribute(p, "pa_irasu-kompanija")

            grade = condition.upper().strip()

            record_type = "nepatikslinta"

            if 23 in category_ids:
                record_type = "nauji"

            if grade in [
                "VG+", "VG", "VG-", "G+", "G",
                "G-", "F", "P", "EX", "EX+"
            ]:
                record_type = "naudoti"

            if grade in [
                "SEALED", "FACTORY SEALED",
                "NAUJA", "NEATPLĖŠTA"
            ]:
                record_type = "nauji"

            labels = {
                "nauji": "Nauja plokštelė",
                "naudoti": "Naudota plokštelė",
                "nepatikslinta": "Būklė nepatikslinta"
            }

            prices = p["prices"]

            amount = int(prices["price"]) / (
                10 ** int(prices["currency_minor_unit"])
            )

            records.append({
                "id": "Vinilo zona:" + str(p["id"]),
                "artist": parts[0],
                "album": parts[1] if len(parts) > 1 else "",
                "price": f"{amount:.2f} €",
                "price_value": amount,
                "type": record_type,
                "label": labels[record_type],
                "country_group": country,
                "condition": condition,
                "sleeve_condition": sleeve,
                "year": year,
                "record_label": label,
                "source": source["name"],
                "url": link,
                "image": p["images"][0]["src"]
                if p.get("images") else ""
            })

        print(
            f"Vinilo zona: puslapis {page}, "
            f"rasta {len(records)}"
        )

        if len(products) < 100:
            break

        page += 1

    if not records:
        raise RuntimeError("Vinilo zona ploksteles nerastos")

    print("Lietuviskos:", sum(
        r["country_group"] == "lt" for r in records
    ))

    print("Uzsienietiskos:", sum(
        r["country_group"] == "foreign" for r in records
    ))

    return records
