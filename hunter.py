import json
import re
import time
import html
from pathlib import Path
from datetime import datetime, timezone
from zoneinfo import ZoneInfo
from urllib.request import Request, urlopen
from urllib.parse import urlparse, parse_qs, urlencode
from urllib.robotparser import RobotFileParser

BASE = Path(__file__).resolve().parent

def load(name, default=None):
    path = BASE / name
    if not path.exists():
        return default
    return json.loads(path.read_text(encoding="utf-8"))

def save(name, data):
    (BASE / name).write_text(
        json.dumps(data, ensure_ascii=False, indent=2),
        encoding="utf-8"
    )

def fetch(url):
    request = Request(
        url,
        headers={
            "User-Agent": "VinylHunterLT/0.3",
            "Accept": "application/json"
        }
    )
    with urlopen(request, timeout=30) as response:
        return json.loads(response.read())

def clean(text):
    return html.unescape(str(text or "")).replace(
        "\u200e", ""
    ).strip()

def attribute(product, taxonomy):
    for attr in product.get("attributes", []):
        if attr.get("taxonomy") == taxonomy:
            return ", ".join(
                clean(t["name"])
                for t in attr.get("terms", [])
            )
    return ""
def check_html_source(source):
    from html.parser import HTMLParser
    from urllib.parse import urljoin

    class ProductParser(HTMLParser):
        def __init__(self):
            super().__init__()
            self.products = []
            self.current = None
            self.next_url = None

        def handle_starttag(self, tag, attrs):
            a = dict(attrs)
            classes = a.get("class", "").split()

            if tag == "a" and "next" in classes:
                self.next_url = a.get("href")

            if tag == "li" and "type-product" in classes:
                self.current = {
                    "classes": classes,
                    "text": [],
                    "url": "",
                    "image": ""
                }

            if self.current is not None:
                if tag == "a" and not self.current["url"]:
                    self.current["url"] = a.get("href", "")

                if tag == "img" and not self.current["image"]:
                    self.current["image"] = (
                        a.get("data-src") or a.get("src", "")
                    )

        def handle_data(self, data):
            if self.current is not None:
                text = clean(data)
                if text:
                    self.current["text"].append(text)

        def handle_endtag(self, tag):
            if tag == "li" and self.current is not None:
                self.products.append(self.current)
                self.current = None

    url = source["url"]
    parsed = urlparse(url)
    base = f"{parsed.scheme}://{parsed.netloc}"

    robots = RobotFileParser()
    robots.set_url(base + "/robots.txt")
    robots.read()

    results = []
    seen = set()
    visited = set()

    for page_number in range(20):
        if url in visited:
            raise RuntimeError("Kartojasi puslapis")

        visited.add(url)

        if not robots.can_fetch("VinylHunterLT", url):
            raise RuntimeError("Robots.txt riboja prieiga")

        time.sleep(2)

        request = Request(url, headers={
            "User-Agent": "VinylHunterLT/0.4",
            "Accept": "text/html"
        })

        with urlopen(request, timeout=30) as response:
            page = response.read().decode(
                "utf-8", errors="replace"
            )

        parser = ProductParser()
        parser.feed(page)

        if not parser.products:
            raise RuntimeError("HTML produktai nerasti")

        for p in parser.products:
            text = " ".join(p["text"])

            if "PARDUOTA" in text.upper():
                continue

            if "instock" not in p["classes"]:
                continue

            if not p["url"] or not p["text"]:
                continue

            prices = re.findall(
                r"(\d+(?:[.,]\d{2})?)\s*€|€\s*(\d+(?:[.,]\d{2})?)",
                text
            )

            if not prices:
                continue

            amount = float(
                (prices[-1][0] or prices[-1][1])
                .replace(",", ".")
            )

            link = urljoin(url, p["url"])
            key = source["name"] + ":" + link

            if key in seen:
                continue

            seen.add(key)

            name = p["text"][0]

            parts = re.split(
                r"\s+[–—-]\s+", name, maxsplit=1
            )

            results.append({
                "id": key,
                "artist": parts[0],
                "album": parts[1] if len(parts) > 1 else "",
                "price": f"{amount:.2f} €",
                "price_value": amount,
                "type": "nauji",
                "label": "Nauja plokštelė",
                "country_group": "lt",
                "condition": "",
                "sleeve_condition": "",
                "year": "",
                "record_label": "",
                "source": source["name"],
                "url": link,
                "image": urljoin(url, p["image"])
                if p["image"] else ""
            })

        if not parser.next_url:
            break

        url = urljoin(url, parser.next_url)

    else:
        raise RuntimeError("Pasiekta puslapiu riba")

    if not results:
        raise RuntimeError("Tinkamu pasiulymu nerasta")

    return results
