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
                req=urllib.request.Request(URL,headers={"User-Agent":"ForeverGoldLab/0.6.0","Accept":"text/csv,text/plain"})
                with urllib.request.urlopen(req,timeout=18) as res:
                    raw=res.read(8*1024*1024+1)
                if len(raw)>8*1024*1024:raise ValueError("CSV too large")
                CACHED=parse_quotes(raw.decode("utf-8-sig"),recipe_materials(),time.time())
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
        if p=="/healthz":return self.respond(200,{"ok":True,"version":"0.6.0"})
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
