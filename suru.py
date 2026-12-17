import re,time
from html import unescape
from urllib.request import Request,urlopen
from urllib.error import HTTPError
from urllib.robotparser import RobotFileParser
from urllib.parse import urljoin,urlsplit
BASE="https://www.suru.lt"
AGENT="VinylHunterLT/0.5"
def fetch(url):
    with urlopen(Request(url,headers={"User-Agent":AGENT}),timeout=30) as r:
        return r.read().decode("utf-8","replace")
def clean(s):
    return " ".join(unescape(re.sub(r"<[^>]+>"," ",s)).split())
def check_suru(source):
    rp=RobotFileParser()
    try: rp.parse(fetch(BASE+"/robots.txt").splitlines())
    except HTTPError as e:
        if e.code not in (404,410): raise
        rp.parse([])
    rate=rp.request_rate(AGENT)
    delay=max(15,rp.crawl_delay(AGENT) or 0,rate.seconds/rate.requests if rate and rate.requests else 0)
    url=BASE+"/suru-records/"
    records=[]
    seen=set()
    pages=set()
    while url:
        if url in pages or len(pages)>=50: raise RuntimeError("Pagination loop")
        if urlsplit(url).query or not rp.can_fetch(AGENT,url): raise RuntimeError("Unsafe or restricted URL")
        pages.add(url)
        time.sleep(delay)
        h=fetch(url)
        cards=re.findall(r'<article\b([^>]*\btype-product\b[^>]*)>(.*?)</article>',h,re.S)
        if not cards: raise RuntimeError("No product cards")
        for attrs,c in cards:
            if "product_cat-vinyls" not in attrs or "outofstock" in attrs or "instock" not in attrs: continue
            pid=re.search(r'data-post-id="(\d+)"',attrs)
            link=re.search(r'<a\b[^>]*href="(https://www\.suru\.lt/product/[^"?]+)"',c)
            title=re.search(r'<h2\b[^>]*class="woocommerce-loop-product__title"[^>]*>(.*?)</h2>',c,re.S)
            img=re.search(r'<img\b[^>]*src="([^"]+)"',c)
            if not all((pid,link,title,img)): raise RuntimeError("Incomplete product")
            if pid.group(1) in seen: raise RuntimeError("Duplicate product")
            seen.add(pid.group(1))
            p=re.search(r'<span class="price">(.*?)</a>',c,re.S)
            if not p: continue
            pricehtml=re.sub(r'<del\b[^>]*>.*?</del>','',p.group(1),flags=re.S)
            prices=re.findall(r'<bdi>(.*?)</bdi>',pricehtml,re.S)
            if len(prices)!=1: continue
            amount=float(clean(prices[0]).replace("€","").replace(" ","").replace(",","."))
            if amount<=0: continue
            name=clean(title.group(1))
            parts=re.split(r'\s+[–—-]\s+|\s+„',name,maxsplit=1)
            artist,album=parts if len(parts)==2 else ("",name)
            album=re.sub(r'\s+\d{1,2}[″"]\s*LP\s*$','',album).rstrip('“')
            records.append(dict(id=source["name"]+":"+pid.group(1),artist=artist,album=album,price=f"{amount:.2f} €",price_value=amount,type="nauji",label="Nauja plokštelė",country_group="lt",condition="",sleeve_condition="",year="",record_label="",source=source["name"],url=link.group(1),image=unescape(img.group(1))))
        n=re.search(r'<a\b[^>]*class="[^"]*\bnext\b[^"]*page-numbers[^"]*"[^>]*href="([^"]+)"|<a\b[^>]*href="([^"]+)"[^>]*class="[^"]*\bnext\b[^"]*page-numbers',h)
        url=urljoin(BASE,unescape(n.group(1) or n.group(2))) if n else None
        if url and urlsplit(url).hostname!="www.suru.lt": raise RuntimeError("Unexpected pagination host")
    if not records: raise RuntimeError("No available vinyl")
    print("Suru Records",len(records),flush=True)
    return records
