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
})();
