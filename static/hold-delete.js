(() => {
  let hold;
  function cancel() {
    if (!hold) return;
    clearTimeout(hold.timer);
    hold.button.classList.remove('holding');
    hold = null;
  }
  function start(button, pointer, key) {
    cancel();
    if (button.disabled) return;
    button.classList.add('holding');
    hold = {button, pointer, key, timer: setTimeout(() => {
      cancel();
      if (!button.isConnected || !button.getClientRects().length || document.hidden) return;
      const form = button.form;
      const confirmed = document.createElement('input');
      confirmed.type = 'hidden';
      confirmed.name = 'held';
      confirmed.value = 'yes';
      form.append(confirmed);
      button.disabled = true;
      form.requestSubmit();
    }, 2000)};
  }
  document.addEventListener('pointerdown', e => {
    cancel();
    const button = e.target.closest('.hold-delete');
    if (!button || !e.isPrimary || e.button !== 0) return;
    button.setPointerCapture(e.pointerId);
    start(button, e.pointerId);
  });
  document.addEventListener('pointermove', e => {
    if (hold?.pointer !== e.pointerId) return;
    const r = hold.button.getBoundingClientRect();
    if (e.clientX < r.left || e.clientX > r.right || e.clientY < r.top || e.clientY > r.bottom) cancel();
  });
  for (const type of ['pointerup', 'pointercancel', 'lostpointercapture']) {
    document.addEventListener(type, e => {
      if (hold?.pointer === e.pointerId) cancel();
    });
  }
  document.addEventListener('contextmenu', e => {
    if (e.target.closest('.hold-delete')) e.preventDefault();
  });
  document.addEventListener('keydown', e => {
    if (e.key === 'Escape') cancel();
    if (!e.target.matches('.hold-delete') || !['Enter',' '].includes(e.key)) return;
    e.preventDefault();
    if (!e.repeat) start(e.target, null, e.key);
  });
  document.addEventListener('keyup', e => { if (hold?.key === e.key) cancel(); });
  document.addEventListener('focusout', e => { if (hold?.button === e.target) cancel(); });
  document.addEventListener('visibilitychange', cancel);
  window.addEventListener('blur', cancel);
  window.addEventListener('pagehide', cancel);
  window.addEventListener('pageshow', () => {
    document.querySelectorAll('.hold-delete').forEach(button => {
      button.disabled = false;
      button.form.querySelector('[name=held]')?.remove();
    });
  });
})();
