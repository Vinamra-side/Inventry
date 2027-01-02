(() => {
  const panel = document.getElementById('saiko-wait');
  if (!panel?.showModal) return;
  const title = panel.querySelector('h2');
  const text = panel.querySelector('p');
  const skeleton = document.getElementById('page-loading');
  const workspace = document.getElementById('workspace');
  let short, long, delay, undo;
  function restore() {
    clearTimeout(delay);
    if (skeleton) skeleton.hidden = true;
    workspace?.removeAttribute('aria-busy');
    undo?.();
    undo = null;
  }
  function clear() {
    restore();
    clearTimeout(short);
    clearTimeout(long);
    if (panel.open) panel.close();
  }
  function watch(event, saving) {
    clear();
    if (skeleton && !saving) {
      const link = event.target.closest('a');
      if (link?.matches('#sidebar nav a')) {
        const old = document.querySelector('#sidebar nav [aria-current]');
        old?.removeAttribute('aria-current');
        link.setAttribute('aria-current','page');
        undo = () => {
          link.removeAttribute('aria-current');
          old?.setAttribute('aria-current','page');
        };
      }
      delay = setTimeout(() => {
        if (event.defaultPrevented) return clear();
        workspace.setAttribute('aria-busy','true');
        skeleton.hidden = false;
      }, 160);
    }
    short = setTimeout(() => {
      if (event.defaultPrevented) return;
      restore();
      title.textContent = saving ? 'Still processing' : 'Still loading';
      text.textContent = saving ? 'Please wait for confirmation before submitting again.' :
        'This page is taking a little longer than usual. It will open automatically when ready.';
      panel.showModal();
      long = setTimeout(() => {
        if (!panel.open) return;
        title.textContent = navigator.onLine ? 'Taking longer than expected' : 'You’re offline';
        text.textContent = saving ? 'Check your connection and verify the record before submitting again.' :
          'Check your connection. You can keep waiting or dismiss this message.';
      }, 8200);
    }, 1800);
  }
  panel.addEventListener('cancel', clear);
  window.addEventListener('keydown', event => { if (event.key === 'Escape') clear(); });
  window.navigation?.addEventListener('navigateerror', clear);
  panel.querySelector('button').addEventListener('click', clear);
  window.addEventListener('pagehide', clear);
  window.addEventListener('pageshow', clear);
  window.addEventListener('submit', e => {
    if (!e.defaultPrevented && !e.target.target && e.target.method !== 'dialog') watch(e, e.target.method === 'post');
  });
  window.addEventListener('click', e => {
    if (e.defaultPrevented || e.button || e.ctrlKey || e.metaKey || e.shiftKey || e.altKey) return;
    const a = e.composedPath().find(node => node instanceof HTMLAnchorElement);
    if (!a || !a.hasAttribute('href') || a.target || a.hasAttribute('download') || a.getAttribute('href').startsWith('#')) return;
    if (a.origin === location.origin && ['/', '/login', '/billing-setup'].includes(a.pathname)) watch(e, false);
  });
})();
