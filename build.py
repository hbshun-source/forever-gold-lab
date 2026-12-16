import json, pathlib, shutil, struct, zlib, math
out=pathlib.Path("public")
out.mkdir(exist_ok=True)
shutil.copyfile("index.html",out/"index.html")
manifest={"id":"./","name":"永恆煉金所","short_name":"永恆煉金所","description":"魔獸世界永恆製造分解獲利分析","lang":"zh-Hant","start_url":"./","scope":"./","display":"standalone","background_color":"#141716","theme_color":"#141716","icons":[{"src":f"icon-{n}.png","sizes":f"{n}x{n}","type":"image/png","purpose":"any"} for n in (192,512)]}
(out/"manifest.webmanifest").write_text(json.dumps(manifest,ensure_ascii=False),encoding="utf-8")
sw="""const CACHE='fgl-shell-v03';
const ASSETS=['./index.html','./manifest.webmanifest','./icon-192.png','./icon-512.png'];
self.addEventListener('install',e=>e.waitUntil(caches.open(CACHE).then(c=>c.addAll(ASSETS)).then(()=>self.skipWaiting())));
self.addEventListener('activate',e=>e.waitUntil(caches.keys().then(keys=>Promise.all(keys.filter(k=>k.startsWith('fgl-shell-')&&k!==CACHE).map(k=>caches.delete(k)))).then(()=>self.clients.claim())));
self.addEventListener('fetch',e=>{const u=new URL(e.request.url);if(e.request.method!=='GET'||u.origin!==self.location.origin)return;if(e.request.mode==='navigate'){e.respondWith(fetch(e.request).catch(()=>caches.match('./index.html')));return;}if(ASSETS.some(a=>new URL(a,self.registration.scope).href===u.href)){e.respondWith(caches.match(e.request).then(r=>r||fetch(e.request)));}});
"""
(out/"sw.js").write_text(sw,encoding="utf-8")
lines=[(50,69,96,42),(96,42,142,69),(142,69,142,125),(142,125,96,152),(96,152,50,125),(50,125,50,69),(50,69,96,95),(96,95,142,69),(96,95,96,152)]
def distance(x,y,a,b,c,d):
    t=max(0,min(1,((x-a)*(c-a)+(y-b)*(d-b))/((c-a)**2+(d-b)**2)))
    return math.hypot(x-a-t*(c-a),y-b-t*(d-b))
def chunk(t,d):
    return struct.pack(">I",len(d))+t+d+struct.pack(">I",zlib.crc32(t+d)&0xffffffff)
for n in (192,512):
    raw=bytearray()
    for y in range(n):
        raw.append(0)
        for x in range(n):
            X,Y=(x+.5)*192/n,(y+.5)*192/n
            d=math.hypot(max(abs(X-96)-52,0),max(abs(Y-96)-52,0))
            c=1 if 26.5<=d<=28 else 0
            if math.hypot(X-96,Y-62)<=8.2:c=3
            elif any(distance(X,Y,*l)<=2 for l in lines):c=2
            raw.append(c)
    png=b"\x89PNG\r\n\x1a\n"+chunk(b"IHDR",struct.pack(">IIBBBBB",n,n,8,3,0,0,0))+chunk(b"PLTE",bytes([20,23,22,51,58,52,220,165,104,163,198,166]))+chunk(b"IDAT",zlib.compress(raw,9))+chunk(b"IEND",b"")
    (out/f"icon-{n}.png").write_bytes(png)
print("Static PWA ready:", ", ".join(p.name for p in out.iterdir()))

# Publish-time fallback: embed only normalized data used by this tool.
# Source failures never substitute demo data or prevent the site from building.
import urllib.request, urllib.error, concurrent.futures, time
U="https://umbralmarket.com/api/forever/v1"
P="https://api.ahledger.com/v1/pricetable/forever.pvp.alliance.tw"
def retrieve(url, as_json=True):
    req=urllib.request.Request(url,headers={"User-Agent":"ForeverGoldLab/0.5.0 (personal crafting analysis)","Accept":"application/json" if as_json else "text/plain"})
    with urllib.request.urlopen(req,timeout=18) as resp:
        data=resp.read(25*1024*1024+1)
        if len(data)>25*1024*1024: raise ValueError("response too large")
    return json.loads(data) if as_json else data.decode("utf-8-sig")
