const all = s => document.querySelectorAll(s);
function tick(){
 for(const el of all('[data-start]')){
  const t=Math.max(0,Math.floor((Number(el.dataset.end)||Date.now()/1000)-Number(el.dataset.start)));
  el.textContent=[Math.floor(t/3600),Math.floor(t/60)%60,t%60].map(v=>String(v).padStart(2,'0')).join(':');
 }
}
tick();if(document.querySelector('[data-start]'))setInterval(tick,1000);
document.querySelector('#search')?.addEventListener('input',e=>{
 for(const el of all('[data-search]'))el.hidden=!el.textContent.toLowerCase().includes(e.target.value.trim().toLowerCase());
});
const lines=document.querySelector('#lines');
if(lines){
 for(const btn of all('[data-product]'))btn.parentNode.querySelector('select').value=btn.dataset.product;
 document.querySelector('#add').onclick=()=>{
  const line=lines.firstElementChild.cloneNode(true);
  for(const el of line.querySelectorAll('select,input'))el.value='';
  lines.append(line);
 };
 lines.onclick=e=>{if(e.target.hasAttribute('data-remove')&&lines.children.length>1)e.target.parentNode.remove()};
 lines.onchange=e=>{if(e.target.name==='product')e.target.parentNode.parentNode.querySelector('[name=price]').value=e.target.selectedOptions[0].dataset.price||''};
}
for(const btn of all('[data-share]'))btn.onclick=async()=>{
 const url='/pdf/'+btn.dataset.share;
 try{
  const response=await fetch(url);
  if(!response.ok||!response.headers.get('content-type').includes('pdf'))throw Error();
  const files=[new File([await response.blob()],'Invoice-'+btn.dataset.share+'.pdf',{type:'application/pdf'})];
  if(navigator.canShare?.({files})){await navigator.share({files});return}
 }catch(e){if(e.name==='AbortError')return}
 location.href=url;
};
for(const out of all('[data-net]')){
 const form=out.form;
 const update=()=>{const base=Number(out.dataset.net)-Math.round(form.discount.value*100);out.value='Total INR '+((base+Math.round(base*Math.round(form.rate.value*100)/10000))/100).toFixed(2)};
 form.addEventListener('input',update);update();
}

const drawer = document.getElementById('sidebar');
const menu = document.getElementById('menu');
const scrim = document.getElementById('scrim');
const mode = document.getElementById('mode');
const small = matchMedia('(max-width:960px)');
function setDrawer(open) {
 drawer.classList.toggle('open',open);
 menu.setAttribute('aria-expanded', String(open));
 scrim.hidden=!open;
 for(const part of all('header,main'))part.inert=open;
 if(open) document.getElementById('dismiss').focus();
 else if(small.matches)menu.focus();
}
menu.onclick=()=>setDrawer(true);
scrim.onclick=document.getElementById('dismiss').onclick=()=>setDrawer(false);
small.addEventListener('change',()=>setDrawer(false));
const root=document.documentElement;
mode.setAttribute('aria-pressed',String(root.dataset.theme==='dark'));
mode.onclick=()=>{
 root.dataset.theme=root.dataset.theme==='dark'?'light':'dark';
 mode.setAttribute('aria-pressed',String(root.dataset.theme==='dark'));
 try{localStorage.setItem('saiko-theme',root.dataset.theme)}catch{}
};
document.addEventListener('click',e=>{
 for(const panel of all('.popover[open]'))if(!panel.contains(e.target))panel.open=false;
});
document.addEventListener('keydown',e=>{
 if(e.key==='Escape'){
  if(!scrim.hidden)setDrawer(false);
  for(const panel of all('.popover[open]')){panel.open=false;panel.querySelector('summary').focus()}
 }
});
for(const t of all('table')){
 const heads=Array.from(t.querySelectorAll('th'),el=>el.textContent);
 for(const row of t.rows)for(const cell of row.cells)cell.dataset.label=heads[cell.cellIndex];
 t.classList.add('cards');
}
document.querySelector('a[href="#catalogue"]')?.addEventListener('click',()=>{
 document.getElementById('catalogue').open=true;
});

// Acknowledge navigation without caching private pages or intercepting links.
document.querySelector('nav').addEventListener('click', event => {
 const link = event.target.closest('a');
 if (!link || event.defaultPrevented || event.button || event.metaKey ||
     event.ctrlKey || event.shiftKey || event.altKey) return;
 document.querySelector('nav .pending')?.classList.remove('pending');
 link.classList.add('pending');
});
window.addEventListener('pageshow', () => {
 document.querySelector('nav .pending')?.classList.remove('pending');
});
