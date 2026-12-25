// A few lines to click on the first page, as the program's reader shows them, with a card in the corner for a word that's kept.
// What it knows comes from the program: assets/lines.json (maintenance/make_site_lines.py).
{
  const box = document.getElementById('reader'), its = JSON.parse(document.getElementById('lines').textContent);
  const LEVELS = ['Not in your cards', 'New / learning', 'Young', 'Growing', 'Known'];
  const RATING = [['#E5484D', '#C0262B'], ['#E9634A', '#BE3F1C'], ['#EE7D45', '#B04A0C'], ['#F2A33C', '#985400'], ['#E9B93A', '#846000'],
    ['#CFC43E', '#6C6800'], ['#A3C74A', '#4E6E00'], ['#74BF58', '#36741D'], ['#4CB567', '#1E783A'], ['#30A46C', '#0D7350']];
  let text = its.texts[0], chosen = [1, 0], scanned = true, pop = null;

  const el = (tag, cls = '', content = '') => { const e = document.createElement(tag); if (cls) e.className = cls; if (content) e.textContent = content; return e; };
  const press = (label, on, cls, does) => { const b = el('button', cls, label); b.type = 'button'; if (on !== null) b.setAttribute('aria-pressed', on); b.onclick = does; return b; };

  function draw() {
    const head = el('div', 'r-head');
    const title = el('span', 'r-title', text.title_own === text.title ? text.title : `${text.title_own} (${text.title})`), who = el('span', 'r-author', text.author);
    title.lang = text.lang; head.append(title, who, el('span', 'grow'));
    for (const t of its.texts) head.append(press({ iliad: 'Homer', john: 'John', aeneid: 'Vergil' }[t.id], t === text, 'chip', () => { text = t; chosen = { iliad: [1, 0], john: [0, 1], aeneid: [0, 3] }[t.id]; draw(); }));
    if (text.lines.some(l => l.feet.length)) head.append(press(scanned ? 'Scansion: on' : 'Scansion: off', null, 'chip', () => { scanned = !scanned; draw(); }));

    const words = text.lines.flatMap(l => l.words), legend = el('div', 'legend'), heads = new Map(words.filter(w => w.level !== null).map(w => [w.lemma, w.level]));
    LEVELS.forEach((name, n) => legend.append(el('span', `l${n}`, `${name}  ${[...heads.values()].filter(x => x === n).length}`)));

    const page = el('div', `r-text${scanned ? ' scanned' : ''}`);
    text.lines.forEach((line, i) => {
      const row = el('div', 'verse'), t = el('div', 't');
      let at = 0;
      t.lang = text.lang;
      line.words.forEach((w, k) => {
        const [from, to] = w.at, on = i === chosen[0] && k === chosen[1];
        t.append(line.text.slice(at, from));
        const b = press(line.text.slice(from, to), on, `word ${w.level === null ? 'name' : `w${w.level}`}`, () => { chosen = [i, k]; draw(); page2().querySelector('[aria-pressed=true]')?.focus({ preventScroll: true }); });
        t.append(b); at = to;
      });
      t.append(line.text.slice(at)); row.append(el('span', 'n', line.cite), t); page.append(row);
    });

    const body = el('div', 'r-body'); body.append(page, panel());
    box.replaceChildren(head, legend, body, el('div', 'r-foot', 'Click a word for its meaning, form and dictionary entry'));
    feet();
  }
  const page2 = () => box.querySelector('.r-text');

  function panel() {
    const w = text.lines[chosen[0]].words[chosen[1]], line = text.lines[chosen[0]], p = el('div', 'r-panel'), form = el('div', 'p-form', line.text.slice(...w.at));
    p.setAttribute('aria-live', 'polite'); form.lang = text.lang; p.append(form);
    if (w.lemma !== form.textContent) { const from = el('div', 'p-from', 'from '), b = el('span', '', w.lemma); b.lang = text.lang; from.append(b); p.append(from); }
    p.append(el('div', 'p-parse', w.parse), el('p', 'p-gloss', w.gloss));
    if (w.level !== null) {
      const s = el('p', 'p-status', w.level ? { 1: 'New: you’re learning it', 2: 'Young: back within a week', 3: 'Growing: back in one to three weeks', 4: 'Known' }[w.level] : `${w.lemma}: not in your cards yet.`);
      s.style.setProperty('--c', w.level < 4 ? `var(--l${w.level})` : 'var(--text)'); p.append(s);
      if (!w.level) p.append(press('Add to cards', null, 'primary', () => { setLevel(w.lemma, 1); draw(); card(w); }));
    }
    if (w.entry) { const e = el('div', 'p-entry', w.entry); e.lang = 'en'; p.append(el('div', 'p-tab', text.lang === 'la' ? 'Lewis' : 'Middle Liddell'), e); }
    return p;
  }
  const setLevel = (lemma, n) => text.lines.forEach(l => l.words.forEach(w => { if (w.lemma === lemma) w.level = n; }));

  // the metre: a band over each foot, violet for a dactyl and teal for a spondee
  function feet() {
    box.querySelectorAll('.foot').forEach(f => f.remove());
    if (!scanned) return;
    box.querySelectorAll('.verse .t').forEach((t, i) => {
      const line = text.lines[i], where = t.getBoundingClientRect();
      if (!line.feet.length) return;
      const place = at => { const walk = document.createTreeWalker(t, NodeFilter.SHOW_TEXT); for (let n; (n = walk.nextNode());) { if (at <= n.length) return [n, at]; at -= n.length; } };
      const spots = line.feet.map(([a, b]) => { const r = document.createRange(); r.setStart(...place(a + (line.text[a] === ' '))); r.setEnd(...place(b)); return r.getBoundingClientRect(); });
      if (t.clientHeight > 1.7 * parseFloat(getComputedStyle(t).lineHeight)) return;       // (a line that didn't fit in one)
      line.feet.forEach(([, , marks], k) => {
        const left = spots[k].left - where.left, right = (k + 1 < spots.length ? spots[k + 1].left - 5 : spots[k].right) - where.left, f = el('span', `foot ${marks.length === 3 ? 'd' : 's'}`);
        f.style.left = `${left}px`; f.style.width = `${Math.max(8, right - left)}px`; f.setAttribute('aria-hidden', 'true');
        f.append(...[...marks].map(m => el('span', '', m))); t.append(f);
      });
    });
  }

  // the card in the corner
  function card(w) {
    pop?.remove();
    const p = pop = el('div', 'pop'), h = el('div', 'h'), front = el('div', 'f', w.lemma), lang = text.lang, close = press('✕', null, '', shut);
    p.setAttribute('role', 'dialog'); p.setAttribute('aria-label', 'A flashcard'); close.setAttribute('aria-label', 'Close'); front.lang = lang;
    h.append(el('span', '', `${text.title.toUpperCase()}  ·  1 of 1`), close);
    p.append(h, front, press('Show answer', null, 'primary', turn), el('p', 'hint', 'In the program it comes by itself, while you do something else.'));
    document.body.append(p);
    const leave = e => { if (e.key === 'Escape') shut(); };
    addEventListener('keydown', leave);
    function shut() { p.remove(); removeEventListener('keydown', leave); if (pop === p) pop = null; }
    function turn() {
      const back = el('div', 'b', w.gloss), rate = el('div', 'rate'), bands = el('div', 'bands'), hint = el('p', 'hint', 'How easy was it? Point at a number to see when it comes back.');
      RATING.forEach(([dark, light], i) => {
        const n = i + 1, when = its.back[n], b = press(String(n), null, '', () => {
          if (n > 3) { its.texts.forEach(t => t.lines.forEach(l => l.words.forEach(x => { if (x.lemma === w.lemma) x.level = 2; }))); draw(); }
          rate.remove(); bands.remove();
          hint.textContent = `It would come back in ${when}. The better you remember it, the longer it stays away.`;
          setTimeout(() => p.isConnected && shut(), 6000);
        });
        b.style.setProperty('--r', `light-dark(${light}, ${dark})`); b.setAttribute('aria-label', `${n}: back in ${when}`);
        b.onmouseenter = b.onfocus = () => { hint.textContent = `${n}: back in ${when}`; };
        rate.append(b);
      });
      ['Forgot', 'Hard', 'Good', 'Easy'].forEach(x => bands.append(el('span', '', x)));
      p.replaceChildren(h, front, back, rate, bands, hint);
    }
  }

  draw();
  document.fonts?.ready.then(feet);
  new ResizeObserver(feet).observe(box);
}
