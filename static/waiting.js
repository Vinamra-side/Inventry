(() => {
  const panel = document.getElementById('saiko-wait');
  if (!panel?.showModal) return;
  const title = panel.querySelector('h2');
  const text = panel.querySelector('p');
  let short, long;
  function clear() {
    clearTimeout(short);
    clearTimeout(long);
    if (panel.open) panel.close();
  }
  function watch(event, saving) {
    clear();
    short = setTimeout(() => {
      if (event.defaultPrevented) return;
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
