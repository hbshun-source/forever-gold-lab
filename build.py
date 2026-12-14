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
