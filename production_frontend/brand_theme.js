(() => {
  const key = 'leadstrategus_theme';
  let preference = null;
  try { preference = localStorage.getItem(key); } catch (_) {}
  const initial = preference === 'dark' || preference === 'light'
    ? preference : (window.matchMedia('(prefers-color-scheme: dark)').matches ? 'dark' : 'light');
  const apply = mode => {
    document.documentElement.dataset.theme = mode;
    if (button) {
      const dark = mode === 'dark';
      button.setAttribute('aria-pressed', String(dark));
      button.setAttribute('aria-label', dark ? 'Switch to light mode' : 'Switch to dark mode');
      button.innerHTML = dark ? '<span>Light mode</span><span aria-hidden="true">☀</span>' : '<span>Dark mode</span><span aria-hidden="true">☾</span>';
    }
  };
  const container = document.querySelector('.sidebar-bottom');
  const button = document.createElement('button');
  button.type = 'button'; button.className = 'ls-theme-toggle';
  button.addEventListener('click', () => {
    const next = document.documentElement.dataset.theme === 'dark' ? 'light' : 'dark';
    try { localStorage.setItem(key, next); } catch (_) {}
    apply(next);
  });
  if (container) container.prepend(button);
  apply(initial);
})();
