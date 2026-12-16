"""Live, read-only crafting quote service. Uses a fixed, attributed public CSV.
No credentials, arbitrary URLs, bulk CSV relay or background polling.
"""
import csv, datetime, html, io, json, math, os, pathlib, re, sys, threading, time
import urllib.request
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import urlsplit

ROOT=pathlib.Path(__file__).resolve().parent/"public"
URL="https://data.azerothauctions.com/forever/tw/pvp-alliance.csv"
ATTRIBUTION="Data: AzerothAuctions (https://azerothauctions.com)"
MATERIALS={10940,10938,10939,10998,10978,11083,11082,11084,11134,11138,11137,11135,11139,11174,11177,11176,11175,11178,16202,16204,16203,14343,14344}
def recipe_materials():
    ids=set(MATERIALS)
    try:
        page=(ROOT/"index.html").read_text(encoding="utf-8")
        raw=re.search(r'<script id="buildSnapshot" type="application/json">(.*?)</script>',page,re.S).group(1)
        for recipe in json.loads(raw).get("catalog",{}).get("recipes",[]):
            for a in recipe.get("reagents",[]) or []:
                if isinstance(a,list) and len(a)>=2 and isinstance(a[0],int) and a[0]>0:ids.add(a[0])
    except Exception as e:print("catalog scope fallback:",str(e)[:150],flush=True)
    return ids

def parse_quotes(data,ids,now):
    reader=csv.DictReader(io.StringIO(data.lstrip("\ufeff")))
    required={"item_id","variant_key","min_buyout","median","quantity","updated_at"}
    if not required.issubset(reader.fieldnames or []):raise ValueError("CSV schema mismatch")
    quotes={}; dates={}; seen=0; variants=0; expired=0
    for r in reader:
        try:
            id=int(r["item_id"])
            if id not in ids:continue
            seen+=1
            if (r["variant_key"] or "").strip():variants+=1;continue
            p=int(r["min_buyout"])
            dt=datetime.datetime.fromisoformat(r["updated_at"].replace("Z","+00:00"))
            if dt.tzinfo is None:raise ValueError("timestamp missing UTC offset")
            stamp=int(dt.timestamp())
            if p<=0 or stamp>now+600:continue
            if now-stamp>7200:expired+=1;continue
            if dates.get(id,0)>=stamp:continue
            v={"price":p,"stamp":stamp}
            for src,dst in [("median","median"),("quantity","qty"),("num_auctions","auctions")]:
                try:
                    x=int(r.get(src) or "")
                    if x>=0:v[dst]=x
                except (ValueError,TypeError):pass
            try:
                x=float(r.get("sales_per_day") or "")
                if math.isfinite(x) and x>=0:v["sales"]=x
            except (ValueError,TypeError):pass
            quotes[id]=v;dates[id]=stamp
        except (ValueError,TypeError,KeyError,OverflowError):continue
    return {"market":"forever.pvp.alliance.tw","source":"AzerothAuctions · 台灣 PvP 聯盟（主機即時更新）","attribution":ATTRIBUTION,"stamp":min(dates.values()) if dates else 0,"checked_at":int(now),"prices":quotes,"coverage":{"requested":len(ids),"quoted":len(quotes),"variant_rows":variants,"expired_rows":expired,"matched_rows":seen}}

# Optional direct Blizzard Game Data access, enabled only by private environment variables.
import base64, concurrent.futures, email.utils
def blizzard_quotes(ids):
    client=os.environ.get("BLIZZARD_CLIENT_ID")
    secret=os.environ.get("BLIZZARD_CLIENT_SECRET")
    if not client or not secret:raise ValueError("尚未設定暴雪官方 API 憑證")
    auth=base64.b64encode((client+":"+secret).encode()).decode()
    req=urllib.request.Request("https://oauth.battle.net/token",data=b"grant_type=client_credentials",headers={"Authorization":"Basic "+auth,"Content-Type":"application/x-www-form-urlencoded","User-Agent":"ForeverGoldLab/0.6.0"})
    with urllib.request.urlopen(req,timeout=15) as r:token=json.load(r)["access_token"]
    base="https://tw.api.blizzard.com/data/wow/ruleset/1/auctions/110"
    def read(suffix):
        req=urllib.request.Request(base+suffix+"?namespace=dynamic-forever-tw&locale=zh_TW",headers={"Authorization":"Bearer "+token,"User-Agent":"ForeverGoldLab/0.6.0","Accept":"application/json"})
        with urllib.request.urlopen(req,timeout=25) as res:
            raw=res.read(32*1024*1024+1)
            if len(raw)>32*1024*1024:raise ValueError("Blizzard response too large")
            d=json.loads(raw)
            stamp=res.headers.get("Last-Modified")
        if not stamp:raise ValueError("Blizzard response lacks verified snapshot timestamp")
        stamp=int(email.utils.parsedate_to_datetime(stamp).timestamp())
        if not isinstance(d.get("auctions"),list):raise ValueError("Blizzard auctions missing")
        if stamp>time.time()+600 or time.time()-stamp>7200:raise ValueError("Blizzard snapshot stale")
        return d["auctions"],stamp
    with concurrent.futures.ThreadPoolExecutor(max_workers=2) as ex:
        a,b=ex.submit(read,""),ex.submit(read,"/commodities")
        datasets=[a.result(),b.result()]
    lots={}; seen=set(); skipped=0
    for entries,stamp in datasets:
        for row in entries:
            try:
                item=row["item"]; id=int(item["id"]); qty=int(row["quantity"])
                if id not in ids or qty<=0:continue
                if item.get("bonus_lists") or item.get("modifiers"):skipped+=1;continue
                auction_id=row["id"]
                if auction_id in seen:continue
                p=float(row["unit_price"]) if row.get("unit_price") else float(row.get("buyout") or 0)/qty
                if not math.isfinite(p) or p<=0:continue
                seen.add(auction_id);lots.setdefault(id,[]).append((p,qty,stamp))
            except (KeyError,ValueError,TypeError,ZeroDivisionError):continue
    prices={}
    for id,items in lots.items():
        items.sort(key=lambda x:x[0]); qty=sum(x[1] for x in items); n=0; median=items[0][0]
        for p,q,_ in items:
            n+=q
            if n>=qty/2:median=p;break
        prices[id]={"price":items[0][0],"median":median,"qty":qty,"stamp":min(x[2] for x in items),"auctions":len(items)}
    return {"market":"forever.pvp.alliance.tw","source":"Blizzard Battle.net API · TW / house 110（PvP 聯盟推定）","attribution":"Data: Blizzard Battle.net API","stamp":min((x["stamp"] for x in prices.values()),default=0),"checked_at":int(time.time()),"prices":prices,"coverage":{"requested":len(ids),"quoted":len(prices),"variant_rows":skipped,"expired_rows":0,"matched_rows":len(seen)}}

