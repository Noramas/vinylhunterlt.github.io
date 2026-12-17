import re,time
from html import unescape
from urllib.request import Request,urlopen
from urllib.error import HTTPError
from urllib.robotparser import RobotFileParser
BASE="https://pasidarykpatsrecords.lt"
AGENT="VinylHunterLT/0.5"
def fetch(url):
    with urlopen(Request(url,headers={"User-Agent":AGENT}),timeout=30) as r:
        return r.read().decode("utf-8","replace")
def clean(s):
    return " ".join(unescape(re.sub(r"<[^>]+>"," ",s)).replace("\u200e","").split())
def check_ppr(source):
    rp=RobotFileParser()
    try: rp.parse(fetch(BASE+"/robots.txt").splitlines())
    except HTTPError as e:
        if e.code not in (404,410): raise
        rp.parse([])
    rate=rp.request_rate(AGENT)
    delay=max(15,rp.crawl_delay(AGENT) or 0,rate.seconds/rate.requests if rate and rate.requests else 0)
    records={}
    local_ids=set()
    for path,group in [("/vietiniai","lt"),("/lp-877","foreign")]:
        if group=="foreign" and source.get("lt_only"): break
        seen=set()
        page=1
        while True:
            url=BASE+path+("?page="+str(page) if page>1 else "")
            if not rp.can_fetch(AGENT,url): raise RuntimeError("Robots restriction")
            time.sleep(delay)
            h=fetch(url)
            count=re.search(r"Rodoma\s+(\d+)\s+iki\s+(\d+)\s+iš\s+(\d+)\s+\((\d+)",h)
            if not count: raise RuntimeError("Missing catalogue count")
            start,end,total,pages=map(int,count.groups())
            cards=re.findall(r'<article\b[^>]*data-product-id="(\d+)"[^>]*>(.*?)</article>',h,re.S)
            if len(cards)!=end-start+1: raise RuntimeError("Incomplete page")
            for pid,c in cards:
                if pid in seen: raise RuntimeError("Duplicate page")
                seen.add(pid)
                if group=="lt": local_ids.add(pid)
                elif pid in local_ids: continue
                title=re.search(r'<h4>\s*<a href="([^"]+)">(.*?)</a>',c,re.S)
                price=re.search(r'<div class="price">(.*?)</div>',c,re.S)
                if not title or not price: raise RuntimeError("Missing card fields")
                name=clean(title.group(2))
                fmt=re.search(r'\s*/\s*((?:\d+\s*x?\s*)?LP(?:\s*x\s*\d+)?|vinyl)\b(.*)$',name,re.I)
                if not fmt or re.search(r'\b(?:CD|MC|cassette|USB|kasetė)\b',fmt.group(2),re.I): continue
                if re.search(r'išparduota',clean(price.group(1)),re.I): continue
                amounts=re.findall(r'(\d+(?:[.,]\d{2})?)\s*€',clean(price.group(1)))
                if len(amounts)!=1: continue
                amount=float(amounts[0].replace(",","."))
                if amount<=0: continue
                name=name[:fmt.start()].strip()
                parts=re.split(r'\s+[–—-]\s+',name,maxsplit=1)
                artist,album=parts if len(parts)==2 else ("",name)
                img=re.search(r'<img\s+src="([^"]+)"',c)
                key=source["name"]+":"+pid
                records[key]=dict(id=key,artist=artist,album=album,price=f"{amount:.2f} €",price_value=amount,type="nauji",label="Nauja plokštelė",country_group=group,condition="",sleeve_condition="",year="",record_label="",source=source["name"],url=unescape(title.group(1)),image=unescape(img.group(1)) if img else "")
            print("PPR",group,page,len(cards),len(records),flush=True)
            if page==pages:
                if len(seen)!=total: raise RuntimeError("Incomplete catalogue")
                break
            if page>=100: raise RuntimeError("Page limit")
            page+=1
    if not records: raise RuntimeError("No eligible LPs")
    return list(records.values())
