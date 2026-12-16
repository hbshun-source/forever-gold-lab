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
# Public CSV fallback, documented at https://azerothauctions.com/developers/csv
import csv, datetime
AZ="https://data.azerothauctions.com/forever/tw/pvp-alliance.csv"
def az_snapshot():
    rows=csv.DictReader(io.StringIO(retrieve(AZ,False)))
    prices={}; stamps={}
    required={"item_id","variant_key","min_buyout","median","quantity","updated_at"}
    if not required.issubset(rows.fieldnames or []):raise ValueError("CSV fields missing")
    for r in rows:
        try:
            if r["variant_key"].strip():continue
            id=int(r["item_id"]); price=int(r["min_buyout"]); stamp=int(datetime.datetime.fromisoformat(r["updated_at"].replace("Z","+00:00")).timestamp())
            if id<=0 or price<=0 or stamp<=0 or stamp>time.time()+600:continue
            if str(id) in prices and stamps[str(id)]>=stamp:continue
            v={"price":price}
            if r["median"]:v["median"]=int(r["median"])
            if r["quantity"]:v["qty"]=int(r["quantity"])
            if r.get("sales_per_day"):v["sales"]=float(r["sales_per_day"])
            prices[str(id)]=v;stamps[str(id)]=stamp
        except (TypeError,ValueError,KeyError,OverflowError):continue
    if not prices:raise ValueError("no valid unambiguous TW PvP Alliance CSV prices")
    newest=max(stamps.values())
    prices={k:v for k,v in prices.items() if stamps[k]>=newest-3600}
    return {"stamp":min(stamps[k] for k in prices),"prices":prices,"source":"AzerothAuctions · 台灣 PvP 聯盟"}
import io
ahl_snapshot=market_snapshot
def market_snapshot():
    try:return az_snapshot()
    except Exception as e:
        print("AzerothAuctions CSV FAILED",str(e)[:200],flush=True)
        return ahl_snapshot()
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
# Permanent six-profession handbook catalog, no external request required.
handbook=json.loads(pathlib.Path("handbook_catalog.json").read_text(encoding="utf-8"))
allowed={"alchemy","blacksmithing","enchanting","engineering","leatherworking","tailoring"}
merged={}
for r in snap.get("catalog",{}).get("recipes",[]):
    if r.get("profession") in allowed:
        key=r.get("recipe",r.get("spell"))
        if key is not None:merged[str(key)]=r
for r in handbook["recipes"]:
    merged[str(r["recipe"])]=r
snap["catalog"]={"recipes":list(merged.values())}
snap["handbook"]={k:handbook[k] for k in ("source","license","sourceFiles","counts","vendors","names","quality","limitedOffersExcluded")}
print("HANDBOOK",len(handbook["recipes"]),"merged unique spells",len(merged),"verified unlimited vendor items",len(handbook["vendors"]),flush=True)
# Retain only prices required by crafting/disenchant calculations, not a public CSV mirror.
if "market" in snap:
    ids={str(i) for i in (10940,10938,10939,10998,10978,11083,11082,11084,11134,11138,11137,11135,11139,11174,11177,11176,11175,11178,16202,16204,16203,14343,14344)}
    for r in snap.get("catalog",{}).get("recipes",[]):
        for a in r.get("reagents",[]) or []:
            if isinstance(a,list) and len(a)>=2:ids.add(str(a[0]))
    snap["market"]["prices"]={k:v for k,v in snap["market"]["prices"].items() if k in ids}
    print("FGL relevant market prices",len(snap["market"]["prices"]),flush=True)
html=(out/"index.html").read_text(encoding="utf-8")
def patch(old,new):
    global html
    if old not in html:raise ValueError("missing HTML patch anchor: "+old[:80])
    html=html.replace(old,new,1)