def check_source(source):
    if source["name"] == "Vinilo paštas":
        from vinilopastas import check_vinilopastas
        return check_vinilopastas(source)
    if source["name"] == "Suru Records":
        from suru import check_suru
        return check_suru(source)
    if source["name"] == "Muzika1.lt":
        from muzika1 import check_muzika1
        return check_muzika1(source)
    if source["name"] == "Pasidaryk Pats Records":
        from pasidarykpats import check_ppr
        return check_ppr(source)
    if source["name"] == "CDholikas":
        from cdholikas import check_cdholikas
        return check_cdholikas(source)
    if source["name"] == "Vinylomania":
        from vinylomania import check_vinylomania
        return check_vinylomania({**source, "lt_only": True, "check_stock": False})
    if source["name"] == "Vinilai.eu":
        from vinilaieu import check_vinilaieu
        return check_vinilaieu(source)
    if source["name"] == "Atlikėjų parduotuvės":
        from artists import check_artists
        return check_artists(source)

    if source["name"] == "Muzikumas":
        from muzikumas import check_muzikumas
        return check_muzikumas(source)

    if source["name"] == "Vinyloteka":
        from vinyloteka import check_vinyloteka
        return check_vinyloteka(source)
    if source["name"] == "Vinilo zona":
        from vinilozona import check_vinilozona
        return check_vinilozona(source)
    if source["name"] == "GreenLP":
        from greenlp import check_greenlp
        return check_greenlp(source)
    if source["name"] == "LPManija":
        from lpmanija import check_lpmanija
        return check_lpmanija(source)
    if source["name"] == "iMuzika":
        from imuzika import check_imuzika
        return check_imuzika(source)
    if source["name"] == "Vinilo namai":
        from vinilonamai import check_vinilonamai
        return check_vinilonamai(source)
    parsed = urlparse(source["url"])
    base = f"{parsed.scheme}://{parsed.netloc}"
    api = base + "/wp-json/wc/store/v1"

    robots = RobotFileParser()
    robots.set_url(base + "/robots.txt")
    robots.read()

    def get(path):
        url = api + path
        if not robots.can_fetch("VinylHunterLT", url):
            raise RuntimeError("Robots.txt riboja prieiga")
        time.sleep(2)
        return fetch(url)

    category_id = source.get("category_id")

    if not category_id:
        slug = parse_qs(parsed.query)["product_cat"][0]
        categories = get(
            "/products/categories?" +
            urlencode({"slug": slug})
        )
        matches = [
            c for c in categories
            if c.get("slug") == slug
        ]
        if not matches:
            raise RuntimeError("Kategorija nerasta")
        category_id = matches[0]["id"]

    results = []
    seen = set()

    for page in range(1, 21):
        products = get(
            "/products?" + urlencode({
                "category": category_id,
                "per_page": 50,
                "page": page,
                "orderby": "id",
                "order": "asc"
            })
        )

        if not isinstance(products, list):
            raise RuntimeError("Netinkamas API atsakymas")

        for p in products:
            category_ids = [
                c["id"] for c in p.get("categories", [])
            ]

            if category_id not in category_ids:
                continue

            if not p.get("is_in_stock"):
                continue

            if not p.get("is_purchasable"):
                continue

            name = clean(p["name"])

            if "PARDUOTA" in name.upper():
                continue

            key = source["name"] + ":" + str(p["id"])

            if key in seen:
                continue
            seen.add(key)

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

            record_type = source.get(
                "type", "nepatikslinta"
            )

            grade = condition.upper().strip()

            if grade in [
                "VG+", "VG", "G+", "G",
                "F", "P", "EX", "EX+"
            ]:
                record_type = "naudoti"

            if grade in [
                "SEALED", "FACTORY SEALED",
                "NAUJA", "UZPLĖŠTA",
                "NEATPLĖŠTA"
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

            results.append({
                "id": key,
                "artist": parts[0],
                "album": parts[1] if len(parts) > 1 else "",
                "price": f"{amount:.2f} €",
                "price_value": amount,
                "type": record_type,
                "label": labels.get(record_type, ""),
                "country_group": source.get(
                    "country_group", "unknown"
                ),
                "condition": condition,
                "sleeve_condition": sleeve,
                "year": year,
                "record_label": label,
                "source": source["name"],
                "url": p["permalink"],
                "image": p["images"][0]["src"]
                if p.get("images") else ""
            })

        if len(products) < 50:
            break
    else:
        raise RuntimeError("Pasiekta puslapiu riba")

    return results

def run_isolated(source, lt_only, limit):
    import subprocess
    import sys
    import tempfile
    import socket

    with tempfile.TemporaryDirectory() as tmp:
        output = str(Path(tmp) / "result.json")
        payload = json.dumps({**source, "lt_only": lt_only})
        print("Checking:", source["name"], "limit:", limit, flush=True)
        try:
            subprocess.run(
                [sys.executable, "-u", str(Path(__file__).resolve()),
                 "--source", payload, output],
                timeout=limit, check=True
            )
        except subprocess.TimeoutExpired:
            raise RuntimeError(f"Source timed out after {limit // 60} min")
        data = json.loads(Path(output).read_text(encoding="utf-8"))
        if "error" in data:
            raise RuntimeError(data["error"])
        return data["records"]

def artist_key(value):
    import unicodedata
    value = unicodedata.normalize("NFKD", str(value or "").casefold())
    return "".join(c for c in value if c.isalnum() and not unicodedata.combining(c))

# Explicitly verified Lithuanian artists; exact normalized names only.
LT_ARTISTS = {"sel", "natalijabunke", "akli", "lilasirinnomine"}

def classify_lithuanian(records, previous, history):
    known = LT_ARTISTS | {
        artist_key(r.get("artist")) for r in list(previous.values()) + list(records.values())
        if r.get("country_group") == "lt"
    }
    known -= {"", "various", "variousartists", "va", "unknown", "nezinomas", "ivairusatlikejai", "soundtrack"}
    changed = 0
    for key, r in records.items():
        if r.get("country_group") == "foreign" and (
            artist_key(r.get("artist")) in known
            or previous.get(key, {}).get("country_group") == "lt"
            or history.get(key, {}).get("country_group") == "lt"
        ):
            # Keep the shop classification to avoid expiring inferred LT offers
            # during a scan limited to the shop’s Lithuanian category.
            r.setdefault("source_country_group", r["country_group"])
            r["country_group"] = "lt"
            changed += 1
        if r.get("country_group") == "lt":
            history.setdefault(key, {})["country_group"] = "lt"
    return changed

def main():
    now = datetime.now(timezone.utc).isoformat()
    from vinilonamai import is_cd_record
    old = [r for r in load("records.json", []) if not is_cd_record(r)]
    previous = {r["id"]: r for r in old}
    history = load("history.json", {})
    records = previous.copy()

    errors = []
    checked = []
    new_count = 0
    prior_status = load("status.json", {})
    source_attempts = prior_status.get("source_attempts", {})
    full_retries = prior_status.get("full_retries", {})
    full_success = prior_status.get("full_success", {})
    forced = set()
    skipped = []
    night = datetime.now(ZoneInfo("Europe/Vilnius")).hour < 5
    mixed = {"Vinilo namai", "Vinyloteka", "iMuzika", "Vinilo zona", "Muzikumas", "CDholikas", "Pasidaryk Pats Records", "Muzika1.lt", "Vinilo paštas"}

    import os
    once_shop = os.environ.get("FULL_IMPORT_SHOP") or ("Pasidaryk Pats Records" if os.environ.get("PPR_FULL_ONCE") == "1" else "")
    ppr_once = bool(once_shop)
    forced = set(filter(None, os.environ.get("RETRY_FULL_SHOPS", "").split("|")))
    retry_only = bool(forced)
    tasks = []
    full_tasks = set()
    for source in load("sources.json", []):
        if not source.get("enabled"):
            continue

        name = source["name"]
        if (ppr_once and name != once_shop) or (retry_only and name not in forced):
            continue
        if name == "Atlikėjų parduotuvės":
            from artists import SHOPS
            for seller, artist, start in SHOPS:
                key = name + ":" + start
                last = source_attempts.get(key)
                if last and (datetime.fromisoformat(now)-datetime.fromisoformat(last)).total_seconds() < 3600:
                    skipped.append(name + " – " + artist)
                    continue
                source_attempts[key] = now
                tasks.append(({**source, "artist_shop": start, "artist_filter": artist, "seller_filter": seller}, False, 900))
            continue
        pending = full_retries.get(name)
        due = bool(pending and pending.get("count", 0) < 3 and
                   (datetime.fromisoformat(now) - datetime.fromisoformat(pending["at"])).total_seconds() >= 7200)
        full = (night or ppr_once or name in forced or due) and name in mixed | {"Vinilai.eu"}
        lt_only = (name in mixed and not full) or name == "Vinylomania"
        if name == "Vinilai.eu" and not full:
            skipped.append(name)
            continue
        attempt_key = name + (":full" if full else ":lt")
        interval = 86400 if full else 3600 if name == "Atlikėjų parduotuvės" else 0
        # Allow a daily scan even if yesterday started slightly later.
        last = source_attempts.get(attempt_key)
        if name not in forced and not due and not ppr_once and last and ((full and datetime.fromisoformat(last).astimezone(ZoneInfo("Europe/Vilnius")).date() == datetime.now(ZoneInfo("Europe/Vilnius")).date()) or (not full and (datetime.fromisoformat(now)-datetime.fromisoformat(last)).total_seconds() < interval)):
            skipped.append(name)
            continue
        source_attempts[attempt_key] = now
        tasks.append((source, lt_only, 7200 if full else 900))
        if full:
            full_tasks.add(name)

    from concurrent.futures import ThreadPoolExecutor
    from threading import Lock
    artist_host_lock = Lock()
    def execute(source, lt_only, limit):
        if source.get("artist_shop") and source.get("seller_filter") == "Muzikos herojai":
            with artist_host_lock:
                return run_isolated(source, lt_only, limit)
        return run_isolated(source, lt_only, limit)
    with ThreadPoolExecutor(max_workers=max(1, len(tasks))) as pool:
        futures = [(source, lt_only, pool.submit(execute, source, lt_only, limit))
                   for source, lt_only, limit in tasks]
        results = []
        for source, lt_only, future in futures:
            try:
                results.append((source, lt_only, future.result(), None))
            except Exception as error:
                results.append((source, lt_only, None, error))

    for source, lt_only, found, error in results:
        try:
            if error is not None:
                raise error
            if lt_only:
                found = [r for r in found if r.get("country_group") == "lt"]
                if not found:
                    raise RuntimeError("No Lithuanian records; preserving previous catalog")

            for key in list(records):
                if records[key].get("source") == source["name"] and (not lt_only or records[key].get("source_country_group", records[key].get("country_group")) == "lt") and (not source.get("artist_shop") or (records[key].get("artist") == source["artist_filter"] and records[key].get("seller") == source["seller_filter"])):
                    del records[key]

            for record in found:
                key = record["id"]
                prior = previous.get(key, {})
                known = history.get(key, {})
                if record.get("stock") is None and prior.get("stock") is not None:
                    record["stock"] = prior["stock"]
                    record["stock_stale"] = True

                record["first_seen"] = known.get(
                    "first_seen",
                    prior.get("first_seen", now)
                )

                if key not in history and key not in previous:
                    new_count += 1

                old_price = known.get(
                    "price", prior.get("price")
                )

                if old_price and old_price != record["price"]:
                    record["previous_price"] = old_price
                    record["price_changed_at"] = now
                elif prior.get("previous_price"):
                    record["previous_price"] = prior["previous_price"]
                    record["price_changed_at"] = prior.get(
                        "price_changed_at"
                    )

                history[key] = {
                    "first_seen": record["first_seen"],
                    "price": record["price"],
                    "country_group": "lt" if known.get("country_group") == "lt" or prior.get("country_group") == "lt" or record.get("country_group") == "lt" else record.get("country_group")
                }

                if record.get("source") == "GreenLP" and type(record.get("stock")) is int and not record.get("stock_stale"):
                    record["stock_checked_at"] = now
                records[key] = record

            if source["name"] in full_tasks:
                full_retries.pop(source["name"], None)
                full_success[source["name"]] = datetime.now(timezone.utc).isoformat()
            checked.append(source["name"] + (" – " + source["artist_filter"] if source.get("artist_shop") else ""))

        except Exception as error:
            if source["name"] in full_tasks:
                old_retry = full_retries.get(source["name"], {})
                today = datetime.now(ZoneInfo("Europe/Vilnius")).date().isoformat()
                count = old_retry.get("count", 0) if old_retry.get("day") == today else 0
                full_retries[source["name"]] = {"at": datetime.now(timezone.utc).isoformat(), "day": today, "count": count + 1, "error": str(error)}
            errors.append({
                "source": source["name"] + (" – " + source["artist_filter"] if source.get("artist_shop") else ""),
                "error": str(error)
            })

    if ppr_once and errors:
        raise RuntimeError(str(errors))
    print("Corrected Lithuanian classifications:", classify_lithuanian(records, previous, history))
    final_records = sorted(
        (r for r in records.values() if not is_cd_record(r)),
        key=lambda r: r.get("first_seen", ""),
        reverse=True
    )

    save("records.json", final_records)
    save("history.json", history)

    save("status.json", {
        "last_check": now,
        "total_records": len(final_records),
        "new_records": new_count,
        "lithuanian_records": sum(
            r.get("country_group") == "lt"
            for r in final_records
        ),
        "checked_sources": checked,
        "source_attempts": source_attempts,
        "full_retries": full_retries,
        "full_success": full_success,
        "skipped_sources": skipped,
        "errors": errors,
        "mode": "live"
    })

    print("Records:", len(final_records))
    print("Errors:", errors)

if __name__ == "__main__":
    import sys
    import socket
    socket.setdefaulttimeout(30)
    if len(sys.argv) == 4 and sys.argv[1] == "--source":
        import urllib.error
        source = json.loads(sys.argv[2])
        for attempt in range(3):
            try:
                result = check_source(source)
                Path(sys.argv[3]).write_text(json.dumps({"records": result}, ensure_ascii=False), encoding="utf-8")
                break
            except (urllib.error.URLError, TimeoutError, OSError) as exc:
                print(source["name"], "network attempt", attempt + 1, str(exc), flush=True)
                if attempt == 2 or isinstance(exc, urllib.error.HTTPError):
                    Path(sys.argv[3]).write_text(json.dumps({"error": str(exc)}), encoding="utf-8")
                    break
                time.sleep(15 * (attempt + 1))
            except Exception as exc:
                Path(sys.argv[3]).write_text(json.dumps({"error": str(exc)}), encoding="utf-8")
                break
    else:
        main()