def market_snapshot():
    data=retrieve(P,False)
    lines=data.strip().splitlines()
    h=lines[0].split("|")
    if len(h)<4 or h[:2]!=["AHL1","forever/pvp/alliance/tw"]:raise ValueError("market header mismatch")
    print("FGL snapshot AHL rows",h[3],"received",len(lines)-1,flush=True)
    stamp=int(h[2]); prices={}
    for line in lines[1:]:
        a=line.split(":")
        if len(a)<3 or not a[0].isdigit():continue
        if not a[2].isdigit() or int(a[2])<=0:
            if a[1].isdigit() and int(a[1])>0:
                prices[a[0]]={"price":0,"median":int(a[1])}
            continue
        v={"price":int(a[2])}
        if a[1].isdigit():v["median"]=int(a[1])
        if len(a)>3 and a[3].isdigit():v["qty"]=int(a[3])
        prices[a[0]]=v
    if not prices:raise ValueError("台服聯盟尚無有效掃描，請匯入遊戲行情")
    return {"stamp":stamp,"prices":prices}
def catalog_snapshot():
    j=retrieve(U+"/recipes")
    if not isinstance(j.get("recipes"),list) or not j["recipes"]:raise ValueError("empty recipe catalog")
    return j
def meta_snapshot():
    meta={}
    for region in ("eu","us"):
        try:
            sets=retrieve(U+"/houses?region="+region)["sets"]
            valid=[s for s in sets if not s.get("empty") and s.get("set") in list("ABCDE")]
            valid.sort(key=lambda s:s.get("ruleset")!="pvp")
        except Exception as e:
            print("Metadata region unavailable",region,str(e))
            continue
        for house in valid[:2]:
            try:
                d=retrieve(U+"/items?region="+region+"&set="+house["set"]+"&faction=alliance")
                i={k:n for n,k in enumerate(d["fields"])}
                for row in d["rows"]:
                    try:
                        key=str(int(row[i["id"]]))
                        if key in meta: continue
                        q,cls,level=(int(row[i[k]]) for k in ("q","cls","ilvl"))
                        if cls in (2,4) and level<=0:continue
                        meta[key]=dict(name=row[i["name"]],q=q,cls=cls,sub=int(row[i["sub"]] or 0),level=level,source="Umbral 物品參考")
                    except (TypeError,ValueError,IndexError):continue
            except Exception as e:
                print("Metadata set unavailable",region,house["set"],str(e))
    if not meta:raise ValueError("empty item catalog")
    return meta
snap={"built":int(time.time()),"errors":{}}
with concurrent.futures.ThreadPoolExecutor(max_workers=3) as pool:
    jobs={k:pool.submit(fn) for k,fn in [("market",market_snapshot),("catalog",catalog_snapshot),("meta",meta_snapshot)]}
    for k,f in jobs.items():
        try:
            snap[k]=f.result()
            print("FGL snapshot",k,"OK",len(snap[k].get("prices",snap[k].get("recipes",snap[k]))),flush=True)
        except Exception as e:
            snap["errors"][k]=type(e).__name__+": "+str(e)[:200]
            print("FGL snapshot",k,"FAILED",snap["errors"][k],flush=True)
html=(out/"index.html").read_text(encoding="utf-8")
def patch(old,new):
    global html
    if old not in html:raise ValueError("missing HTML patch anchor: "+old[:80])
    html=html.replace(old,new,1)
