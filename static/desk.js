const all = s => document.querySelectorAll(s);
(() => {
const clocks = [...all('[data-start]')];
const live = clocks.filter(el => !el.dataset.end);
const serverNow = Number(document.querySelector('[data-server-now]')?.dataset.serverNow);
const clockOffset = serverNow ? serverNow - Date.now()/1000 : 0;
function tick(timers) {
 for (const el of timers) {
  const elapsed = Math.max(0, Math.floor((Number(el.dataset.end) || Date.now()/1000 + clockOffset) - Number(el.dataset.start)));
  el.textContent = [Math.floor(elapsed/3600),Math.floor(elapsed/60)%60,elapsed%60].map(v=>String(v).padStart(2,'0')).join(':');
 }
}
tick(clocks);
if (live.length) {
 setInterval(() => { if (!document.hidden) tick(live); },1000);
 document.addEventListener('visibilitychange', () => tick(live));
 window.addEventListener('pageshow', () => tick(live));
}
})();
const search = document.querySelector('#search');
if (search) {
 const records = [...all('[data-search]')];
 const feedback = document.createElement('div');
 feedback.className = 'search-status';
 feedback.setAttribute('role','status');
 feedback.textContent = '';
 (search.closest('.ledger-heading') || search).after(feedback);
 const stage = document.getElementById('stage-filter');
 function filterRows() {
   const query = search.value.trim().toLowerCase();
   let count = 0;
   for(const el of records) {
     el.hidden = (stage?.value && stage.value !== el.dataset.stage) || !el.textContent.toLowerCase().includes(query);
     if(!el.hidden) count++;
   }
   if (!query && !stage?.value) { feedback.textContent=''; return; }
   feedback.textContent = count ? count + (count===1?' match':' matches') :
     'No matches. ';
   if (!count) {
     const reset = document.createElement('button');
     reset.type = 'button';
     reset.textContent = 'Clear filters';
     reset.onclick = () => {
       search.value = '';
       if (stage) stage.value = '';
       filterRows();
       search.focus();
     };
     feedback.append(reset);
   }
 }
 search.addEventListener('input',filterRows);
 stage?.addEventListener('change',filterRows);
}
const lines=document.querySelector('#lines');
if(lines){
 for(const btn of all('[data-product]'))btn.parentNode.querySelector('select').value=btn.dataset.product;
 document.querySelector('#add').onclick=()=>{
  const line=lines.firstElementChild.cloneNode(true);
  for(const el of line.querySelectorAll('select,input'))el.value='';
  lines.append(line);
  line.querySelector("select").focus();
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
 location.assign(url);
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
 for(const part of all('body>header,main'))part.inert=open;
 document.querySelector('.skip').inert=open;
 if(open) document.getElementById('dismiss').focus();
 else if(small.matches)menu.focus();
}
menu.onclick=()=>setDrawer(true);
scrim.onclick=document.getElementById('dismiss').onclick=()=>setDrawer(false);
small.addEventListener('change',()=>setDrawer(false));
const root=document.documentElement;
function applyMode(theme) {
 root.dataset.theme=theme;
 document.body.dataset.theme=theme;
 const label=theme==='dark'?'Switch to light mode':'Switch to dark mode';
 mode.title=label;
 mode.setAttribute('aria-label',label);
}
applyMode(root.dataset.theme==='dark'?'dark':'light');
mode.onclick=()=>{
 applyMode(root.dataset.theme==='dark'?'light':'dark');
 try{localStorage.setItem('saiko-theme',root.dataset.theme)}catch{}
};
window.addEventListener('storage',e=>{
 if(e.key==='saiko-theme' && ['light','dark'].includes(e.newValue))applyMode(e.newValue)
});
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

const buyer = document.querySelector('.buyer');
if (buyer) {
 const form = buyer.closest('form');
 const input = buyer.querySelector('[name=customer_name]');
 const choice = buyer.querySelector('[name=customer]');
 const contact = document.getElementById('contact');
 const message = document.getElementById('match');
 const normalize = name => name.trim().replace(/\s+/g,' ').toLowerCase();
 const records = Array.from(choice.querySelectorAll('[data-name]'));
 if (choice.selectedOptions[0]?.dataset.name) input.value = choice.selectedOptions[0].dataset.name;
 function matchCustomer(reset) {
   const name = normalize(input.value);
   const matches = records.filter(option => normalize(option.dataset.name) === name);
   for (const option of records) option.disabled = option.hidden = !matches.includes(option);
   if (reset || !choice.value) choice.value = matches.length === 1 ? matches[0].value : '';
   const current = choice.selectedOptions[0]?.dataset;
   const creating = !!name && (!matches.length || choice.value === 'new');
   document.getElementById('identity').hidden = !matches.length;
   choice.required = !!matches.length;
   contact.hidden = !creating;
   for (const field of contact.querySelectorAll('input')) field.disabled = !creating;
   form.elements.phone.required = choice.value === 'new';
   message.textContent = !name ? 'Search by company, customer ID or phone.' :
     creating ? (matches.length ? 'Enter a different phone number to create a separate ID.' :
       'New customer · A customer ID will be created when you save. Contact details are optional.') :
     current?.code ? [current.code,current.phone,current.address,current.tax].filter(Boolean).join(' · ') :
       'Multiple customers share this name. Select the correct ID.';
 }
 const menu = document.getElementById('companies');
 const browse = document.getElementById('browse');
 const picker = document.querySelector('.company-picker');
 const fold = text => normalize(text.normalize('NFKD').replace(/\p{M}/gu,''))
   .replace(/[^\p{L}\p{N}]+/gu,' ').trim();
 const index = records.map(option => {
   const {name,code,phone} = option.dataset;
   const key = fold(name);
   return {option,key,words:key.split(' '),code:fold(code).replaceAll(' ',''),phone};
 });

 // One insertion, deletion, substitution or adjacent transposition in a word.
 function near(a,b) {
   if (a.length < 4 || Math.abs(a.length-b.length)>1) return false;
   if (a.length>b.length) [a,b]=[b,a];
   let i=0;
   while(i<a.length && a[i]===b[i]) i++;
   if(a.length!==b.length) return a.slice(i)===b.slice(i+1);
   return a.slice(i+1)===b.slice(i+1) ||
     (a[i]===b[i+1] && a[i+1]===b[i] && a.slice(i+2)===b.slice(i+2));
 }
 function rank(row,query,terms) {
   if (!query || row.key===query) return 0;
   if (row.key.startsWith(query)) return 1;
   const compact=query.replaceAll(' ','');
   if (row.code.includes(compact) || row.phone.includes(compact)) return 2;
   if (terms.every(term=>row.words.some(word=>word.startsWith(term)))) return 3;
   if (terms.every(term=>row.key.includes(term))) return 4;
   return terms.every(term=>row.key.includes(term) || row.words.some(word=>near(term,word))) ? 5 : Infinity;
 }
 let active=-1, results=[];
 function expanded(open) {
   menu.hidden=!open;
   input.setAttribute('aria-expanded',String(open));
   browse.setAttribute('aria-expanded',String(open));
   input.removeAttribute('aria-activedescendant');
   active=-1;
 }
 function showCompanies(showAll=false) {
   const query=showAll ? '' : fold(input.value);
   const terms=query.split(' ');
   results=index.map(row=>({row,score:rank(row,query,terms)}))
     .filter(item=>Number.isFinite(item.score)).sort((a,b)=>a.score-b.score)
     .map(item=>item.row.option);
   menu.replaceChildren();
   if (!results.length) {
     const hint=document.createElement('div');
     hint.className='meta';
     hint.textContent=index.length ? 'No matching companies' : 'No saved companies yet';
     menu.append(hint);
   }
   if (input.value.trim() && !showAll && !records.some(o=>normalize(o.dataset.name)===normalize(input.value))) results.push(null);
   results.forEach((option,i)=>{
     const el=document.createElement('div');
     el.id='company-option-'+i;
     el.setAttribute('role','option');
     el.setAttribute('aria-selected',String(!!option && option.value===choice.value));
     const title=document.createElement('strong');
     title.textContent=option ? option.dataset.name : '＋ Add “'+input.value.trim()+'”';
     el.append(title);
     if (option) {
       const {code,phone,address}=option.dataset;
       const desc=document.createElement('span');
       desc.textContent=[code,phone||address].filter(Boolean).join(' · ');
       el.append(desc);
     }
     el.addEventListener('click',()=>selectCompany(i));
     menu.append(el);
   });
   expanded(true);
   menu.dataset.all=String(!query);
   menu.scrollTop=0;
 }
 function selectCompany(i) {
   const option=results[i];
   if (option) {
     for (const field of contact.querySelectorAll('input')) {
       if (field.type==='checkbox') field.checked=false;
       else field.value='';
     }
     input.value=option.dataset.name;
     choice.value=option.value;
     matchCustomer(false);
   } else {
     matchCustomer(true);
   }
   input.focus({preventScroll:true});
   expanded(false);
 }
 function highlight(i) {
   if (!results.length) return;
   menu.querySelector('.highlight')?.classList.remove('highlight');
   active=(i+results.length)%results.length;
   const el=document.getElementById('company-option-'+active);
   el.classList.add('highlight');
   input.setAttribute('aria-activedescendant',el.id);
   el.scrollIntoView({block:'nearest'});
 }
 input.addEventListener('input',()=>{matchCustomer(true);showCompanies()});
 input.addEventListener('focus',()=>showCompanies());
 input.addEventListener('click',()=>showCompanies());
 browse.addEventListener('mousedown',e=>e.preventDefault());
 browse.addEventListener('click',()=>{
   if (!menu.hidden && menu.dataset.all==='true') { expanded(false);return; }
   input.focus();
   showCompanies(true);
 });
 menu.addEventListener('mousedown',e=>e.preventDefault());
 document.addEventListener('pointerdown',e=>{if (!picker.contains(e.target)) expanded(false)});
 picker.addEventListener('focusout',e=>{if (!picker.contains(e.relatedTarget)) expanded(false)});
 input.addEventListener('keydown',e=>{
   if (e.isComposing) return;
   if (e.key==='ArrowDown' || e.key==='ArrowUp') {
     e.preventDefault();
     if (menu.hidden) showCompanies();
     highlight(active<0 ? (e.key==='ArrowDown'?0:results.length-1) : active+(e.key==='ArrowDown'?1:-1));
   } else if (e.key==='Escape' && !menu.hidden) {
     e.preventDefault();expanded(false);
   } else if (e.key==='Enter' && !menu.hidden) {
     e.preventDefault();
     if (active>=0) selectCompany(active);
     else if (results.length) highlight(0);
   }
 });

 choice.addEventListener('change',()=>matchCustomer(false));
 matchCustomer(false);
 const total = document.getElementById('total');
 if (total) {
   function refresh() {
     const instant = form.elements.immediate.checked;
     document.getElementById('submit-order').textContent = instant ? 'Create invoice' : 'Place order';
     document.getElementById('timing').textContent = instant ?
       'Requires available stock. Packing is still required before dispatch.' :
       'Reserve available items now. Review and issue the invoice after packing.';
     let net = 0;
     const format = paise => '₹'+(paise/100).toLocaleString('en-IN',{minimumFractionDigits:2,maximumFractionDigits:2});
     const used = new Set();
     for (const line of lines.children) {
       const remove = line.querySelector('[data-remove]');
       remove.hidden = lines.children.length===1;
       remove.setAttribute('aria-label','Remove item '+(Array.from(lines.children).indexOf(line)+1));
       const product = line.querySelector('[name=product]');
       const option = product.selectedOptions[0];
       product.setCustomValidity(product.value && used.has(product.value) ?
         'Combine quantities for this product on one line.' : '');
       used.add(product.value);
       const qty = Math.round(Number(line.querySelector('[name=qty]').value)*1000);
       const price = Math.round(Number(line.querySelector('[name=price]').value)*100);
       line.querySelector('[name=qty]').setCustomValidity(
         instant && option?.value && qty > Number(option.dataset.free) ?
           'Not enough free stock. Uncheck Issue invoice now to queue production.' : '');
       net += Math.round(qty*price/1000);
     }
     const base = net - Math.round(form.elements.discount.value*100);
     const rate = Math.round(form.elements.rate.value*100);
     document.getElementById('subtotal').textContent=format(net);
     document.getElementById('discount-amount').textContent=format(net-base);
     document.getElementById('tax-amount').textContent=base<0 || rate>10000 ? '—' : format(Math.round(base*rate/10000));
     total.value = base < 0 || rate > 10000 ? 'Check discount or tax' :
       'Total INR '+((base + Math.round(base*rate/10000))/100).toFixed(2);
   }
   // Numeric fields already update on input. Replacing the button text on
   // blur can swallow the following tap in mobile WebKit.
   form.addEventListener('input',refresh);
   form.addEventListener('change',e=>{
     if(e.target.matches('select,input[type=checkbox]'))refresh();
   });
   form.addEventListener('click',e=>{
     if(e.target.closest('#add,[data-remove],[data-restore]'))refresh();
   });
   refresh();
 }
}

const catalog = document.getElementById('catalog');
if (catalog) {
 const name = catalog.querySelector('#find-stock');
 const category = catalog.querySelector('#stock-kind');
 const stock = catalog.querySelector('#availability');
 const items = Array.from(catalog.querySelectorAll('.stock-card'));
 function filterStock() {
   let count = 0;
   const term = name.value.toLowerCase().trim();
   for (const item of items) {
     const level = item.dataset.level;
     const available = !stock.value || stock.value === level || (stock.value==='low' && level==='out');
     item.hidden = !available || (category.value && category.value!==item.dataset.kind) ||
       !item.querySelector('strong').textContent.toLowerCase().includes(term);
     if (!item.hidden) count++;
   }
   catalog.querySelector('.count-pill').textContent = count + ' of ' + items.length;
   catalog.querySelector('#no-stock').hidden = !!count || !items.length;
 }
 catalog.addEventListener('input',filterStock);
 catalog.querySelector('#reset-stock').onclick=()=>{
   name.value=category.value=stock.value='';
   filterStock();
   name.focus();
 };
 filterStock();
}
