// The theme, the menu on a small screen, the clips, the downloads' table and the manual's search. Every page works without this.
{
  const root = document.documentElement, wide = matchMedia('(prefers-color-scheme: dark)');
  const theme = document.getElementById('theme'), menu = document.getElementById('menu'), side = document.getElementById('side');
  const now = () => root.dataset.theme || (wide.matches ? 'dark' : 'light');
  const show = () => { root.dataset.now = now(); theme.textContent = now() === 'dark' ? 'Light theme' : 'Dark theme'; };
  theme.hidden = false;
  theme.onclick = () => {
    root.dataset.theme = now() === 'dark' ? 'light' : 'dark';
    try { localStorage.setItem('theme', root.dataset.theme); } catch { /* it isn't remembered, then */ }
    show();
  };
  wide.addEventListener('change', show);
  show();

  // in the manual, the chapter that's open is in sight in the side column
  const open = side.querySelector('.tree a[aria-current]');
  if (open) side.scrollTop = Math.max(0, open.offsetTop - side.clientHeight / 3);

  menu.onclick = () => menu.setAttribute('aria-expanded', side.classList.toggle('open'));

  // a clip plays while it's in sight, unless the visitor wants less movement or less data
  if (!matchMedia('(prefers-reduced-motion: reduce)').matches && !navigator.connection?.saveData) {
    const seen = new IntersectionObserver(all => {
      for (const { target, isIntersecting } of all) isIntersecting ? target.play().catch(() => {}) : target.pause();
    }, { threshold: .6 });
    document.querySelectorAll('video').forEach(v => seen.observe(v));
  }

  const files = document.getElementById('files');
  if (files) {
    const its = /Windows/.test(navigator.userAgent) ? 'windows' : /Mac OS X/.test(navigator.userAgent) && !/iPhone|iPad/.test(navigator.userAgent) ? 'mac'
      : /Linux/.test(navigator.userAgent) && !/Android/.test(navigator.userAgent) ? 'linux' : '';
    for (const row of files.querySelectorAll('tr[data-os]')) if (row.dataset.os === its) row.style.background = 'var(--select)';
  }

  const find = document.getElementById('find'), found = document.getElementById('found');
  if (find) {
    const plain = s => s.normalize('NFD').replace(/[\u0300-\u036f]/g, '').toLowerCase();
    let index = null;
    const look = async () => {
      const words = plain(find.value).split(/\s+/).filter(Boolean);
      document.getElementById('chapters').hidden = words.length > 0;
      if (!words.length) { found.replaceChildren(); return; }
      index ??= fetch(find.dataset.index).then(r => r.json()).then(all => all.map(x => ({ ...x, p: plain(x.x), h: plain(x.t) })));
      const its = (await index).map(x => ({ x, n: words.every(w => x.h.includes(w) || x.p.includes(w)) ? words.reduce((n, w) => n + 20 * x.h.includes(w) + Math.min(5, x.p.split(w).length - 1), 1) : 0 }))
        .filter(o => o.n).sort((a, b) => b.n - a.n).slice(0, 20);
      found.replaceChildren(...its.map(({ x }) => {
        const li = document.createElement('li'), a = document.createElement('a'), small = document.createElement('small');
        const at = Math.max(0, x.p.indexOf(words.find(w => x.p.includes(w)) ?? '') - 60);
        a.href = x.u; a.append(x.t);
        small.textContent = `${x.c}${x.c ? ' · ' : ''}${at ? '… ' : ''}${x.x.slice(at, at + 170)} …`;
        a.append(small); li.append(a);
        return li;
      }));
      if (!its.length) { const li = document.createElement('li'); li.textContent = 'Nothing in the manual has all of these words.'; found.append(li); }
    };
    find.addEventListener('input', () => look().catch(() => { found.textContent = "The search couldn't be loaded. The chapters are below."; document.getElementById('chapters').hidden = false; }));
  }
}