patch("WEB EDITION / 0.4 · PWA","WEB EDITION / 0.5.0 · PWA")
patch('<script id="embeddedCatalog"', '<script id="buildSnapshot" type="application/json">'+json.dumps(snap,ensure_ascii=False,separators=(",",":")).replace("<","\\u003c")+'</script><script id="embeddedCatalog"')
patch('<p id="recStatus"', '<details><summary>外部資料連線診斷</summary><div id="dataDiag" class="notice" role="status"></div></details><p id="recStatus"')
patch("function save(){", """const buildSnapshot=JSON.parse($('buildSnapshot').textContent||'{}');
let diag={};function diagnostic(k,msg){diag[k]=msg;$('dataDiag').textContent=Object.entries(diag).map(([a,b])=>a+'：'+b).join(' ｜ ');}
function mergeBuildSnapshot(){let changed=false;for(let [k,v] of Object.entries(buildSnapshot.errors||{}))diagnostic('建置 '+k,v);if(S.demo)return false;
if(buildSnapshot.catalog){try{let c=parseCatalog(buildSnapshot.catalog);let before=Object.keys(S.recipes).length;for(let [id,r] of Object.entries(c.recipes))if(!S.recipes[id])S.recipes[id]=r;changed=changed||Object.keys(S.recipes).length!==before;diagnostic('建置配方',Object.keys(c.recipes).length+' 筆備援')}catch(e){diagnostic('建置配方',e.message)}}
function completeMeta(m){return m&&Number.isInteger(m.q)&&Number.isInteger(m.cls)&&(![2,4].includes(m.cls)||good(m.level))}
if(buildSnapshot.meta){let before=Object.keys(S.meta).length;for(let [id,m] of Object.entries(buildSnapshot.meta))if(!S.meta[id]||(!completeMeta(S.meta[id])&&completeMeta(m)))S.meta[id]=m;changed=changed||Object.keys(S.meta).length!==before;diagnostic('建置物品',Object.keys(buildSnapshot.meta).length+' 筆備援')}
let p=buildSnapshot.market;if(p){diagnostic('建置台服行情',new Date(p.stamp*1000).toLocaleString('zh-TW',{timeZone:'Asia/Taipei'}));if(p.stamp>S.stamp&&p.stamp<=Date.now()/1000+600){Object.assign(S,{prices:p.prices,stamp:p.stamp,source:'AHledger · 台灣 PvP 聯盟（建置快照）',demo:false});changed=true}}return changed;}
mergeBuildSnapshot();
function save(){""")
patch("async function get(url,asText=false){", "async function get(url,asText=false){")
patch("return asText?await r.text():await r.json()}finally{clearTimeout(timer)}}","let data=asText?await r.text():await r.json();diagnostic(new URL(url).pathname,'HTTP '+r.status+' · 已取得回應');return data}catch(e){diagnostic(new URL(url).pathname,e.name==='AbortError'?'連線逾時':e.message+'（可能為網路或 CORS）');throw e}finally{clearTimeout(timer)}}")
patch("let issues=[];try{rec.textContent=", "let issues=[];try{if(S.demo)S=blank();mergeBuildSnapshot();rec.textContent=")
patch("if(!priceOK)issues.push($('status').textContent);","if(!priceOK){issues.push($('status').textContent);mergeBuildSnapshot();}")
patch("if(!catalogOK)issues.push($('status').textContent);","if(!catalogOK){issues.push($('status').textContent);mergeBuildSnapshot();}")
patch("程式已啟動。可先點擊「試用示範資料」，或更新台服行情及全專業配方目錄。","程式已啟動。已嘗試載入建置備援資料；按「一鍵找出最賺裝備」更新。若失敗請展開外部資料連線診斷。")
(out/"index.html").write_text(html,encoding="utf-8")
swpath=out/"sw.js"
swpath.write_text(swpath.read_text().replace("fgl-shell-v03","fgl-shell-v050"),encoding="utf-8")


# Discover the actual public handbook archive; do not execute any addon Lua.
import io, zipfile, re
df={"version":"2.2.63","status":"unavailable","files":[]}
try:
    urls=["https://mediafilez.forgecdn.net/files/10302/582/DungeonsForever2.2.63.zip","https://edge.forgecdn.net/files/10302/582/DungeonsForever2.2.63.zip"]
    errors=[]
    archive=None
    for url in urls:
        try:
            req=urllib.request.Request(url,headers={"User-Agent":"ForeverGoldLab/0.5.1","Accept":"application/zip"})
            with urllib.request.urlopen(req,timeout=25) as resp: raw=resp.read(32*1024*1024+1)
            if len(raw)>32*1024*1024:raise ValueError("archive too large")
            archive=zipfile.ZipFile(io.BytesIO(raw))
            df["url"]=url
            break
        except Exception as e:errors.append(type(e).__name__+": "+str(e)[:150])
    if archive is None:raise ValueError(" | ".join(errors))
    candidates=[i for i in archive.infolist() if i.filename.lower().endswith(".lua") and not i.is_dir() and re.search(r"prof|recipe|vendor|merchant|itemdata|shop|database",i.filename,re.I) and i.file_size<=20*1024*1024]
    candidates.sort(key=lambda i:(not bool(re.search(r"recipe|vendor|merchant|shop|data",i.filename,re.I)),i.filename))
    df["files"]=[{"name":i.filename,"bytes":i.file_size} for i in candidates]
    df["status"]="archive-read"
    print("DF archive candidate files",json.dumps(df["files"],ensure_ascii=False)[:10000],flush=True)
    for i in candidates[:24]:
        raw=archive.read(i)
        t=raw.decode("utf-8-sig",errors="replace")
        # Show field names and first record shape for schema review, not whole third-party files.
        fields={k:len(re.findall(r"\b"+k+r"\s*=",t)) for k in ("itemID","itemId","spellID","spellId","recipeID","product","reagents","materials","vendor","vendors","buyPrice","sellPrice","price","quantity","count","stock","quality","itemLevel")}
        fields={k:v for k,v in fields.items() if v}
        pos=re.search(r"\b(?:reagents|materials|buyPrice|vendorPrice|itemID|itemId)\s*=",t)
        sample=t[max(0,pos.start()-90):pos.start()+230] if pos else t[:240]
        print("DF schema",i.filename,json.dumps(fields),json.dumps(sample,ensure_ascii=False),flush=True)
    archive.close()
except Exception as e:
    df["error"]=type(e).__name__+": "+str(e)[:400]
    print("DF archive unavailable",df["error"],flush=True)
(out/"handbook-status.json").write_text(json.dumps(df,ensure_ascii=False),encoding="utf-8")