patch("WEB EDITION / 0.4 · PWA","WEB EDITION / 0.7.0 · CATALOG")
patch('<script id="embeddedCatalog"', '<script id="buildSnapshot" type="application/json">'+json.dumps(snap,ensure_ascii=False,separators=(",",":")).replace("<","\\u003c")+'</script><script id="embeddedCatalog"')
patch('<p id="recStatus"', '<details><summary>外部資料連線診斷</summary><div id="dataDiag" class="notice" role="status"></div></details><p id="recStatus"')
patch("function save(){", """const buildSnapshot=JSON.parse($('buildSnapshot').textContent||'{}');
let diag={};function diagnostic(k,msg){diag[k]=msg;$('dataDiag').textContent=Object.entries(diag).map(([a,b])=>a+'：'+b).join(' ｜ ');}
function mergeBuildSnapshot(){let changed=false;for(let [k,v] of Object.entries(buildSnapshot.errors||{}))diagnostic('建置 '+k,v);if(S.demo)return false;
if(buildSnapshot.catalog){try{let c=parseCatalog(buildSnapshot.catalog);let before=Object.keys(S.recipes).length;for(let [id,r] of Object.entries(c.recipes))if(!S.recipes[id]||r.source==='DungeonsForever')S.recipes[id]=r;changed=changed||Object.keys(S.recipes).length!==before;diagnostic('建置配方',Object.keys(c.recipes).length+' 筆備援')}catch(e){diagnostic('建置配方',e.message)}}
function completeMeta(m){return m&&Number.isInteger(m.q)&&Number.isInteger(m.cls)&&(![2,4].includes(m.cls)||good(m.level))}
if(buildSnapshot.meta){let before=Object.keys(S.meta).length;for(let [id,m] of Object.entries(buildSnapshot.meta))if(!S.meta[id]||(!completeMeta(S.meta[id])&&completeMeta(m)))S.meta[id]=m;changed=changed||Object.keys(S.meta).length!==before;diagnostic('建置物品',Object.keys(buildSnapshot.meta).length+' 筆備援')}
let hb=buildSnapshot.handbook||{};for(let [id,name] of Object.entries(hb.names||{})){S.meta[id]={...(S.meta[id]||{}),name};if(!Number.isInteger(S.meta[id].q)&&Number.isInteger(hb.quality?.[id]))S.meta[id].q=hb.quality[id];}
for(let [id,v] of Object.entries(hb.vendors||{}))if(good(v.unit))S.vendors[id]=v.unit;
let p=buildSnapshot.market;if(p){diagnostic('建置台服行情',new Date(p.stamp*1000).toLocaleString('zh-TW',{timeZone:'Asia/Taipei'}));if(p.stamp>S.stamp&&p.stamp<=Date.now()/1000+600){Object.assign(S,{prices:p.prices,stamp:p.stamp,source:(p.source||'AHledger · 台灣 PvP 聯盟')+'（建置快照）',demo:false});changed=true}}return changed;}
mergeBuildSnapshot();
function save(){""")
patch("async function get(url,asText=false){", "async function get(url,asText=false){")
patch("return asText?await r.text():await r.json()}finally{clearTimeout(timer)}}","let data=asText?await r.text():await r.json();diagnostic(new URL(url).pathname,'HTTP '+r.status+' · 已取得回應');return data}catch(e){diagnostic(new URL(url).pathname,e.name==='AbortError'?'連線逾時':e.message+'（可能為網路或 CORS）');throw e}finally{clearTimeout(timer)}}")
patch("let issues=[];try{rec.textContent=", "let issues=[];try{if(S.demo)S=blank();mergeBuildSnapshot();rec.textContent=")
patch("if(!priceOK)issues.push($('status').textContent);","if(!priceOK){issues.push($('status').textContent);mergeBuildSnapshot();}")
patch("if(!catalogOK)issues.push($('status').textContent);","if(!catalogOK){issues.push($('status').textContent);mergeBuildSnapshot();}")
patch("程式已啟動。可先點擊「試用示範資料」，或更新台服行情及全專業配方目錄。","程式已啟動。已嘗試載入建置備援資料；按「一鍵找出最賺裝備」更新。若失敗請展開外部資料連線診斷。")
# Browser refresh: direct official CSV export, no credentials, no proxy.
patch('<p id="recStatus"', '<p class="notice" id="liveHealth" role="status">程式正在啟動；若此訊息沒有改變，請用 Safari 重新載入。</p><p id="recStatus"')
patch('<small>行情：', '<small>行情：<a href="https://azerothauctions.com" target="_blank" rel="noopener">Data: AzerothAuctions</a>（主機更新 / 台服 CSV） · ')
patch("function price(id){","function price(id){")
patch("$('syncPrices').onclick=async()=>{", """async function liveQuotes(){
 const url=location.hostname==='forever-gold-lab-live.onrender.com'?'/api/craft-quotes':'https://forever-gold-lab-live.onrender.com/api/craft-quotes';
 const ctl=new AbortController(),timer=setTimeout(()=>ctl.abort(),75000);
 $('liveHealth').textContent='正在向免費行情主機讀取最新價格（主機休眠時需喚醒）';
 try{const r=await fetch(url,{signal:ctl.signal,cache:'no-store'});const p=await r.json();if(!r.ok)throw Error(p.error||'HTTP '+r.status);if(p.market!=='forever.pvp.alliance.tw'||!p.prices||!Number.isFinite(p.stamp))throw Error('主機資料格式或市場不符');
 const n=Object.keys(p.prices).length;diagnostic('主機行情',n+' 種／'+p.coverage.requested+' 種相關物品；排除過期 '+p.coverage.expired_rows+' 筆'+(p.warning?'；來源警告 '+p.warning:''));
 if(!n||p.stamp<=0||Date.now()/1000-p.stamp>7200)throw Error('主機已連線，但來源沒有兩小時內有效價格');
 return {prices:p.prices,stamp:p.stamp,source:p.source,demo:false};
 }catch(e){throw Error(e.name==='AbortError'?'行情主機連線逾時':e.message)}finally{clearTimeout(timer)}
}
$('syncPrices').onclick=async()=>{""")
patch("$('syncPrices').onclick=async()=>{", """function parseAZCSV(t){
 let rows=[],row=[],field='',quoted=false;
 for(let i=0;i<t.length;i++){let c=t[i];if(quoted){if(c==='"'&&t[i+1]==='"'){field+='"';i++}else if(c==='"')quoted=false;else field+=c}else if(c==='"'){quoted=true}else if(c===','){row.push(field);field=''}else if(c==='\\n'){row.push(field.replace(/\\r$/,''));rows.push(row);row=[];field=''}else field+=c}
 if(field||row.length){row.push(field.replace(/\\r$/,''));rows.push(row)}if(quoted)throw Error('CSV 引號不完整');
 let head=rows.shift()||[];head[0]=(head[0]||'').replace(/^\\uFEFF/,'');let ix=Object.fromEntries(head.map((s,i)=>[s,i]));for(let k of ['item_id','variant_key','min_buyout','median','quantity','updated_at'])if(!(k in ix))throw Error('CSV 缺少 '+k);
 let quotes={},ts={},now=Date.now()/1000;
 for(let r of rows){if(r[ix.variant_key]!==''||r.length!==head.length)continue;let id=num(r[ix.item_id]),p=num(r[ix.min_buyout]),stamp=Date.parse(r[ix.updated_at])/1000;if(!Number.isSafeInteger(id)||!good(id)||!good(p)||!good(stamp)||stamp>now+600||(ts[id]||0)>=stamp)continue;let qty=r[ix.quantity]===''?undefined:num(r[ix.quantity]),med=num(r[ix.median]),sales=ix.sales_per_day===undefined||r[ix.sales_per_day]===''?undefined:num(r[ix.sales_per_day]);quotes[id]={price:p,median:good(med)?med:undefined,qty:Number.isFinite(qty)?qty:undefined,sales:Number.isFinite(sales)&&sales>=0?sales:undefined};ts[id]=stamp}
 let times=Object.values(ts);if(!times.length)throw Error('台服 CSV 無有效價格');let newest=Math.max(...times);for(let id in quotes)if(ts[id]<newest-3600)delete quotes[id];let stamp=Math.min(...Object.keys(quotes).map(id=>ts[id]));return {prices:quotes,stamp,source:'AzerothAuctions · 台灣 PvP 聯盟',demo:false}
}
$('syncPrices').onclick=async()=>{""")
patch("let p=parseAHL(await get('https://api.ahledger.com/v1/pricetable/forever.pvp.alliance.tw',true));","let p;try{p=await liveQuotes();}catch(e){diagnostic('主機行情',e.message);status('主機行情暫未取得，嘗試公開 CSV 備援…');try{p=parseAZCSV(await get('https://data.azerothauctions.com/forever/tw/pvp-alliance.csv',true));if(Date.now()/1000-p.stamp>7200)throw Error('CSV 行情過期');}catch(e2){diagnostic('AzerothAuctions CSV',e2.message);throw Error('主機：'+e.message+'；CSV：'+e2.message);}}")
# The one-click path uses the already embedded recipe catalog immediately; manual refresh remains available.
patch("let catalogOK=await $('syncRecipes').onclick();","let catalogOK=(!S.demo&&Object.keys(S.recipes).length>0&&Object.values(S.meta).some(complete))?true:await $('syncRecipes').onclick();")
patch("if($('syncPrices').disabled||$('syncRecipes').disabled)return;","if($('syncPrices').disabled||$('syncRecipes').disabled){$('recStatus').textContent='已有資料更新正在進行，請查看下方狀態。';return;}")
patch("b.textContent='正在整理…';","b.textContent='正在整理…';$('liveHealth').textContent='已收到點擊，開始整理資料。';")
patch("b.textContent='一鍵找出最賺裝備'}","b.textContent='一鍵找出最賺裝備';$('liveHealth').textContent='整理結束 · '+$('health').textContent}")
patch("S=j}}catch(e){}", "S={...blank(),...j};for(let k of ['prices','manual','vendors','recipes','meta'])if(!S[k]||typeof S[k]!=='object'||Array.isArray(S[k]))S[k]={}}}catch(e){}")
patch("render();$('bootNotice').hidden=true;","try{render();$('bootNotice').hidden=true;$('liveHealth').textContent='已啟動 · '+$('health').textContent}catch(e){$('liveHealth').textContent='計算錯誤：'+e.message;$('bootNotice').hidden=false;$('bootNotice').textContent='資料計算失敗：'+e.message;}")
patch("const profs={164:'鍛造',165:'製皮',171:'鍊金術',185:'烹飪',186:'採礦',197:'裁縫',202:'工程學',333:'附魔',129:'急救',182:'草藥學',356:'釣魚',393:'剝皮',755:'珠寶設計',773:'銘文學'}", "const profs={164:'鍛造',165:'製皮',171:'煉金術',197:'裁縫',202:'工程學',333:'附魔'}")
patch("!slug[r.profession]||","!profs[slug[r.profession]]||")
patch("name:r.name,source:'Umbral Market'","name:r.name,source:r.source==='DungeonsForever'?'DungeonsForever':'Umbral Market',skill:r.skill,cooldown:r.cooldown")
patch("Object.assign(S.recipes,c.recipes);return c;","for(let [id,r] of Object.entries(c.recipes))if(S.recipes[id]?.source!=='DungeonsForever')S.recipes[id]=r;return c;")
patch("for(const r of Object.values(S.recipes)){","for(const r of Object.values(S.recipes)){if(!profs[r.prof])continue;")
patch("let p=price(id),vendor=S.vendors[id];if(good(vendor)&&(!p||vendor<=p.price))p={price:vendor,src:'NPC'};","let p=price(id),offer=buildSnapshot.handbook?.vendors?.[id],vendor=S.vendors[id];if(offer&&good(offer.price)&&good(offer.bundle)){let total=n*batch();vendor=Math.ceil(total/offer.bundle)*offer.price/total;}if(good(vendor)&&(!p||vendor<=p.price))p={price:vendor,src:'NPC'};")
patch("if(!complete(m))return {reason:'meta'};let y=yields","if(!complete(m))return {reason:'meta'};if(r.cooldown>0)return {reason:'not'};let y=yields")
patch('<section class="section panel"><p id="bootNotice"', '''<section class="section panel" id="libraryPanel"><div class="eyebrow">PERMANENT CATALOG / 永久配方庫</div><h2>六大專業完整配方瀏覽</h2><p id="libCount" class="notice">載入內建配方中…</p><div class="flex controls"><input type="search" id="libQuery" placeholder="搜尋名稱、材料或物品 ID"><select id="libProf"><option value="0">六大專業</option><option value="164">鍛造</option><option value="165">製皮</option><option value="171">煉金術</option><option value="197">裁縫</option><option value="202">工程學</option><option value="333">附魔</option></select><select id="libQuality"><option value="0">全部品質／物品</option><option value="2">綠色</option><option value="3">藍色</option></select></div><p class="muted">配方庫不受行情或分解資格限制。缺價、未知分類、冷卻限制或非裝備都會保留；獲利排行只列可估算的裝備。</p><div id="libRows"></div><div class="flex between"><button id="libPrev">上一頁</button><small id="libPage"></small><button id="libNext">下一頁</button></div><small>配方及商人參考：<a href="https://github.com/ayuanbro/DungeonsForever" target="_blank" rel="noopener">DungeonsForever 無限副本手冊</a>，GPL-3.0。NPC 僅採納已驗證的聯盟／中立無限販售、純金幣且無附加條件的報價；限量商品不當作無限供應。</small></section><section class="section panel"><p id="bootNotice"''')
patch("function render(){catalogInfo();","function render(){catalogInfo();drawLibrary();")
patch("function render(){catalogInfo();drawLibrary();", """let libPage=0;
function drawLibrary(){
 let hb=buildSnapshot.handbook||{},names=hb.names||{},q=$('libQuery').value.trim().toLowerCase(),p=num($('libProf').value),qual=num($('libQuality').value);
 let seen=new Set(),all=Object.values(S.recipes).filter(r=>profs[r.prof]&&!S.demo).sort((a,b)=>(b.source==='DungeonsForever')-(a.source==='DungeonsForever'));
 all=all.filter(r=>{let key=r.prof+':'+r.output+':'+JSON.stringify(r.reagents);if(seen.has(key))return false;seen.add(key);return true});
 let filtered=all.filter(r=>{let m=S.meta[r.output]||{};return (!p||r.prof===p)&&(!qual||m.q===qual)&&(!q||[m.name,r.name,r.output,r.id,...r.reagents.flatMap(a=>[a[0],label(a[0])])].some(v=>String(v??'').toLowerCase().includes(q)))});
 let pages=Math.max(1,Math.ceil(filtered.length/20));libPage=Math.max(0,Math.min(libPage,pages-1));
 $('libCount').textContent='六大專業 '+all.length+' 筆去重配方｜手冊來源 '+all.filter(r=>r.source==='DungeonsForever').length+' 筆｜NPC 無限販售 '+Object.keys(hb.vendors||{}).length+' 種；排除限量報價 '+(hb.limitedOffersExcluded||0)+' 筆';
 $('libPage').textContent=filtered.length+' 筆 · '+(libPage+1)+' / '+pages;$('libPrev').disabled=libPage===0;$('libNext').disabled=libPage>=pages-1;
 $('libRows').innerHTML=filtered.slice(libPage*20,libPage*20+20).map(r=>{
 let m=S.meta[r.output]||{},v=evaluate(r),nm=m.name||r.name||label(r.output),state=r.cooldown>0?'有冷卻限制':!complete(m)?'待物品分類／等級':v.reason==='not'?'非可分解裝備':v.reason?'待行情':fmt(v.profit)+' 預期淨利';
 return \`<details class="listrow" style="display:block;padding:9px 0"><summary>\${esc(nm)} · #\${r.output} · \${esc(profs[r.prof])} · \${m.q===2?'綠色':m.q===3?'藍色':'其他／未知'} <small>\${esc(state)}</small></summary><div class="muted">技能 \${r.skill??'未知'} · 產量 \${r.count} · 來源 \${esc(r.source)}<br>\${r.reagents.map(([id,n])=>esc(label(id))+' × '+n+(hb.vendors?.[id]?'（NPC '+fmt(hb.vendors[id].price)+'／'+hb.vendors[id].bundle+' 件）':'')).join('<br>')}</div></details>\`
 }).join('')||'<p class="empty">沒有符合篩選的配方。</p>';
}
$('libQuery').oninput=()=>{libPage=0;drawLibrary()};for(let id of ['libProf','libQuality'])$(id).onchange=()=>{libPage=0;drawLibrary()};$('libPrev').onclick=()=>{libPage--;drawLibrary()};$('libNext').onclick=()=>{libPage++;drawLibrary()};
function render(){catalogInfo();drawLibrary();""")
(out/"index.html").write_text(html,encoding="utf-8")
swpath=out/"sw.js"
swpath.write_text(swpath.read_text().replace("fgl-shell-v03","fgl-shell-v070"),encoding="utf-8")


(out/"handbook-status.json").write_text(json.dumps({"status":"embedded","recipes":len(handbook["recipes"]),"vendors":len(handbook["vendors"]),"source":handbook["source"]},ensure_ascii=False),encoding="utf-8")
