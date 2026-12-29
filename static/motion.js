(() => {
  const reduced = matchMedia('(prefers-reduced-motion: reduce)');

  // Remember only the outgoing tab index. Navigation is never delayed.
  for (const group of document.querySelectorAll('.sales-tabs,.periods')) {
    const tabs = Array.from(group.querySelectorAll('a'));
    const current = group.querySelector('a[aria-current]');
    if (!current) continue;
    const key = 'saiko-pill-' + group.className;
    let previous;
    try {
      previous = JSON.parse(sessionStorage.getItem(key));
      sessionStorage.removeItem(key);
    } catch {}
    group.addEventListener('click', event => {
      const target = event.target.closest('a');
      if (!target || reduced.matches || event.defaultPrevented || event.button ||
          event.metaKey || event.ctrlKey || event.shiftKey || event.altKey) return;
      try {
        sessionStorage.setItem(key,JSON.stringify({
          index:tabs.indexOf(current), destination:target.search, time:Date.now()
        }));
      } catch {}
    });
    if (reduced.matches || !current.animate || previous?.destination !== location.search ||
        Date.now()-previous.time > 10000 || !tabs[previous.index] || tabs[previous.index]===current) continue;
    const from = tabs[previous.index].getBoundingClientRect();
    const to = current.getBoundingClientRect();
    if (!to.width || !to.height) continue;
    const pill = document.createElement('span');
    pill.className = 'tab-glide';
    pill.setAttribute('aria-hidden','true');
    current.classList.add('gliding');
    current.append(pill);
    const glide = pill.animate([
      {transform:'translate('+(from.x-to.x)+'px,'+(from.y-to.y)+'px) scale('+
        from.width/to.width+','+from.height/to.height+')'},
      {transform:'none'}
    ],{duration:215,easing:'cubic-bezier(.2,.75,.25,1)'});
    const finish = () => { pill.remove(); current.classList.remove('gliding'); };
    glide.onfinish = glide.oncancel = finish;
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
    pending = {
      form,button,
      timer:setTimeout(() => button.setAttribute('aria-busy','true'),120),
      timeout:setTimeout(reset,30000)
    };
  });
  window.addEventListener('pageshow', reset);
  window.addEventListener('pagehide', reset);
})();
