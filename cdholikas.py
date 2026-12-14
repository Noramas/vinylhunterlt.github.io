import re,time,math
from html import unescape
from urllib.parse import urljoin,urlsplit
from urllib.request import Request,urlopen
from urllib.robotparser import RobotFileParser
from muzikumas import clean
BASE="https://cdholikas.lt/"
AGENT="VinylHunterLT/0.5"
def fetch(url):
    with urlopen(Request(url,headers={"User-Agent":AGENT}),timeout=30) as r:
        if urlsplit(r.geturl()).hostname!="cdholikas.lt": raise RuntimeError("Unexpected redirect")
        return r.read().decode("utf-8","replace")
def check_cdholikas(source):
    rp=RobotFileParser()
    rules=fetch(BASE+"robots.txt")
    if not re.search(r"^User-agent:",rules,re.M|re.I): raise RuntimeError("Invalid robots")
    rp.parse(rules.splitlines())
    rate=rp.request_rate(AGENT)
    delay=max(15,rp.crawl_delay(AGENT) or 0,rate.seconds/rate.requests if rate and rate.requests else 0)
    records={}
    for slug,group in [("vinyl-lp-all","foreign"),("lietuviskos-vinilines-ploksteles","lt")]:
        if source.get("lt_only") and group!="lt": continue
        seen=set()
        expected=None
        page=1
        while True:
            url=BASE+"collections/"+slug+"?filter.v.availability=1"+("&page="+str(page) if page>1 else "")
            if not rp.can_fetch(AGENT,url): raise RuntimeError("Restricted")
            time.sleep(delay)
            h=fetch(url)
            count=re.search(r'Yra sandėlyje</span>\s*<span class="count">(\d+)</span>',h)
            if not count: raise RuntimeError("Missing stock count")
            if expected is None: expected=int(count.group(1))
            if expected!=int(count.group(1)): raise RuntimeError("Stock count changed")
            cards=re.split(r'<div class="f-column product-column">',h)[1:]
            for c in cards:
                pid=re.search(r'data-product-id="(\d+)"',c)
                title=re.search(r'<span class="reversed-link__text">(.*?)</span>',c,re.S)
                link=re.search(r'href="(/products/[^"]+)"',c)
                if not pid or not title or not link: raise RuntimeError("Missing card fields")
                key=source["name"]+":"+pid.group(1)
                if key in seen: raise RuntimeError("Repeated card")
                seen.add(key)
                name=clean(title.group(1))
                if not re.match(r'^Vinyl\s*\((?:\d*)LP\)',name,re.I): continue
                if any(w in name.lower() for w in ("preorder","pre-order","išankstinis","atvyksta")): continue
                name=re.sub(r'^Vinyl\s*\((?:\d*)LP\)\s*','',name,flags=re.I)
                parts=re.split(r'\s+[–—-]\s+',name,maxsplit=1)
                artist,album=parts if len(parts)==2 else ("",name)
                prices=re.findall(r'<span class="f-price-item f-price-item--(?:regular|sale)">\s*€([\d.,]+)\s*</span>',c)
                if not prices: raise RuntimeError("Missing price "+key)
                amount=float(prices[-1].replace(".","").replace(",","."))
                image=re.search(r'<img\b[^>]*?\s+src="([^"]+)"',c)
                records[key]=dict(id=key,artist=artist,album=album,price=f"{amount:.2f} €",price_value=amount,type="unknown",label="Būklė nenurodyta",country_group=group,condition="",sleeve_condition="",year="",record_label="",source=source["name"],url=urljoin(BASE,unescape(link.group(1))),image=urljoin(BASE,unescape(image.group(1))) if image else "")
            print("CDHOLIKAS",group,"PAGE",page,"CARDS",len(cards),"TOTAL",expected,flush=True)
            if len(seen)==expected: break
            if not cards or len(seen)>expected or page>=100: raise RuntimeError("Incomplete catalogue")
            page+=1
    return list(records.values())
