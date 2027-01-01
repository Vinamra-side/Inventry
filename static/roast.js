(() => {
  // Prepare phone photos before submitting to the existing authenticated upload.
  async function prepare(file) {
    const image = new Image();
    const url = URL.createObjectURL(file);
    try {
      image.src = url;
      await image.decode();
      const scale = Math.min(1, 1600 / Math.max(image.width, image.height));
      const canvas = document.createElement('canvas');
      canvas.width = Math.max(1, Math.round(image.width * scale));
      canvas.height = Math.max(1, Math.round(image.height * scale));
      canvas.getContext('2d').drawImage(image, 0, 0, canvas.width, canvas.height);
      const jpeg = await new Promise(resolve => canvas.toBlob(resolve, 'image/jpeg', .82));
      if (!jpeg) throw new Error();
      return new File([jpeg], 'beans.jpg', {type:'image/jpeg'});
    } finally {
      URL.revokeObjectURL(url);
    }
  }
  for (const box of document.querySelectorAll('.bean-camera')) {
    const form = box.closest('form');
    const inputs = [...box.querySelectorAll('input')];
    const button = box.querySelector('button');
    const message = box.querySelector('[role=status]');
    const capacity = 6 - box.closest('.batch').querySelectorAll('img').length;
    let revision = 0;
    let prepared = [];
    button.disabled = true;
    if (!capacity) {
      inputs.forEach(input => input.parentElement.hidden = true);
      button.hidden = true;
      message.textContent = 'All six photos have been uploaded.';
      continue;
    }
    box.addEventListener('change', async () => {
      const current = ++revision;
      button.disabled = true;
      prepared = [];
      const files = inputs.flatMap(input => [...input.files]);
      if (!files.length || files.length > capacity) {
        message.textContent = 'Choose up to ' + capacity + ' more photos.';
        return;
      }
      message.textContent = 'Preparing photos…';
      const ready = [];
      try {
        for (const file of files) {
          if (revision !== current) return;
          ready.push(await prepare(file));
        }
        if (current !== revision) return;
        if (ready.reduce((n, f) => n + f.size, 0) > 4000000) {
          message.textContent = 'Choose fewer photos and upload them in groups.';
          return;
        }
        prepared = ready;
        message.textContent = ready.length === 1 ? '1 photo ready' : ready.length + ' photos ready';
        button.disabled = false;
      } catch {
        if (current === revision) message.textContent = 'Unable to read the image. Try a JPEG or PNG.';
      }
    });
    form.addEventListener('formdata', event => {
      if (!prepared.length) return;
      event.formData.delete('images');
      for (const file of prepared) event.formData.append('images', file);
    });
  }

  const cards = [...document.querySelectorAll('.live-roast')];
  const branch = document.querySelector('#workspace').dataset.location;
  const workerURL = '/static/roast-worker.js';
  const supported = 'Notification' in window && 'serviceWorker' in navigator &&
    'showNotification' in ServiceWorkerRegistration.prototype;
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
  const settings = document.querySelector('#roast-alert-settings');
  const toggle = settings.querySelector('button');
  const message = settings.querySelector('span');
  const key = 'saiko-roast-alerts-' + settings.dataset.key;
  const ios = /iPhone|iPad|iPod/.test(navigator.userAgent) ||
    (navigator.platform === 'MacIntel' && navigator.maxTouchPoints > 1);
  if (!supported || (ios && !navigator.standalone && !matchMedia('(display-mode: standalone)').matches)) {
    message.textContent = ios ?
      'For phone alerts, add Saiko to your Home Screen, open it there and enable roast notifications.' :
      'Roast alerts are available in the bell. This browser does not support device alerts.';
    return;
  }
  function read(suffix) {
    try { return localStorage.getItem(key + suffix); } catch { return null; }
  }
  let enabled = read('') === 'on' && Notification.permission === 'granted';
  const blocked = 'Allow notifications for Saiko in your device or browser settings, then try again.';
  const failed = 'Device alert unavailable. Check the bell for active roasts.';
  function render() {
    toggle.hidden = false;
    toggle.setAttribute('aria-pressed',String(enabled));
    toggle.textContent = enabled ? 'Turn off roast notifications' : 'Enable roast notifications';
    message.textContent = enabled ? 'Start alerts are on for your roasts on this device.' :
      'Get a start-time notification when you begin a roast on this device.';
  }
  async function permission() {
    return (Notification.permission === 'default' ? await Notification.requestPermission() : Notification.permission) === 'granted';
  }
  async function notify(card) {
    const id = card.querySelector('[data-batch]').dataset.batch;
    const stamp = Number(card.querySelector('[data-start]').dataset.start) * 1000;
    const registration = await getWorker();
    await registration.showNotification('Saiko · Roast #' + id, {
      body: 'Started at ' + new Date(stamp).toLocaleTimeString() + '. Tap to view the timer.',
      tag: tag(id), timestamp: stamp, requireInteraction:true,
      icon:'/static/app-icon-192.png', data:{id,branch}
    });
    if (card.dataset.own === '1' && Number(read('-latest')) < Number(id)) {
      try { localStorage.setItem(key + '-latest',id); } catch {}
    }
  }
  async function sendNew() {
    const latest = Number(read('-latest'));
    const pending = cards.filter(card => card.dataset.own === '1' &&
      Number(card.querySelector('[data-batch]').dataset.batch) > latest);
    for (const card of pending.reverse()) {
      if (!enabled) break;
      await notify(card);
    }
  }
  render();
  toggle.addEventListener('click', async () => {
    toggle.disabled = true;
    try {
      if (!enabled && !await permission()) {
        message.textContent = blocked;
        return;
      }
      if (!enabled) await getWorker();
      localStorage.setItem(key, enabled ? 'off' : 'on');
      enabled = !enabled;
      render();
      if (enabled) await sendNew();
    } catch { message.textContent = failed; }
    finally { toggle.disabled = false; }
  });
  if (enabled) sendNew().catch(() => { message.textContent = failed; });
  for (const card of cards) {
    const button = card.querySelector('.roast-notification button');
    const note = card.querySelector('.roast-notification span');
    button.hidden = false;
    button.addEventListener('click', async () => {
      button.disabled = true;
      try {
        if (!await permission()) { note.textContent = blocked; return; }
        await notify(card);
        note.textContent = 'Start time sent. Tap the notification to open the timer.';
      } catch { note.textContent = failed; }
      finally { button.disabled = false; }
    });
  }
  if (Notification.permission === 'granted') {
    navigator.serviceWorker.getRegistration(workerURL).then(async reg => {
      if (!reg?.getNotifications) return;
      const finished = new Set([...document.querySelectorAll('.batch .timer:not([data-end=""])')]
        .map(el => tag(el.closest('.batch').dataset.batch)));
      for (const n of await reg.getNotifications()) if (finished.has(n.tag)) n.close();
    }).catch(() => {});
  }
})();
