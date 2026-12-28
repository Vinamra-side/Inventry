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
