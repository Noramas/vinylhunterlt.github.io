import json
import time
import re
from datetime import datetime, timezone
from urllib.parse import urlsplit
from urllib.robotparser import RobotFileParser
from pathlib import Path
from vinylomania import fetch, read_stock, AGENT, BASE

ROOT = Path(__file__).resolve().parent
def load(name, default):
    p = ROOT / name
    return json.loads(p.read_text(encoding="utf-8")) if p.exists() else default

def main():
    records = load("records.json", [])
    data = load("stock_history.json", {})
    now = datetime.now(timezone.utc).isoformat()
    def observe(record, stock, at=now):
        if isinstance(stock, str) and stock.isdigit():
            stock = int(stock)
        if type(stock) is not int or stock < 0:
            return
        item = data.setdefault(record["id"], {"observations": []})
        item.update(artist=record.get("artist"), album=record.get("album"), source=record["source"], url=record.get("url"), last_checked=at)
        points = item["observations"]
        if not points or at > points[-1]["at"]:
            points.append({"at": at, "stock": stock})
        elif at < points[-1]["at"]:
            return
        item["stock"] = stock

    for r in records:
        if r.get("source") == "GreenLP" and not r.get("stock_stale"):
            if r.get("stock_checked_at"):
                observe(r, r.get("stock"), r["stock_checked_at"])
    candidates = [r for r in records if r.get("source") == "Vinylomania" and r.get("country_group") == "lt" and urlsplit(r.get("url", "")).hostname == "vinylomania.lt"]
    candidates.sort(key=lambda r: data.get(r["id"], {}).get("last_attempt", ""))
    try:
        rules = fetch(BASE + "/robots.txt")
        if not re.search(r"^User-agent:", rules, re.M | re.I):
            raise RuntimeError("Invalid robots response")
        robots = RobotFileParser()
        robots.parse(rules.splitlines())
        rate = robots.request_rate(AGENT)
        delay = max(15, robots.crawl_delay(AGENT) or 0, rate.seconds / rate.requests if rate and rate.requests else 0)
        started = time.monotonic()
        for r in candidates[:20]:
            if time.monotonic() - started + delay + 30 > 600:
                break
            if not robots.can_fetch(AGENT, r["url"]):
                continue
            item = data.setdefault(r["id"], {"observations": []})
            item["last_attempt"] = now
            time.sleep(delay)
            try:
                observe(r, read_stock(fetch(r["url"])))
            except Exception as exc:
                print(r["id"], str(exc), flush=True)
    except Exception as exc:
        print("Vinylomania:", str(exc), flush=True)
    (ROOT / "stock_history.json").write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")
    print("Stock records:", len(data), flush=True)

if __name__ == "__main__":
    main()
