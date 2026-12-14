import re,time
from html import unescape
from urllib.request import Request,urlopen
from urllib.parse import urljoin,urlsplit
from urllib.robotparser import RobotFileParser
from muzikumas import clean
BASE="https://vinilai.eu"
AGENT="VinylHunterLT/0.5"
def fetch(url):
    with urlopen(Request(url,headers={"User-Agent":AGENT}),timeout=30) as r:
        if urlsplit(r.geturl()).hostname not in ("vinilai.eu","www.vinilai.eu"):
            raise RuntimeError("Unexpected redirect")
        return r.read().decode("utf-8","replace")
def check_vinilaieu(source,page_limit=None):
    rules=fetch(BASE+"/robots.txt")
    if not re.search(r"^User-agent:",rules,re.M|re.I):
        raise RuntimeError("Invalid robots")
    rp=RobotFileParser()
    rp.parse(rules.splitlines())
    rate=rp.request_rate(AGENT)
    delay=max(15,rp.crawl_delay(AGENT) or 0,rate.seconds/rate.requests if rate and rate.requests else 0)
    def get(url):
        if urlsplit(url).hostname not in ("vinilai.eu","www.vinilai.eu") or not rp.can_fetch(AGENT,url):
            raise RuntimeError("Restricted URL")
        time.sleep(delay)
        return fetch(url)
    url=BASE+"/"
    seen=set()
    pages=set()
    rows=[]
    expected=None
    while url:
        if url in pages or len(pages)>=100:
            raise RuntimeError("Invalid pagination")
        pages.add(url)
        html=get(url)
        count=re.search(r'Rodoma\s+[\d–&;ndash-]+\s+iš\s+(\d+)',html)
        if not count:
            raise RuntimeError("Missing count")
        total=int(count.group(1))
        if expected is not None and total!=expected:
            raise RuntimeError("Catalog changed")
        expected=total
        cards=re.findall(r'<li\b[^>]*class="([^"]*\btype-product\b[^"]*)"[^>]*>(.*?)</li>',html,re.S)
        if not cards:
            raise RuntimeError("Missing cards")
        for classes,card in cards:
            flags=set(classes.split())
            pid=re.search(r'\bpost-(\d+)\b',classes)
            if not pid or pid.group(1) in seen:
                raise RuntimeError("Invalid product ID")
            seen.add(pid.group(1))
            if not {"instock","purchasable","product-type-simple"}<=flags or "add_to_cart_button" not in card or "onbackorder" in flags:
                continue
            if any(w in clean(card).lower() for w in ("atvyksta","užsakoma","preorder","pre-order","išankstinis")):
                continue
            link=re.search(r'<a href="([^"]+)" class="woocommerce-LoopProduct-link',card)
            title=re.search(r'<h2[^>]*>(.*?)</h2>',card,re.S)
            amounts=re.findall(r'<bdi>(.*?)</bdi>',card,re.S)
            image=re.search(r'<img\b[^>]*\ssrc="([^"]+)"',card)
            if not link or not title or not amounts:
                raise RuntimeError("Missing product data")
            product=urljoin(url,unescape(link.group(1)))
            detail=get(product)
            short=re.search(r'<div\b[^>]*class="[^"]*woocommerce-product-details__short-description[^"]*"[^>]*>(.*?)</div>',detail,re.S)
            if not short:
                print("SKIP missing format",product,flush=True)
                continue
            meta=clean(short.group(1))
            fmt=re.search(r'Format:\s*(.*?)\s*Country:',meta,re.I)
            if not fmt or not re.search(r'\bVinyl\b',fmt.group(1),re.I):
                continue
            year=re.search(r'Released:\s*[^:]*?\b((?:19|20)\d{2})\b',meta,re.I)
            label=re.search(r'Label:\s*(.*?)\s*Format:',meta,re.I)
            name=clean(title.group(1)).replace("\u200e","").replace("\u200f","")
            parts=re.split(r'\s+[–—-]\s+',name,maxsplit=1)
            artist,album=parts if len(parts)==2 else ("",name)
            amount=float(clean(amounts[-1]).replace("€","").strip().replace(",","."))
            if amount<=0:
                raise RuntimeError("Invalid price")
            rows.append(dict(id=source["name"]+":"+pid.group(1),artist=artist,album=album,price=f"{amount:.2f} €",price_value=amount,type="unknown",label="Būklė nenurodyta",country_group="lt" if "product_cat-lietuviu" in flags else "foreign",condition="",sleeve_condition="",year=year.group(1) if year else "",record_label=label.group(1) if label else "",source=source["name"],url=product,image=urljoin(url,unescape(image.group(1))) if image else ""))
        print("PAGE",len(pages),"SEEN",len(seen),"OFFERS",len(rows),flush=True)
        if page_limit and len(pages)>=page_limit:
            break
        nxt=re.search(r'<a[^>]*class="next page-numbers"[^>]*href="([^"]+)"',html)
        url=urljoin(url,unescape(nxt.group(1))) if nxt else None
    if not page_limit and len(seen)!=expected:
        raise RuntimeError("Incomplete catalog")
    return rows
