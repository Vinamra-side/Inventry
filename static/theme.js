try {
  const theme = localStorage.getItem('saiko-theme');
  document.documentElement.dataset.theme = theme === 'dark' || (!theme && matchMedia('(prefers-color-scheme:dark)').matches) ? 'dark' : 'light';
} catch (_) {}

const syncTheme=()=>document.getElementById('analytics')?.setAttribute('data-theme',document.documentElement.dataset.theme||'light')
new MutationObserver(syncTheme).observe(document.documentElement,{attributes:true,attributeFilter:['data-theme']})
document.addEventListener('DOMContentLoaded',syncTheme)