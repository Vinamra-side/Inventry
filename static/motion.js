(() => {
  const reduced = matchMedia('(prefers-reduced-motion: reduce)');


  let previous; try {previous=JSON.parse(sessionStorage.getItem("saiko-glide"));sessionStorage.removeItem("saiko-glide")}catch{}
  
  for(const group of document.querySelectorAll('.periods, .franchise-picker, nav.locations')){
    const tabs=Array.from(group.querySelectorAll(':scope > a'));
    const selected=tabs.find(t=>t.hasAttribute('aria-current'));
    if(!selected || tabs.length<2)continue;
    const signature=group.className+'|'+tabs.map(t=>t.textContent.trim()).join('|');
    const pending=previous?.signature===signature && previous.to===tabs.indexOf(selected) ? previous:null;
    const pill=document.createElement('span');
    pill.className='saiko-indicator';
    pill.setAttribute('aria-hidden','true');
    group.prepend(pill);
    group.classList.add('saiko-track');
    if(group.matches('.periods')){
      group.setAttribute('role','navigation');
      group.setAttribute('aria-label',selected.search.includes('status=')?'Payment status':'Reporting period');
    }
    const duration=380, clock=()=>Date.now();
    let active=selected,animation,initialized=false;
    const rect=tab=>({transform:'translate3d('+tab.offsetLeft+'px,'+tab.offsetTop+'px,0)',width:tab.offsetWidth+'px',height:tab.offsetHeight+'px'});
    function place(from,start){
      if(!active.offsetWidth)return;
      const box=rect(active);
      Object.assign(pill.style,box);
      const elapsed=clock()-start;
      if(from&&elapsed<duration&&!reduced.matches&&pill.animate){
        animation?.cancel();
        animation=pill.animate([rect(from),box],{duration,delay:-Math.max(0,elapsed),easing:'cubic-bezier(.32,.72,0,1)'});
      }
      const x=active.offsetLeft;
      if(x<group.scrollLeft||x+active.offsetWidth>group.scrollLeft+group.clientWidth){
        group.scrollTo({left:x+(active.offsetWidth-group.clientWidth)/2,behavior:'auto'});
      }
    }
    function align(){
      if(!active.offsetWidth)return;
      if(!initialized && pending){
        group.scrollLeft=pending.scroll;
        place(tabs[pending.from],pending.start);
        if(pending.focus)selected.focus({preventScroll:true});
      }else place();
      initialized=true;
    }
    selected.classList.add('pill-current');
    align();
    const observer=new ResizeObserver(align);
    [group,...tabs].forEach(t=>observer.observe(t));
    document.fonts?.ready.then(align);
    group.addEventListener('click',event=>{
      const target=event.target.closest('a');
      if(!tabs.includes(target)||event.defaultPrevented||event.button||event.metaKey||event.ctrlKey||event.altKey||event.shiftKey)return;
      if(active!==selected || target===selected){
        event.preventDefault();event.stopPropagation();return;
      }
      
      const start=clock();
      active=target;
      selected.classList.remove('pill-current');
      target.classList.add('pill-current');
      place(selected,start);
      try{sessionStorage.setItem("saiko-glide",JSON.stringify({signature,from:tabs.indexOf(selected),to:tabs.indexOf(target),start,scroll:group.scrollLeft,focus:event.detail===0}))}catch{}
      window.restoreGlide=()=>{animation?.cancel();target.classList.remove("pill-current");selected.classList.add("pill-current");active=selected;align()};
    });
    group.addEventListener('keydown',e=>{
      const i=tabs.indexOf(e.target);
      if(i<0)return;
      const j={ArrowLeft:(i+tabs.length-1)%tabs.length,ArrowRight:(i+1)%tabs.length,Home:0,End:tabs.length-1}[e.key];
      if(j!==undefined){e.preventDefault();tabs[j].focus()}
      if(e.key===' '){e.preventDefault();tabs[i].click()}
    });
    window.addEventListener('pagehide',()=>observer.disconnect(),{once:true});
  }
  for (const menu of document.querySelectorAll('header .popover')) {
    menu.addEventListener('toggle', () => {
      const panel = menu.querySelector('div');
      if (!menu.open || reduced.matches || !panel.animate) return;
      const button = menu.querySelector('summary').getBoundingClientRect();
      const box = panel.getBoundingClientRect();
      const x = Math.min(box.width,Math.max(0,button.left+button.width/2-box.left));
      panel.style.transformOrigin = x+'px top';
      panel.animate([{opacity:0,transform:'scale(.94) translateY(-5px)'},
        {opacity:1,transform:'none'}], {duration:155,easing:'ease-out'});
    });
  }

  // Keep the submitter enabled so its name and value reach Flask.
  let pending;
  function reset() {
    if (!pending) return;
    clearTimeout(pending.timer);
    clearTimeout(pending.timeout);
    pending.undo?.();
    pending.button.removeAttribute('aria-busy');
    pending = null;
  }
  document.addEventListener('submit', event => {
    const form = event.target;
    if (event.defaultPrevented || form.method !== 'post') return;
    if (pending?.form === form) {
      event.preventDefault();
      return;
    }
    reset();
    const button = event.submitter || form.querySelector('button:not([type=button])');
    if (!button) return;
    let undo;
    // Preview packing only. The server still validates quantities and decides the final stage.
    if (form.getAttribute('action') === '/do/advance' && button.value === 'packed') {
      const mark = form.closest('tr')?.querySelector('mark');
      if (mark) {
        const old = mark.textContent;
        const label = button.textContent;
        mark.textContent = 'packed';
        mark.classList.add('preview-pack');
        button.textContent = 'Saving packing status…';
        undo = () => {
          mark.textContent = old;
          mark.classList.remove('preview-pack');
          button.textContent = label;
        };
        queueMicrotask(() => { if (event.defaultPrevented) reset(); });
      }
    }
    pending = {
      form,button,undo,
      timer:setTimeout(() => button.setAttribute('aria-busy','true'),120),
      timeout:setTimeout(reset,30000)
    };
  });
  window.navigation?.addEventListener('navigateerror', reset);
  window.addEventListener('keydown', e => { if(e.key==='Escape' && pending?.undo) reset(); });
  window.addEventListener('pageshow', reset);
  window.addEventListener('pagehide', reset);
})();
