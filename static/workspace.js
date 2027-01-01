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
 function jumpToSection(){
   const el=document.getElementById(location.hash.slice(1))
   if(el?.tagName==='DETAILS')el.open=true
   if(el)el.closest('details')?.setAttribute('open','')
 }
 window.addEventListener('hashchange',jumpToSection)
 jumpToSection()
 const root=document.getElementById("analytics")
 if(root){
  const shadow=root.attachShadow({mode:'open'})
  shadow.innerHTML='<link rel="stylesheet" href="/static/chart.css?v=saiko27"><div id="saiko-dashboard-root"></div><div id="dashboard-fallback"></div>'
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
  script.src='/static/dashboard.js?v=saiko27'
  document.body.append(script)
 }
})();
