(() => {
  const reduced = matchMedia('(prefers-reduced-motion: reduce)');

  // Move one background immediately, then resume only the remaining motion
  // if a fast server response replaces this document mid-transition.
  for (const group of document.querySelectorAll('.sales-tabs,.periods')) {
    const tabs = Array.from(group.querySelectorAll('a'));
    const current = group.querySelector('a[aria-current]');
    if (!current || !current.animate) continue;
    const key = 'saiko-pill-' + group.className;
    const duration = 290;
    const pill = document.createElement('span');
    pill.className = 'tab-glide';
    pill.setAttribute('aria-hidden','true');
    let animation, timeout;
    function reset() {
      clearTimeout(timeout);
      animation?.cancel();
      pill.remove();
      group.classList.remove('moving');
      for (const tab of tabs) tab.classList.remove('gliding');
    }
    function glide(source, target, elapsed) {
      const from = source.getBoundingClientRect();
      const to = target.getBoundingClientRect();
      reset();
      if (!to.width || !to.height || reduced.matches || elapsed >= duration) return;
      group.classList.add('moving');
      target.classList.add('gliding');
      target.append(pill);
      animation = pill.animate([
        {transform:'translate('+(from.x-to.x)+'px,'+(from.y-to.y)+'px) scale('+
          from.width/to.width+','+from.height/to.height+')'},
        {transform:'none'}
      ],{duration,delay:-elapsed,easing:'cubic-bezier(.2,.75,.25,1)'});
      if (target === current) animation.onfinish = reset;
      else timeout = setTimeout(reset,8000);
    }
    let previous;
    try {
      previous = JSON.parse(sessionStorage.getItem(key));
      sessionStorage.removeItem(key);
    } catch {}
    if (previous?.destination === location.search && tabs[previous.index]) {
      glide(tabs[previous.index], current, Math.max(0,Date.now()-previous.time));
    }
    group.addEventListener('click', event => {
      const target = event.target.closest('a');
      if (!target || event.defaultPrevented || event.button ||
          event.metaKey || event.ctrlKey || event.shiftKey || event.altKey) return;
      if (target === current || reduced.matches) { reset(); return; }
      const time = Date.now();
      glide(pill.isConnected ? pill : current, target, 0);
      try {
        sessionStorage.setItem(key,JSON.stringify({
          index:tabs.indexOf(current), destination:target.search, time
        }));
      } catch {}
    });
    window.addEventListener('pageshow',event => { if (event.persisted) reset(); });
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