LOCK=threading.Lock()
LAST_ATTEMPT=0
CACHED=None
LAST_ERROR=None
def get_quotes():
    global LAST_ATTEMPT,CACHED,LAST_ERROR
    with LOCK:
        now=time.time()
        if now-LAST_ATTEMPT>=300 or LAST_ATTEMPT==0:
            LAST_ATTEMPT=now
            try:
                ids=recipe_materials()
                if os.environ.get("BLIZZARD_CLIENT_ID") and os.environ.get("BLIZZARD_CLIENT_SECRET"):
                    CACHED=blizzard_quotes(ids)
                else:
                    req=urllib.request.Request(URL,headers={"User-Agent":"ForeverGoldLab/0.6.0","Accept":"text/csv,text/plain"})
                    with urllib.request.urlopen(req,timeout=18) as res:
                        raw=res.read(8*1024*1024+1)
                    if len(raw)>8*1024*1024:raise ValueError("CSV too large")
                    CACHED=parse_quotes(raw.decode("utf-8-sig"),ids,time.time())
                LAST_ERROR=None
                print("LIVE QUOTES",json.dumps(CACHED["coverage"]), "stamp",CACHED["stamp"],flush=True)
            except Exception as e:
                LAST_ERROR=type(e).__name__+": "+str(e)[:180]
                print("LIVE QUOTES FAILED",LAST_ERROR,flush=True)
        if CACHED is None:raise RuntimeError(LAST_ERROR or "no data")
        # Remove expired item quotes independently; never refresh upstream timestamps locally.
        fresh={k:v for k,v in CACHED["prices"].items() if time.time()-v["stamp"]<=7200}
        return {**CACHED,"prices":fresh,"stamp":min((v["stamp"] for v in fresh.values()),default=0),"warning":LAST_ERROR,"coverage":{**CACHED["coverage"],"quoted":len(fresh)}}
class Handler(SimpleHTTPRequestHandler):
    def __init__(self,*a,**kw):super().__init__(*a,directory=str(ROOT),**kw)
    def end_headers(self):
        if self.path.startswith("/api/"):
            origin=self.headers.get("Origin")
            if origin=="https://forever-gold-lab.onrender.com":
                self.send_header("Access-Control-Allow-Origin",origin)
                self.send_header("Vary","Origin")
            self.send_header("Cache-Control","no-store")
        super().end_headers()
    def respond(self,code,obj):
        data=json.dumps(obj,ensure_ascii=False,allow_nan=False).encode("utf-8")
        self.send_response(code);self.send_header("Content-Type","application/json; charset=utf-8")
        self.send_header("Content-Length",str(len(data)));self.end_headers();self.wfile.write(data)
    def do_GET(self):
        p=urlsplit(self.path).path
        if p=="/healthz":return self.respond(200,{"ok":True,"version":"0.6.1","blizzard_configured":bool(os.environ.get("BLIZZARD_CLIENT_ID") and os.environ.get("BLIZZARD_CLIENT_SECRET"))})
        if p=="/api/craft-quotes":
            try:return self.respond(200,get_quotes())
            except Exception as e:return self.respond(503,{"error":str(e)[:220],"source":ATTRIBUTION})
        if p.startswith("/api/"):return self.respond(404,{"error":"unknown route"})
        return super().do_GET()
    def list_directory(self,path):self.send_error(404);return None
def self_test():
    now=1760000000
    date=lambda t:datetime.datetime.fromtimestamp(t,datetime.timezone.utc).isoformat()
    data="item_id,variant_key,min_buyout,median,quantity,updated_at,sales_per_day\n"
    data+=f"16204,,2800,3000,500,{date(now-60)},35\n16203,,35000,36000,40,{date(now-7500)},5\n16204,11,1,2,100,{date(now-1)},2\n999,,1,2,100,{date(now-1)},2\n"
    p=parse_quotes(data,{16204,16203},now)
    assert set(p["prices"])=={16204} and p["prices"][16204]["price"]==2800
    assert p["coverage"]["expired_rows"]==1 and p["coverage"]["variant_rows"]==1
    print("Live quote parser self-test passed",flush=True)
if __name__=="__main__":
    if "--self-test" in sys.argv:self_test()
    else:ThreadingHTTPServer(("0.0.0.0",int(os.environ.get("PORT","10000"))),Handler).serve_forever()
