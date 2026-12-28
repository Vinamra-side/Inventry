try {
  const theme = localStorage.getItem('saiko-theme');
  document.documentElement.dataset.theme = theme === 'dark' || (!theme && matchMedia('(prefers-color-scheme:dark)').matches) ? 'dark' : 'light';
} catch (_) {}
