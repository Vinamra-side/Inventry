(() => {
  const cards = [...document.querySelectorAll('.live-roast')];
  const branch = document.querySelector('#workspace').dataset.location;
  const workerURL = '/static/roast-worker.js';
  const supported = 'Notification' in window && 'serviceWorker' in navigator &&
    'ServiceWorkerRegistration' in window && 'showNotification' in ServiceWorkerRegistration.prototype;
  const tag = id => 'saiko-roast-' + id;
  async function getWorker() {
    const registration = await navigator.serviceWorker.register(workerURL);
    if (registration.active) return registration;
    const worker = registration.installing || registration.waiting;
    if (!worker) throw new Error();
    await new Promise((resolve, reject) => {
      const timeout = setTimeout(reject, 10000);
      function check() {
        if (!['activated', 'redundant'].includes(worker.state)) return;
        clearTimeout(timeout);
        worker.removeEventListener('statechange', check);
        if (worker.state === 'activated') resolve();
        else reject();
      }
      worker.addEventListener('statechange', check);
      check();
    });
    return registration;
  }
  const {user, branch: branchId, owner} = document.currentScript.dataset;
  const prefix = 'saiko-roast-alerts-' + user + '-';
  const localKey = prefix + branchId;
  const key = owner === '1' ? prefix + 'all' : localKey;
  const offer = document.querySelector('#notification-offer');
  const settings = document.querySelector('#notification-settings');
  const toggle = settings?.querySelector('[role=switch]');
  const action = toggle || offer?.querySelector('[data-enable]');
  const message = (settings || offer)?.querySelector('[data-notice]');
  const ios = /iPhone|iPad|iPod/.test(navigator.userAgent) ||
    (navigator.platform === 'MacIntel' && navigator.maxTouchPoints > 1);
  const needsInstall = ios && !navigator.standalone && !matchMedia('(display-mode: standalone)').matches;
  const available = supported && !needsInstall;
  const read = k => { try { return localStorage.getItem(k); } catch { return null; } };
  const save = (k,v) => { try { localStorage.setItem(k,v); return true; } catch { return false; } };
  // Owners previously opted in by location. Retain those boundaries until a global choice.
  function legacyChoices() {
    if (owner !== '1' || read(key)) return [];
    try { return Object.keys(localStorage).filter(k => k.startsWith(prefix) && /^\d+$/.test(k.slice(prefix.length))); }
    catch { return []; }
  }
  const chosen = () => read(key) || read(localKey);
  const enabled = () => available && Notification.permission === 'granted' && chosen() === 'on';
  const blocked = 'Allow notifications for Saiko in your device or browser settings, then try again.';
  const failed = 'Could not save notifications. Check your browser permissions and try again.';
  let busy = false;
  function render(note = '') {
    if (!action) return;
    const mixed = legacyChoices().some(k => read(k) === 'on');
    const subscribed = read(key) === 'on' || mixed;
    const on = available && Notification.permission === 'granted' && subscribed;
    if (toggle) {
      toggle.setAttribute('aria-checked', String(on));
      toggle.querySelector('span').textContent = on ? 'On' : 'Off';
    }
    action.disabled = busy || !available || Notification.permission === 'denied';
    message.textContent = note || (needsInstall ? 'In Safari, tap Share, then Add to Home Screen. Open Saiko from there to enable alerts.' :
      !supported ? 'Device alerts are unavailable in this browser. Use the bell to view active roasts.' :
      Notification.permission === 'denied' ? blocked :
      mixed ? 'Using your previous franchise preferences. Changing this switch applies to all franchises.' :
      owner === '1' && settings ? 'Applies to your roasts across all franchises.' : '');
  }
  if (offer && !chosen() && !legacyChoices().length && available && Notification.permission !== 'denied') {
    offer.showModal();
    offer.querySelector('[data-dismiss]').onclick = () => offer.close();
    offer.addEventListener('close', () => { if (!chosen()) save(key,'off'); });
  }
  if (action) {
    render();
    window.addEventListener('pageshow', () => render());
    window.addEventListener('storage', () => render());
    document.addEventListener('visibilitychange', () => { if (!document.hidden) render(); });
    action.onclick = async () => {
      if (busy) return;
      const turnOff = toggle?.getAttribute('aria-checked') === 'true';
      busy = true;
      render();
      let note = '';
      try {
        if (!turnOff) {
          const permission = Notification.permission === 'default' ?
            await Notification.requestPermission() : Notification.permission;
          if (permission !== 'granted') {
            note = permission === 'denied' ? blocked : 'Notifications are still off.';
            return;
          }
          await getWorker();
          if (offer && !offer.open) return;
        }
        if (!save(key, turnOff ? 'off' : 'on')) throw new Error();
        offer?.close();
        if (turnOff) {
          navigator.serviceWorker.getRegistration(workerURL).then(async reg => {
            if (reg?.getNotifications) for (const n of await reg.getNotifications()) {
              if (n.data?.user === user) n.close();
            }
          }).catch(() => {});
        }
      } catch { note = failed; }
      finally { busy = false; render(note); }
    };
  }
  if (!document.querySelector('#workspace.roasting') || !supported || Notification.permission !== 'granted') return;
  async function sync() {
    const latestKey = localKey + '-latest';
    const idOf = card => card.querySelector('[data-batch]').dataset.batch;
    const pending = cards.filter(card => card.dataset.own === '1' &&
      Number(idOf(card)) > Number(read(latestKey))).sort((a,b) => Number(idOf(a))-Number(idOf(b)));
    const reg = enabled() && pending.length ? await getWorker() : await navigator.serviceWorker.getRegistration(workerURL);
    if (!reg) return;
    for (const card of pending) {
      if (!enabled()) break;
      const id = idOf(card);
      const stamp = Number(card.querySelector('[data-start]').dataset.start)*1000;
      await reg.showNotification('Saiko · Roast #' + id, {
        body:'Started at '+new Date(stamp).toLocaleTimeString()+'. Tap to view the timer.',
        tag:tag(id), timestamp:stamp, requireInteraction:true, icon:'/static/app-icon-192.png',
        data:{id,branch,user}
      });
      save(latestKey,id);
    }
    if (!reg.getNotifications) return;
    const finished = new Set([...document.querySelectorAll('.batch .timer:not([data-end=""])')].map(el => tag(el.closest('.batch').dataset.batch)));
    for (const n of await reg.getNotifications()) if (finished.has(n.tag)) n.close();
  }
  sync().catch(() => {}); // The in-app timer remains available offline.
})();
