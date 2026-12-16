const CACHE='strada-v-aad347c1aa'
const IMMUTABLE_RE=/\/(assets|models|surface|plates)\//

self.addEventListener('install',e=>{
  e.waitUntil(self.skipWaiting())
})

self.addEventListener('activate',e=>{
  e.waitUntil(
    caches.keys().then(keys=>Promise.all(
      keys.filter(k=>k.startsWith('strada-v-')&&k!==CACHE).map(k=>caches.delete(k))
    )).then(()=>self.clients.claim())
  )
})

self.addEventListener('fetch',e=>{
  const req=e.request
  if(req.method!=='GET')return
  if(req.headers.has('range'))return
  const url=new URL(req.url)
  if(url.origin!==self.location.origin)return
  if(url.pathname.endsWith('/ws')||url.pathname.endsWith('/health')||url.pathname.endsWith('.mp3')||url.pathname.endsWith('/sw.js'))return

  if(req.mode==='navigate'||url.pathname.endsWith('.html')||url.pathname.endsWith('.webmanifest')){
    e.respondWith(
      fetch(req).then(res=>{
        if(res.ok&&res.type==='basic'){
          const copy=res.clone()
          caches.open(CACHE).then(c=>c.put(req,copy)).catch(()=>{})
        }
        return res
      }).catch(()=>caches.match(req))
    )
    return
  }

  if(IMMUTABLE_RE.test(url.pathname)){
    e.respondWith(
      caches.match(req).then(hit=>hit||fetch(req).then(res=>{
        if(res.ok&&res.type==='basic'){
          const copy=res.clone()
          caches.open(CACHE).then(c=>c.put(req,copy)).catch(()=>{})
        }
        return res
      }))
    )
  }
})
