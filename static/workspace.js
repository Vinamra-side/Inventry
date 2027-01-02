(()=>{
 const main=document.getElementById('workspace')
 const loc=main.dataset.location
 function route(a) {
   if(!loc || !a || a.closest('.franchise-picker') || !a.getAttribute('href')?.startsWith('/?')) return
   const u=new URL(a.href)
   if(!u.searchParams.has('scope')&&!u.searchParams.has('location')){
      u.searchParams.set('location',loc)
      a.setAttribute('href',u.pathname+u.search+u.hash)
   }
 }
 main.querySelectorAll('a').forEach(route)
 document.addEventListener('click',e=>route(e.composedPath().find(n=>n instanceof HTMLAnchorElement)),true)
 for(const bar of main.querySelectorAll('[data-height]'))bar.style.height=bar.dataset.height+'%'
 for(const bar of document.querySelectorAll('.trend span'))for(const ev of ['pointerenter','focus','click'])bar.addEventListener(ev,()=>document.getElementById('readout').textContent=bar.getAttribute('aria-label'));
 // Keep each view on its own browser history entry without exposing filters
 // or a franchise ID in the address bar. Flask still authorizes every request.
 const saved = history.state?.saikoView
 if (performance.getEntriesByType('navigation')[0]?.type !== 'navigate' && !location.search && !location.hash && typeof saved === 'string' && saved.startsWith('/?')) {
   // Reload or history traversal without a cached document rendered the home page.
   location.replace(saved)
   return
 }
 const view = location.search
 function jumpToSection(hash) {
   if(!hash) return
   let id
   try { id=decodeURIComponent(hash.slice(1)) } catch { return }
   const el=document.getElementById(id)
   if(!el) return
   for(let node=el;node;node=node.parentElement){
     if(node.tagName==='DETAILS') node.open=true
   }
   el.focus({preventScroll:true})
   el.scrollIntoView({block:'start'})
 }
 function clean(hash) {
   history.replaceState({...history.state,saikoView:'/'+view+hash},'', '/')
   jumpToSection(hash)
 }
 if(view || location.hash) clean(location.hash)
 // Same-page controls such as Manage team should never append a fragment.
 document.addEventListener('click',event=>{
   if(event.defaultPrevented || event.button || event.metaKey || event.ctrlKey || event.shiftKey || event.altKey) return
   const link=event.target.closest('a[href^="#"]')
   if(!link || link.target || link.hasAttribute('download')) return
   event.preventDefault()
   clean(link.hash)
 })
 window.addEventListener('hashchange',()=>{if(location.hash) clean(location.hash)})
 const root=document.getElementById("analytics")
 if(root){
  const shadow=root.attachShadow({mode:'open'})
  shadow.innerHTML='<link rel="stylesheet" href="/static/chart.css?v=saiko27"><div id="saiko-dashboard-root" hidden></div><div id="dashboard-fallback"><slot></slot></div>'
  const mount=shadow.getElementById('saiko-dashboard-root')
  const fallback=shadow.getElementById('dashboard-fallback')
  const css=shadow.querySelector('link')
  const failure=root.querySelector('.chart-failed')
  const placeholder=root.querySelector('.saiko-skeleton')
  let styled=false
  const fail=()=>{
    mount.hidden=true
    fallback.hidden=false
    placeholder.hidden=true
    failure.hidden=false
  }
  failure.querySelector('button').onclick=()=>location.reload()
  const reveal=()=>{
    if (!mount.firstElementChild || !styled) return
    clearTimeout(timeout)
    mount.hidden=false
    fallback.hidden=true
  }
  const timeout=setTimeout(fail,15000)
  css.onload=()=>{styled=true;reveal()}
  css.onerror=fail
  if(css.sheet) styled=true
  new MutationObserver(()=>{
    if (!mount.firstElementChild && !mount.hidden) fail()
    else reveal()
  }).observe(mount,{childList:true})
  // React hides its fallback on mount. Keep the placeholder until its stylesheet is ready.
  new MutationObserver(()=>{
    if (fallback.hidden && mount.hidden) fallback.hidden=false
  }).observe(fallback,{attributes:true,attributeFilter:['hidden']})
  new MutationObserver(()=>{
   const sheet=shadow.querySelector('dialog')
   if(!sheet||sheet.querySelector('.jump-order'))return
   const id=sheet.querySelector('h2')?.textContent.split('#')[1]
   if(!id||!/^\d+$/.test(id))return
   const history=sheet.querySelector('.closed,.delivered,.cancelled')
   const link=document.createElement('a')
   link.href='/?tab=orders'+(history?'&view=history':'')+'#o'+id
   link.className='jump-order';link.textContent='Open order →'
   sheet.firstElementChild.append(link)
  }).observe(shadow,{childList:true,subtree:true})
  const script=document.createElement('script')
  script.onerror=fail
  script.src='/static/dashboard.js?v=saiko27'
  document.body.append(script)
 }
})();
