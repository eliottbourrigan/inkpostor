// inkpostor — boîtes de dialogue, horloge, PWA, et la partie : canevas pixelisé + WebSocket.
(() => {
  const $ = (s, el = document) => el.querySelector(s);
  const $$ = (s, el = document) => [...el.querySelectorAll(s)];

  // --- boîtes de dialogue -------------------------------------------------
  const open = (id) => { const d = document.getElementById(id); if (d) d.hidden = false; };
  window.toast = (msg) => { $('#toast [data-msg]').textContent = msg; open('toast'); };
  document.addEventListener('click', (e) => {
    const close = e.target.closest('[data-close]');
    if (close) close.closest('[data-dialog]').hidden = true;
    const opener = e.target.closest('[data-open]');
    if (opener) open(opener.dataset.open);
    // menus (Démarrer, Fichier…) : un seul ouvert, refermé dès qu'on choisit ou clique ailleurs
    const menu = e.target.closest('details.menu');
    $$('details.menu[open]').forEach((d) => { if (d !== menu || !e.target.closest('summary')) d.open = false; });
  });
  document.addEventListener('keydown', (e) => {
    const bsod = $('#bsod:not([hidden])');
    if (bsod) bsod.hidden = true;
    else if (e.key === 'Escape') $$('[data-dialog]').forEach((d) => { d.hidden = true; });
  });
  document.addEventListener('htmx:responseError', (e) => toast(e.detail.xhr.responseText || 'Erreur inattendue.'));
  document.addEventListener('htmx:sendError', () => toast('Connexion perdue. Réessaie.'));

  // --- barre des tâches : horloge, installation ---------------------------
  const clock = $('#clock');
  const tick = () => { clock.textContent = new Date().toLocaleTimeString('fr-FR', { hour: '2-digit', minute: '2-digit' }); };
  tick(); setInterval(tick, 10000);

  if ('serviceWorker' in navigator) navigator.serviceWorker.register('/sw.js');
  let installEvent = null;
  window.addEventListener('beforeinstallprompt', (e) => { e.preventDefault(); installEvent = e; $('#install').hidden = false; });
  $('#install').addEventListener('click', () => { installEvent?.prompt(); $('#install').hidden = true; });
  const standalone = matchMedia('(display-mode: standalone)').matches || navigator.standalone;
  if (/iPhone|iPad|iPod/.test(navigator.userAgent) && !standalone) $('#install-ios').hidden = false;

  // --- la partie ------------------------------------------------------------
  const root = $('#game');
  if (!root) return;
  const { code } = root.dataset;
  const me = +root.dataset.me, myColor = +root.dataset.color, SIZE = +root.dataset.size;
  const panel = $('#panel'), canvas = $('#canvas'), ctx = canvas.getContext('2d');
  const css = getComputedStyle(document.documentElement);
  const colors = [...Array(8)].map((_, i) => css.getPropertyValue(`--color-p${i}`).trim());
  const paper = css.getPropertyValue('--color-white').trim();
  const calm = matchMedia('(prefers-reduced-motion: reduce)').matches;

  let strokes = [], hidden = new Set(), gen = 0, myTurn = false, phase = '', lastHtml = null;

  // Crayon de Paint : segments de Bresenham, 1 pixel, sans anticrénelage.
  const line = ([x0, y0], [x1, y1]) => {
    const dx = Math.abs(x1 - x0), dy = -Math.abs(y1 - y0), sx = x0 < x1 ? 1 : -1, sy = y0 < y1 ? 1 : -1;
    for (let err = dx + dy; ;) {
      ctx.fillRect(x0, y0, 1, 1);
      if (x0 === x1 && y0 === y1) return;
      const e2 = 2 * err;
      if (e2 >= dy) { err += dy; x0 += sx; }
      if (e2 <= dx) { err += dx; y0 += sy; }
    }
  };
  const drawPts = (pts, c, from = 0, to = pts.length) => {
    ctx.fillStyle = colors[c];
    for (let i = from; i < to; i++) line(pts[Math.max(i - 1, 0)], pts[i]);
  };
  const redraw = () => {
    ctx.fillStyle = paper; ctx.fillRect(0, 0, SIZE, SIZE);
    for (const s of strokes) if (!hidden.has(s.p)) drawPts(s.pts, s.c);
  };
  redraw();

  // Les traits des autres se tracent sous nos yeux, l'un après l'autre.
  let queue = Promise.resolve();
  const animate = (s) => {
    const g = gen;
    queue = queue.then(() => new Promise((done) => {
      const dur = Math.min(1500, 200 + s.pts.length * 10), t0 = performance.now();
      let i = 0;
      const step = (t) => {
        if (g !== gen) return done();
        const j = Math.min(s.pts.length, Math.max(1, Math.ceil((t - t0) / dur * s.pts.length)));
        drawPts(s.pts, s.c, i, j); i = j;
        if (i < s.pts.length) requestAnimationFrame(step); else done();
      };
      requestAnimationFrame(step);
    }));
  };

  // Mon trait : un seul, du doigt posé au doigt levé.
  let cur = null;
  const pos = (e) => {
    const r = canvas.getBoundingClientRect(), k = (v, a, b) => Math.min(SIZE - 1, Math.max(0, Math.floor((v - a) / b * SIZE)));
    return [k(e.clientX, r.left, r.width), k(e.clientY, r.top, r.height)];
  };
  canvas.addEventListener('pointerdown', (e) => {
    if (!myTurn || cur) return;
    canvas.setPointerCapture(e.pointerId);
    cur = [pos(e)];
    drawPts(cur, myColor);
  });
  canvas.addEventListener('pointermove', (e) => {
    if (!cur) return;
    for (const ev of e.getCoalescedEvents?.() || [e]) {
      const p = pos(ev), q = cur.at(-1);
      if (p[0] !== q[0] || p[1] !== q[1]) { cur.push(p); ctx.fillStyle = colors[myColor]; line(q, p); }
    }
  });
  const finish = async () => {
    if (!cur) return;
    const points = cur.slice(0, 2000);
    cur = null; myTurn = false; canvas.classList.remove('cursor-crosshair');
    const r = await fetch(`/g/${code}/stroke`, {
      method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ points }),
    }).catch(() => null);
    if (!r || !r.ok) { toast(r ? await r.text() : 'Connexion perdue : trait non envoyé.'); redraw(); sync(); }
  };
  canvas.addEventListener('pointerup', finish);
  canvas.addEventListener('pointercancel', finish);

  // Après chaque nouvel état : canevas replacé, tour, mot, suspense, écran bleu.
  const sync = () => {
    const view = panel.firstElementChild, d = view.dataset;
    const slot = $('[data-canvas]', view);
    if (slot) { slot.append(canvas); canvas.hidden = false; }
    const was = myTurn;
    myTurn = d.myturn === '1';
    canvas.classList.toggle('cursor-crosshair', myTurn);
    if (myTurn && !was) navigator.vibrate?.(120);
    document.title = (myTurn ? '✎ À toi ! — ' : '') + `${code} — inkpostor`;
    if (d.phase === 'draw' && !sessionStorage[`word-${code}-${d.round}`]) {
      sessionStorage[`word-${code}-${d.round}`] = 1;
      open('word');
    }
    if (d.phase !== phase && d.phase === 'lobby') { hidden.clear(); minimized.clear(); }
    phase = d.phase;
    $$('[data-layer]', view).forEach((b) => b.setAttribute('aria-pressed', !hidden.has(+b.dataset.layer)));
    tasks();
    const sus = $('[data-suspense]', view);
    if (sus) {
      const key = `sus-${sus.dataset.suspense}`;
      if (waiting === key) suspend(sus, true);
      else if (sessionStorage[key] || calm) reveal(key);
      else { sessionStorage[key] = 1; waiting = key; suspend(sus, true); setTimeout(() => { waiting = null; reveal(key); }, 2400); }
    }
  };

  // Suspense du dépouillement, puis verdict (et écran bleu si l'imposteur gagne, une seule fois).
  let waiting = null;
  const suspend = (sus, on) => { $('[data-wait]', sus).hidden = !on; $('[data-verdict]', sus).hidden = on; };
  const reveal = (key) => {
    const sus = $('[data-suspense]', panel);
    if (!sus || `sus-${sus.dataset.suspense}` !== key) return;
    suspend(sus, false);
    const bsod = $('#bsod', panel);
    if (bsod && !sessionStorage[`bsod-${key}`]) { sessionStorage[`bsod-${key}`] = 1; bsod.hidden = false; }
  };

  const swap = (html) => {
    const opened = $$('[data-dialog]:not([hidden])', panel).map((d) => d.id);
    panel.innerHTML = html;
    opened.forEach(open);
    htmx.process(panel);
    sync();
  };

  // Boîtes réduites dans la barre des tâches (pour voir tout le dessin) ; un clic les rouvre.
  const minimized = new Set(), taskbar = $('#tasks');
  const tasks = () => {
    $$('[data-task]', taskbar).forEach((b) => b.remove());
    for (const id of minimized) {
      const win = document.getElementById(id);
      if (!win) { minimized.delete(id); continue; }
      win.hidden = true;
      const b = document.createElement('button');
      b.type = 'button'; b.className = 'btn min-h-10 px-2 min-w-0 justify-start'; b.dataset.task = id;
      b.append(Object.assign(document.createElement('span'), { className: 'truncate', textContent: win.dataset.title }));
      taskbar.append(b);
    }
  };
  document.addEventListener('click', (e) => {
    const min = e.target.closest('[data-min]'), task = e.target.closest('[data-task]');
    if (min) minimized.add(min.closest('section').id);
    if (task) { minimized.delete(task.dataset.task); document.getElementById(task.dataset.task).hidden = false; }
    if (min || task) tasks();
  });

  // Partage du code, calques, enregistrement du dessin.
  panel.addEventListener('click', async (e) => {
    const layer = e.target.closest('[data-layer]');
    if (layer || e.target.closest('[data-layers]')) {
      const id = layer && +layer.dataset.layer;
      if (!layer) hidden.clear(); else if (hidden.has(id)) hidden.delete(id); else hidden.add(id);
      $$('[data-layer]', panel).forEach((b) => b.setAttribute('aria-pressed', !hidden.has(+b.dataset.layer)));
      gen++; redraw();
    }
    const share = e.target.closest('[data-share]');
    if (share) {
      const url = `${location.origin}/g/${code}`;
      if (navigator.share) navigator.share({ title: 'inkpostor', text: `Rejoins ma partie inkpostor : ${code}`, url }).catch(() => {});
      else { await navigator.clipboard?.writeText(url); share.textContent = 'Copié !'; }
    }
    if (e.target.closest('[data-save]')) {
      const big = document.createElement('canvas');
      big.width = big.height = SIZE * 4;
      const b = big.getContext('2d');
      b.imageSmoothingEnabled = false;
      b.drawImage(canvas, 0, 0, big.width, big.height);
      const a = document.createElement('a');
      a.download = `inkpostor-${code}.png`; a.href = big.toDataURL('image/png'); a.click();
    }
  });

  // Temps réel : le serveur pousse l'état dès qu'il change ; reconnexion automatique.
  const connect = () => {
    const ws = new WebSocket(`${location.protocol === 'https:' ? 'wss' : 'ws'}://${location.host}/g/${code}/ws`);
    ws.onmessage = (e) => {
      const m = JSON.parse(e.data);
      if (m.reset) { strokes = []; gen++; redraw(); }
      for (const s of m.strokes) {
        strokes.push(s);
        if (hidden.has(s.p)) continue;
        if (m.reset || s.p === me || calm) drawPts(s.pts, s.c); else animate(s);
      }
      if (m.html !== lastHtml) { lastHtml = m.html; swap(m.html); }
    };
    ws.onclose = (e) => {
      if (e.code === 4404) location.reload();
      else if (e.code === 4403) location.href = '/';
      else setTimeout(connect, 1000);
    };
  };
  sync();
  connect();
})();
