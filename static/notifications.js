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
        body:'Roast alerts are on. Elapsed time updates while Saiko is running.',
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
  function showElapsed(reg, data, start, now, quiet) {
    const seconds = Math.max(0, Math.floor((now - start) / 1000));
    const elapsed = [Math.floor(seconds / 3600), Math.floor(seconds / 60) % 60, seconds % 60]
      .map(v => String(v).padStart(2, '0')).join(':');
    const time = ms => new Date(ms).toLocaleTimeString();
    return reg.showNotification('Roast #' + data.id + ' · ' + elapsed + ' elapsed', {
      body: 'As of ' + time(now) + ' · Started ' + time(start) + '. Tap for live timer.',
      tag: tag(data.id), timestamp: now, requireInteraction: true,
      ...(quiet ? {silent: true, renotify: false} : {}),
      icon: '/static/app-icon-192.png', data: {...data, checked: now}
    });
  }

  // Replace only alerts still present. Never recreate a dismissed alert on a timer tick.
  let refreshing = false;
  let wake;
  let paused = false;
  async function refreshElapsed() {
    if (refreshing || paused || !available || !timers.length ||
        !timers.some(t => enabled(prefix + t.dataset.location))) return;
    refreshing = true;
    let again = true;
    try {
      const reg = await navigator.serviceWorker.getRegistration(workerURL);
      if (!reg?.getNotifications) { again = false; return; }
      const locations = new Map(timers.map(t => [t.dataset.running, prefix + t.dataset.location]));
      const alerts = async () => (await reg.getNotifications()).filter(n =>
        n.data?.user === user && locations.has(n.data.id) && n.tag === tag(n.data.id));
      const current = await alerts();
      if (!current.length) { again = false; return; }
      const controller = new AbortController();
      const timeout = setTimeout(() => controller.abort(), 12000);
      let snapshot;
      try {
        const response = await fetch('/api/roasts/active', {
          cache: 'no-store', redirect: 'manual', signal: controller.signal
        });
        if (response.type === 'opaqueredirect' || [401,403].includes(response.status)) {
          current.forEach(n => n.close());
          again = false;
          return;
        }
        if (!response.ok) return;
        snapshot = await response.json();
      } finally { clearTimeout(timeout); }
      if (paused || !Number.isSafeInteger(snapshot.now) || !snapshot.running) return;
      again = false;
      for (const n of await alerts()) {
        const id = n.data.id;
        const start = snapshot.running[id];
        if (snapshot.user !== user || !Number.isSafeInteger(start) || !enabled(locations.get(id))) {
          n.close();
          continue;
        }
        again = true;
        const now = snapshot.now * 1000;
        if (now - (n.data.checked || 0) >= 60000) {
          await showElapsed(reg, n.data, start * 1000, now, true);
        }
      }
    } catch {
      // Keep the last timestamped reading if offline. No invented elapsed values.
    } finally {
      refreshing = false;
      if (again && !paused) scheduleRefresh();
    }
  }
  function scheduleRefresh(delay = 60000) {
    clearTimeout(wake);
    if (timers.length && available && !paused) wake = setTimeout(refreshElapsed, delay);
  }

  // Changing pages should not restart the one-minute interval.
  async function resumeUpdates() {
    if (!timers.some(t => enabled(prefix + t.dataset.location))) return;
    scheduleRefresh();
    const reg = await navigator.serviceWorker.getRegistration(workerURL);
    if (!reg?.getNotifications || paused) return;
    const now = Number(timers[0].closest('[data-server-now]').dataset.serverNow) * 1000;
    const active = new Set(timers.map(t => tag(t.dataset.running)));
    let delay = 60000;
    for (const n of await reg.getNotifications()) {
      if (n.data?.user !== user || !active.has(n.tag)) continue;
      delay = Math.min(delay, Math.max(0, (n.data.checked || 0) + 60000 - now));
    }
    scheduleRefresh(delay);
  }
  window.addEventListener('pagehide', () => { paused = true; clearTimeout(wake); });
  window.addEventListener('pageshow', event => {
    paused = false;
    if (event.persisted) refreshElapsed();
  });
  document.addEventListener('visibilitychange', () => {
    if (!document.hidden) refreshElapsed();
  });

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
      const now = Number(timer.closest('[data-server-now]').dataset.serverNow) * 1000;
      await showElapsed(reg, {id, branch, user}, stamp, now, false);
      save(latestKey,id);
    }
    report('');
    resumeUpdates().catch(() => scheduleRefresh());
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
