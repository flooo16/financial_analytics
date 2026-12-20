// Kleine Laufzeit für das Dashboard: lädt /api/data, verwaltet Filter (in der URL)
// und zeichnet alle registrierten Elemente (data-draw="…") neu, wenn sich etwas ändert.
// Gleiche Schnittstelle wie im Artefakt: dash.data, dash.draw, dash.onData, dash.params …
window.dash = (() => {
  const DEFAULTS = {
    tab: 'uebersicht', wmass: 'pct', ansicht: 'verm', zeitraum: 'Max', bm: 'MSCIWORLD', dim: 'Klasse',
    kzeit: 'Max', ezeit: 'Max', klasse: 'Alle', pfilter: 'Alle', pos: '-',
  };
  const draws = new Map();
  const listeners = [];
  let data = null;
  let status = 'loading';
  let message = '';

  const fromHash = () => Object.fromEntries(new URLSearchParams(location.hash.slice(1)));
  let params = { ...DEFAULTS, ...fromHash() };
  const toHash = () => {
    const diff = Object.entries(params).filter(([k, v]) => DEFAULTS[k] !== v);
    const url = diff.length ? '#' + new URLSearchParams(diff) : location.pathname + location.search;
    history.replaceState(null, '', url);
  };

  const runDraw = (name) => {
    const fn = draws.get(name);
    if (!fn) return;
    document.querySelectorAll(`[data-draw="${name}"]`).forEach((el) => {
      try { fn(el); } catch (e) { console.error(`Zeichnen von "${name}" fehlgeschlagen`, e); }
    });
  };
  // Zuerst die Listener (sie schalten Tabs sichtbar), dann zeichnen: Diagramme
  // brauchen die Breite ihres Containers, und ein verborgener Tab hat keine.
  const renderAll = () => {
    listeners.forEach((fn) => { try { fn(); } catch (e) { console.error(e); } });
    draws.forEach((_, name) => runDraw(name));
  };

  const showStatus = () => {
    const el = document.getElementById('status');
    if (!el) return;
    el.hidden = status !== 'error';
    el.textContent = status === 'error' ? message : '';
  };

  // Alle POLL_MS neu laden, solange die Seite sichtbar ist; der Server holt höchstens
  // einmal pro Minute neue Kurse. Gezeichnet wird nur, wenn sich die Daten geändert haben.
  const POLL_MS = 60_000;
  let lastText = '';
  let pollT;

  async function load() {
    clearTimeout(pollT);
    try {
      const res = await fetch('/api/data', { cache: 'no-store' });
      const text = await res.text();
      let body = {};
      try { body = JSON.parse(text); } catch { /* keine JSON-Antwort */ }
      if (!res.ok) throw new Error(body.detail || `Server antwortet mit ${res.status}`);
      const changed = text !== lastText || status !== 'ok';
      lastText = text;
      data = body;
      status = 'ok';
      message = '';
      if (changed) { showStatus(); renderAll(); }
    } catch (e) {
      if (status === 'ok') {
        // Daten sind schon da: stehen lassen und nur den Hinweis zeigen
        console.warn('Aktualisierung fehlgeschlagen', e);
      } else {
        status = 'error';
        message = 'Daten konnten nicht geladen werden: ' + e.message;
        showStatus();
        renderAll();
      }
    }
    pollT = setTimeout(() => { if (document.visibilityState === 'visible') load(); else pollT = null; }, POLL_MS);
  }
  document.addEventListener('visibilitychange', () => {
    if (document.visibilityState === 'visible' && !pollT) load();
  });

  let lastW = window.innerWidth;
  let resizeT;
  window.addEventListener('resize', () => {
    clearTimeout(resizeT);
    resizeT = setTimeout(() => { if (window.innerWidth !== lastW) { lastW = window.innerWidth; renderAll(); } }, 120);
  });
  // Hell/dunkel umgeschaltet: mit den Farben des neuen Modus neu zeichnen
  window.matchMedia('(prefers-color-scheme: dark)').addEventListener('change', () => renderAll());
  window.addEventListener('hashchange', () => { params = { ...DEFAULTS, ...fromHash() }; renderAll(); });

  return {
    load,
    data(id) {
      if (status !== 'ok') return { status, data: [], message };
      if (!(id in data)) return { status: 'missing', data: [], message: `Datensatz ${id} fehlt` };
      return { status: 'ok', data: data[id], message: '' };
    },
    draw(name, fn) {
      if (fn) draws.set(name, fn);
      runDraw(name);
    },
    onData(fn) { listeners.push(fn); fn(); },
    params: () => ({ ...params }),
    setParams(p) { params = { ...params, ...p }; toHash(); renderAll(); },
    resetParams() { params = { ...DEFAULTS }; toHash(); renderAll(); },
    setLink() {},
    // Diagrammfarben aus den CSS-Variablen --series-1 … --series-8 (je Modus eigene Stufen)
    get colors() {
      const cs = getComputedStyle(document.documentElement);
      return [1, 2, 3, 4, 5, 6, 7, 8].map((i) => cs.getPropertyValue('--series-' + i).trim());
    },
  };
})();
