// Kleine Laufzeit für das Dashboard: lädt /api/data, verwaltet Filter (in der URL)
// und zeichnet alle registrierten Elemente (data-draw="…") neu, wenn sich etwas ändert.
// Gleiche Schnittstelle wie im Artefakt: dash.data, dash.draw, dash.onData, dash.params …
window.dash = (() => {
  const DEFAULTS = {
    tab: 'uebersicht', ansicht: 'verm', zeitraum: 'Max', bm: 'MSCIWORLD', dim: 'Klasse',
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

  async function load() {
    try {
      const res = await fetch('/api/data', { cache: 'no-store' });
      const body = await res.json().catch(() => ({}));
      if (!res.ok) throw new Error(body.detail || `Server antwortet mit ${res.status}`);
      data = body;
      status = 'ok';
      message = '';
    } catch (e) {
      status = 'error';
      message = 'Daten konnten nicht geladen werden: ' + e.message;
    }
    showStatus();
    renderAll();
  }

  let lastW = window.innerWidth;
  let resizeT;
  window.addEventListener('resize', () => {
    clearTimeout(resizeT);
    resizeT = setTimeout(() => { if (window.innerWidth !== lastW) { lastW = window.innerWidth; renderAll(); } }, 120);
  });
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
    colors: ['#3a6fd8', '#e07b39', '#2e9d78', '#cf4a5f', '#8b62d0', '#c49a1c', '#3fa1c4', '#9a6a4d', '#d466ad', '#6b7a8f', '#7fb33d'],
  };
})();
