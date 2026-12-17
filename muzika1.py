import re,time
from html import unescape
from urllib.request import Request,urlopen
from urllib.error import HTTPError
from urllib.robotparser import RobotFileParser
from urllib.parse import urljoin
BASE="https://muzika1.lt"
AGENT="VinylHunterLT/0.5"
def fetch(url):
    with urlopen(Request(url,headers={"User-Agent":AGENT}),timeout=30) as r:
        return r.read().decode("utf-8","replace")
def clean(s):
    return " ".join(unescape(re.sub(r"<[^>]+>"," ",s)).split())
def field(c,pattern):
    m=re.search(pattern,c,re.S)
    return clean(m.group(1)) if m else ""
def check_muzika1(source):
    rp=RobotFileParser()
    try: rp.parse(fetch(BASE+"/robots.txt").splitlines())
    except HTTPError as e:
        if e.code not in (404,410): raise
        rp.parse([])
    rate=rp.request_rate(AGENT)
    delay=max(15,rp.crawl_delay(AGENT) or 0,rate.seconds/rate.requests if rate and rate.requests else 0)
    records={}
    local=set()
    for path,group in [("/collection/lithuanian-vinyl","lt"),("/shop","foreign")]:
        if group=="foreign" and source.get("lt_only"): break
        seen=set()
        for page in range(1,401):
            url=BASE+path+("/page/"+str(page) if page>1 else "")
            if not rp.can_fetch(AGENT,url): raise RuntimeError("Robots restriction")
            time.sleep(delay)
            h=fetch(url)
            cards=re.findall(r'<form\b[^>]*class="[^"]*oe_product_cart[^"]*"[^>]*>.*?</form>',h,re.S)
            if not cards: raise RuntimeError("Missing catalogue cards")
            for c in cards:
                link=field(c,r'<a\b[^>]*href="(/shop/[^"]+)"[^>]*class="[^"]*oe_product_image_link')
                pid=re.search(r'-(\d+)$',link)
                if not pid: raise RuntimeError("Missing product link")
                pid=pid.group(1)
                if pid in seen: raise RuntimeError("Duplicate catalogue page or product")
                seen.add(pid)
                if group=="lt": local.add(pid)
                elif pid in local: continue
                fmt=field(c,r'<span class="m1-card-meta-part">(.*?)</span>')
                if not re.search(r'\b(?:\d+\s*)?LP\b|\bvinyl\b|\b[127][02]?"',fmt,re.I): continue
                if not re.search(r'<button\b[^>]*aria-label="Į krepšelį"',c): continue
                price=field(c,r'aria-label="Pardavimo kaina"[^>]*>\s*<span class="oe_currency_value">(.*?)</span>')
                if not price: raise RuntimeError("Missing sale price")
                amount=float(price.replace(" ","").replace(",","."))
                if amount<=0: continue
                artist=field(c,r'<span class="m1-card-artist">(.*?)</span>')
                album=field(c,r'<span class="m1-card-title">(.*?)</span>')
                if not artist:
                    parts=re.split(r'\s+[–—-]\s+|:\s+',album,maxsplit=1)
                    if len(parts)==2: artist,album=parts
                if not album: raise RuntimeError("Missing album")
                img=field(c,r'<img\b[^>]*src="([^"]+)"')
                key=source["name"]+":"+pid
                records[key]=dict(id=key,artist=artist,album=album,price=f"{amount:.2f} €",price_value=amount,type="nauji",label="Nauja plokštelė",country_group=group,condition="",sleeve_condition="",year="",record_label="",source=source["name"],url=urljoin(BASE,link),image=urljoin(BASE,img) if img else "")
            print("Muzika1",group,page,len(cards),len(records),flush=True)
            next_path=path+"/page/"+str(page+1)
            if not re.search(r'href="'+re.escape(next_path)+r'(?:[?"][^>]*|")',h):
                if len(cards)==24 and not re.search(r'page-item disabled[^>]*>\s*<a[^>]*>\s*<span[^>]*aria-label="Next"',h): raise RuntimeError("Unverified final page")
                break
        else: raise RuntimeError("Page limit")
    if not records: raise RuntimeError("No eligible LPs")
    return list(records.values())
