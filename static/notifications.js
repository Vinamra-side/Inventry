(() => {
  const timers = [...document.querySelectorAll('.roast-strip [data-running]')];
  const result = document.querySelector('#alert-result');
  const test = document.getElementById('test-roast-alert');
  const workerURL = '/static/roast-worker.js';
  const supported = 'Notification' in window && 'serviceWorker' in navigator &&
    'ServiceWorkerRegistration' in window && 'showNotification' in ServiceWorkerRegistration.prototype;
  const tag = id => 'saiko-roast-' + id;
  async function getWorker() {
    const existing = await navigator.serviceWorker.getRegistration(workerURL);
    if (existing?.active?.scriptURL === new URL(workerURL,location.href).href) return existing;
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
  const enabled = locationKey => available && Notification.permission === 'granted' &&
    (read(key) || read(locationKey)) === 'on';
  const blocked = /Android/i.test(navigator.userAgent) ?
    'Allow notifications for this site in Chrome and for Chrome or Saiko in Android Settings. Then reopen Saiko.' :
    'Allow notifications for Saiko in your device or browser settings, then try again.';
  const failed = 'Could not save notifications. Check your browser permissions and try again.';
  let busy = false;
  function render(note = '') {
    if (!action) return;
    const mixed = legacyChoices().some(k => read(k) === 'on');
    const subscribed = read(key) === 'on' || mixed;
    const on = available && Notification.permission === 'granted' && subscribed;
    if (test) test.hidden = !on;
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
        if (!turnOff) runSync();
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
  if (test) test.onclick = async () => {
    test.disabled = true;
    try {
      const reg = await getWorker();
      await reg.showNotification('Saiko · Test notification', {
        body:'Roast start alerts are enabled on this device.',
        tag:'saiko-test-' + user, icon:'/static/app-icon-192.png', data:{user}
      });
      render('Test sent to your browser. If it did not appear, check notification settings on your phone and in your browser.');
    } catch { render(blocked); }
    finally { test.disabled = false; }
  };

  function report(text) {
    if (!result) return;
    result.textContent = text;
    result.hidden = !text;
  }
  async function sync() {
    if (!supported || Notification.permission !== 'granted') {
      if (timers.length && chosen() === 'on') report(blocked);
      return;
    }
    const finished = new Set([...document.querySelectorAll('.batch .timer:not([data-end=""])')]
      .map(el => tag(el.closest('.batch').dataset.batch)));
    if (finished.size) {
      navigator.serviceWorker.getRegistration(workerURL).then(async reg => {
        if (reg?.getNotifications) for (const n of await reg.getNotifications()) {
          if (finished.has(n.tag)) n.close();
        }
      }).catch(() => {});
    }
    const pending = timers.slice().sort((a,b) => Number(a.dataset.running)-Number(b.dataset.running));
    for (const timer of pending) {
      const id = timer.dataset.running;
      const branch = owner === '1' ? timer.dataset.location : '';
      const locationKey = prefix + timer.dataset.location;
      const latestKey = locationKey + '-latest';
      if (!enabled(locationKey) || Number(read(latestKey)) >= Number(id)) continue;
      const reg = await getWorker();
      if (!enabled(locationKey) || Number(read(latestKey)) >= Number(id)) continue;
      const stamp = Number(timer.querySelector('[data-start]').dataset.start)*1000;
      const started = new Date(stamp).toLocaleTimeString();
      await reg.showNotification('Saiko · Roast #' + id, {
        body:'Started at '+started+'. Tap to view the live timer.',
        tag:tag(id), timestamp:stamp, requireInteraction:true, icon:'/static/app-icon-192.png',
        data:{id,branch,user}
      });
      save(latestKey,id);
    }
    report('');
  }
  let syncing = false;
  let retry;
  async function runSync(retried = false) {
    if (syncing) return;
    clearTimeout(retry);
    syncing = true;
    try { await sync(); }
    catch {
      report('Could not send the roast alert. Check Account settings and send a test notification.');
      if (!retried) retry = setTimeout(() => runSync(true), 2500);
    } finally { syncing = false; }
  }
  runSync();
  window.addEventListener('online', () => runSync());
  document.addEventListener('visibilitychange', () => { if (!document.hidden) runSync(); });
})();
