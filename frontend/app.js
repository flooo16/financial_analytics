// Zeichnen der drei Tabs: Diagramme, Kacheln, Tabellen (aus dem Artefakt übernommen)
(() => {
  const root = document.getElementById('app');
  const mk = (o) => new Intl.NumberFormat('de-AT', o);
  const eurF = mk({ style: 'currency', currency: 'EUR' });
  const eur0 = mk({ style: 'currency', currency: 'EUR', maximumFractionDigits: 0 });
  const seur = mk({ style: 'currency', currency: 'EUR', signDisplay: 'exceptZero' });
  const pct = mk({ style: 'percent', minimumFractionDigits: 1, maximumFractionDigits: 1, signDisplay: 'exceptZero' });
  const pct0 = mk({ style: 'percent', minimumFractionDigits: 1, maximumFractionDigits: 1 });
  const numF = (d) => mk({ maximumFractionDigits: d, minimumFractionDigits: 0 });
  const dfmt = (s) => { const [y, m, d] = String(s).split('-'); return d ? `${d}.${m}.${y}` : s; };
  const mfmt = (s) => new Date(s + '-01T00:00:00Z').toLocaleDateString('de-AT', { month: 'short', year: '2-digit', timeZone: 'UTC' });
  const sign = (el, v) => { el.classList.toggle('pos', v > 0); el.classList.toggle('neg', v < 0); };
  const BAD = ['error', 'missing', 'declined', 'connect'];
  const TABS = ['uebersicht', 'investments', 'woche', 'dividenden', 'ertraege'];
  const KFMT = { invested: eurF, kursgewinn: seur, realized: seur, dividends: eurF, interest: eurF, taxfees: eurF, taxes: eurF, fees: eurF, irr: pct, twr: pct, infl: pct, irr_real: pct, twr_real: pct };
  const SIGNED = ['kursgewinn', 'realized', 'irr', 'twr', 'irr_real', 'twr_real'];

  // Steuerung
  root.addEventListener('click', (e) => {
    const b = e.target.closest('button[data-param]');
    if (b) {
      // Neuer Bereich: oben anfangen statt mitten auf der Seite
      if (b.dataset.param === 'tab' && b.dataset.val !== dash.params().tab) window.scrollTo({ top: 0 });
      dash.setParams({ [b.dataset.param]: b.dataset.val });
      return;
    }
    if (e.target.closest('[data-close]')) { dash.setParams({ pos: '-' }); return; }
    const s = e.target.closest('button[data-sort]');
    if (s) { const k = s.dataset.sort; sortSt = { k, dir: sortSt.k === k ? -sortSt.dir : (k === 'name' ? 1 : -1) }; dash.draw('postab'); return; }
    const tr = e.target.closest('tr.cp-click');
    if (tr) { dash.setParams({ pos: tr.dataset.key, tab: 'investments' }); setTimeout(() => { const d = document.getElementById('pos-detail'); if (d && !d.hidden) d.scrollIntoView({ block: 'start' }); }, 150); }
  });
  root.querySelectorAll('select[data-param]').forEach((sel) => sel.addEventListener('change', () => dash.setParams({ [sel.dataset.param]: sel.value })));
  let sortSt = { k: 'value', dir: -1 };

  const fail = (el) => { el.classList.remove('dash-skeleton'); el.replaceChildren(); const f = document.createElement('div'); f.className = 'cp-fail'; f.textContent = 'Failed to load'; el.append(f); };
  // Zeichnen: wartet auf alle Quellen, zeigt sonst Platzhalter oder Fehler
  const draw = (name, ids, build, isValue) => dash.draw(name, (el) => {
    const ds = ids.map((i) => dash.data(i));
    if (ds.every((d) => d.status === 'ok')) { el.classList.remove('dash-skeleton'); build(el, ...ds.map((d) => d.data)); return; }
    if (ds.some((d) => BAD.includes(d.status))) { if (isValue) { el.classList.remove('dash-skeleton'); el.textContent = '—'; } else fail(el); return; }
    if (isValue) el.textContent = '—'; else el.replaceChildren();
  });
  const put = (el, text, v) => { el.textContent = text; if (v !== undefined) sign(el, v); };
  const mark = (el, field, where) => { el.setAttribute('data-field', field); if (where) el.setAttribute('data-where', where); };

  const tip = (box) => { const t = document.createElement('div'); t.className = 'cp-tip'; t.hidden = true; box.append(t); return t; };
  const placeTip = (box, t, x, y) => {
    t.hidden = false;
    const w = t.offsetWidth, h = t.offsetHeight, W = box.clientWidth;
    let left = x + 12; if (left + w > W) left = x - w - 12; if (left < 0) left = 0;
    t.style.left = left + 'px'; t.style.top = Math.max(0, y - h - 8) + 'px';
  };
  const tipRows = (t, head, rows) => {
    t.replaceChildren();
    const d = document.createElement('div'); d.className = 'd'; d.textContent = head; t.append(d);
    rows.forEach(([color, name, val]) => {
      const r = document.createElement('div'); r.className = 'r';
      const i = document.createElement('i'); i.style.background = color;
      const s = document.createElement('span'); s.textContent = name;
      const b = document.createElement('b'); b.textContent = val;
      r.append(i, s, b); t.append(r);
    });
  };
  const legend = (box, items) => {
    const el = document.createElement('div'); el.className = 'cp-legend';
    items.forEach(([color, name, style]) => {
      const s = document.createElement('span'); const i = document.createElement('i');
      if (style === 'dash') { i.className = 'dash'; i.style.borderColor = color; } else { if (style === 'dot') i.className = 'dot'; i.style.background = color; }
      s.append(i, document.createTextNode(name)); el.append(s);
    });
    box.append(el);
  };
  const measure = (svg, texts) => {
    const t = svg.append('text').attr('font-size', 12).attr('opacity', 0);
    let m = 0; texts.forEach((s) => { t.text(s); m = Math.max(m, t.node().getComputedTextLength()); });
    t.remove(); return m;
  };

  // Liniendiagramm über Wochen; marks: optionale Punkte {week, color, label}
  function lineChart(box, rows, series, yfmt, opts = {}) {
    const W = Math.max(280, box.clientWidth), H = opts.height || 280;
    const svg = d3.select(box).append('svg').attr('width', '100%').attr('viewBox', `0 0 ${W} ${H}`).attr('height', H);
    const xs = rows.map((r) => new Date(r.week + 'T00:00:00Z'));
    const all = series.flatMap((s) => rows.map((r) => s.get(r))).filter((v) => v != null && isFinite(v)).concat(opts.ref != null ? [opts.ref] : []);
    let [lo, hi] = d3.extent(all); if (opts.zero) { lo = Math.min(lo, 0); hi = Math.max(hi, 0); }
    const pad = (hi - lo) * 0.08 || 1;
    const y = d3.scaleLinear([opts.floor0 ? Math.max(0, lo - pad) : lo - pad, hi + pad], [H - 24, 8]).nice(5);
    const ticks = y.ticks(5);
    const ml = Math.ceil(measure(svg, ticks.map(yfmt))) + 10;
    const x = d3.scaleUtc(d3.extent(xs), [ml, W - 8]);
    svg.append('g').selectAll('line').data(ticks).join('line').attr('x1', ml).attr('x2', W - 8).attr('y1', (d) => y(d)).attr('y2', (d) => y(d)).attr('stroke', 'var(--grid)');
    if (opts.zero) svg.append('line').attr('x1', ml).attr('x2', W - 8).attr('y1', y(0)).attr('y2', y(0)).attr('stroke', 'var(--reference)');
    svg.append('g').selectAll('text').data(ticks).join('text').attr('x', ml - 8).attr('y', (d) => y(d)).attr('dy', '0.32em').attr('text-anchor', 'end').attr('font-size', 12).attr('fill', 'var(--ink-3)').text(yfmt);
    const span = (xs[xs.length - 1] - xs[0]) / 864e5;
    const xt = x.ticks(Math.max(2, Math.min(6, Math.floor((W - ml) / 90))));
    const xf = span > 200 ? (d) => d.toLocaleDateString('de-AT', { month: 'short', year: '2-digit', timeZone: 'UTC' }) : (d) => d.toLocaleDateString('de-AT', { day: 'numeric', month: 'short', timeZone: 'UTC' });
    svg.append('g').selectAll('text').data(xt).join('text').attr('x', (d) => x(d)).attr('y', H - 4).attr('text-anchor', 'middle').attr('font-size', 12).attr('fill', 'var(--ink-3)').text(xf);
    if (opts.ref != null) svg.append('line').attr('x1', ml).attr('x2', W - 8).attr('y1', y(opts.ref)).attr('y2', y(opts.ref)).attr('stroke', 'var(--reference)').attr('stroke-dasharray', '5 4');
    series.forEach((s, si) => {
      const ok = (r) => s.get(r) != null && isFinite(s.get(r));
      if (s.area) {
        const gid = 'cpg-' + box.id + si;
        const g = svg.append('defs').append('linearGradient').attr('id', gid).attr('x1', 0).attr('x2', 0).attr('y1', 0).attr('y2', 1);
        [[0, .26], [.25, .16], [.5, .08], [.75, .03], [1, 0]].forEach(([o, a]) => g.append('stop').attr('offset', o).attr('style', `stop-color:${s.color};stop-opacity:${a}`));
        svg.append('path').attr('fill', `url(#${gid})`).attr('d', d3.area().defined((r) => ok(r)).x((r, i) => x(xs[i])).y0(y.range()[0]).y1((r) => y(s.get(r)))(rows));
      }
      const line = (s.step ? d3.line().curve(d3.curveStepAfter) : d3.line()).defined((r) => ok(r)).x((r, i) => x(xs[i])).y((r) => y(s.get(r)));
      const p = svg.append('path').attr('fill', 'none').attr('stroke', s.color).attr('stroke-width', s.width || 2).attr('stroke-linecap', 'round').attr('stroke-linejoin', 'round').attr('d', line(rows));
      if (s.dashed) p.attr('stroke-dasharray', '5 4');
      const li = rows.length - 1;
      if (ok(rows[li])) svg.append('circle').attr('cx', x(xs[li])).attr('cy', y(s.get(rows[li]))).attr('r', 4).attr('fill', s.color).attr('stroke', 'var(--surface)').attr('stroke-width', 2);
    });
    (opts.marks || []).forEach((m) => {
      const t = new Date(m.week + 'T00:00:00Z');
      if (t < xs[0] || t > xs[xs.length - 1]) return;
      const i = d3.bisector((d) => d).center(xs, t);
      svg.append('circle').attr('cx', x(xs[i])).attr('cy', y(series[0].get(rows[i]))).attr('r', 4.5).attr('fill', m.color).attr('stroke', 'var(--surface)').attr('stroke-width', 2);
    });
    const t = tip(box);
    const off = svg.node().offsetTop;
    const rule = svg.append('line').attr('y1', 8).attr('y2', H - 24).attr('stroke', 'var(--axis)').attr('opacity', 0);
    const hov = svg.append('circle').attr('r', 4.5).attr('fill', series[0].color).attr('stroke', 'var(--surface)').attr('stroke-width', 2).attr('opacity', 0);
    const bis = d3.bisector((d) => d).center;
    svg.append('rect').attr('x', ml).attr('y', 0).attr('width', W - 8 - ml).attr('height', H).attr('fill', 'transparent')
      .on('pointermove', (ev) => {
        const [mx] = d3.pointer(ev); const i = bis(xs, x.invert(mx)); const r = rows[i]; const cx = x(xs[i]);
        rule.attr('x1', cx).attr('x2', cx).attr('opacity', 1);
        const v0 = series[0].get(r); if (v0 != null && isFinite(v0)) hov.attr('cx', cx).attr('cy', y(v0)).attr('opacity', 1); else hov.attr('opacity', 0);
        tipRows(t, r.live ? 'Aktuell (' + dfmt(r.week) + ')' : 'Woche ab ' + dfmt(r.week), series.filter((s) => s.get(r) != null && isFinite(s.get(r))).map((s) => [s.color, s.name, (s.fmt || yfmt)(s.get(r))]));
        const k = box.clientWidth / W;
        placeTip(box, t, cx * k, off + y(series[0].get(r) ?? 0) * k);
      })
      .on('pointerleave', () => { t.hidden = true; rule.attr('opacity', 0); hov.attr('opacity', 0); });
  }

  // Haupt-Diagramm: Vermögen (€) oder Rendite (%), je Anlageklasse
  draw('chart_haupt', ['verlauf', 'zeitraeume', 'wertpapiere'], (box, verlauf, zr, wp) => {
    box.replaceChildren();
    if (box.clientWidth === 0) return;
    const p = dash.params(); const per = p.zeitraum || 'Max';
    const z = zr.find((r) => r.period === per) || zr[zr.length - 1];
    const c = box.dataset.scope === 'inv' ? (p.klasse || 'Alle') : 'Alle';
    const sfx = c === 'Alle' ? '' : '_' + c;
    const bmId = p.bm || 'none';
    const bm = wp.find((w) => w.isin === 'BM_' + bmId);
    const rows = verlauf.filter((r) => r.week >= z.from);
    if (rows.length < 2) return;
    const c0 = dash.colors[0], c1 = dash.colors[1], muted = 'var(--muted-series)';
    if (p.ansicht === 'rend') {
      const b0 = per === 'Max' ? 0 : rows[0]['twr' + sfx];
      const r0 = per === 'Max' ? 0 : (bm ? rows[0]['ret_' + bmId] : 0);
      const ser = [{ name: c === 'Alle' ? 'Depot' : 'Klasse ' + c, color: c0, get: (r) => (1 + r['twr' + sfx]) / (1 + b0) - 1 }];
      if (bm) ser.push({ name: bm.short, color: c1, get: (r) => (1 + r['ret_' + bmId]) / (1 + r0) - 1 });
      legend(box, ser.map((s) => [s.color, s.name]));
      lineChart(box, rows, ser, (v) => pct.format(v), { zero: true });
    } else {
      const gesamt = box.dataset.scope !== 'inv';
      const ser = gesamt
        ? [
          { name: 'Gesamtvermögen', color: c0, get: (r) => r.total, area: true },
          { name: 'Depot', color: dash.colors[2], get: (r) => r.value },
          { name: 'Investiertes Kapital', color: muted, get: (r) => r.invested, step: true, width: 1.5 },
        ]
        : [
          { name: 'Vermögen', color: c0, get: (r) => r['value' + sfx], area: true },
          { name: 'Investiertes Kapital', color: muted, get: (r) => r['invested' + sfx], step: true, width: 1.5 },
        ];
      if (bm && c === 'Alle') ser.push({ name: bm.short + ' mit gleichen Käufen', color: c1, get: (r) => r['sim_' + bmId], dashed: true });
      legend(box, ser.map((s) => [s.color, s.name, s.dashed ? 'dash' : undefined]));
      lineChart(box, rows, ser, (v) => eur0.format(v), { floor0: true });
    }
  });

  // Kopfzeile: Wert, Kursgewinn, Rendite (gesamt oder je Klasse)
  draw('head_wert', ['kennzahlen', 'klassen', 'verlauf'], (el, kz, kl, vl) => {
    const c = el.dataset.scope === 'inv' ? (dash.params().klasse || 'Alle') : 'Alle';
    const last = vl[vl.length - 1];
    put(el, eurF.format(el.dataset.scope !== 'inv' ? last.total : c === 'Alle' ? last.value : last['value_' + c]));
  }, true);
  draw('head_gewinn', ['zeitraeume', 'klassen'], (el, zr, kl) => {
    const p = dash.params(); const per = p.zeitraum || 'Max';
    const c = el.dataset.scope === 'inv' ? (p.klasse || 'Alle') : 'Alle';
    if (c === 'Alle') { const z = zr.find((r) => r.period === per); mark(el, 'kursgewinn', 'period=' + per); el.setAttribute('data-source', 'zeitraeume'); put(el, seur.format(z.kursgewinn), z.kursgewinn); }
    else { const r = kl.find((x) => x.period === per && x.kind === c); mark(el, 'kursgewinn', 'id=' + per + '-' + c); el.setAttribute('data-source', 'klassen'); put(el, seur.format(r.kursgewinn), r.kursgewinn); }
  }, true);
  draw('head_twr', ['zeitraeume', 'klassen'], (el, zr, kl) => {
    const p = dash.params(); const per = p.zeitraum || 'Max';
    const c = el.dataset.scope === 'inv' ? (p.klasse || 'Alle') : 'Alle';
    if (c === 'Alle') { const z = zr.find((r) => r.period === per); mark(el, 'twr', 'period=' + per); el.setAttribute('data-source', 'zeitraeume'); put(el, pct.format(z.twr), z.twr); }
    else { const r = kl.find((x) => x.period === per && x.kind === c); mark(el, 'twr', 'id=' + per + '-' + c); el.setAttribute('data-source', 'klassen'); put(el, pct.format(r.twr), r.twr); }
  }, true);

  // Satz unter dem Titel
  draw('t_since', ['kennzahlen'], (el, k) => put(el, dfmt(k[0].since)), true);
  // Stand der Kurse: mit Live-Kursen der letzte Börsenkurs (Datum und Uhrzeit), sonst das Datum der Wochenzeile
  const LIVE_FRESH_MIN = 20;
  const dtfmt = (iso) => new Date(iso).toLocaleString('de-AT', { weekday: 'short', day: '2-digit', month: '2-digit', year: 'numeric', hour: '2-digit', minute: '2-digit' });
  const tfmt = (iso) => new Date(iso).toLocaleTimeString('de-AT', { hour: '2-digit', minute: '2-digit' });
  draw('t_asof', ['kennzahlen', 'live'], (el, k, lv) => put(el, lv.aktiv && lv.boerse_stand ? dtfmt(lv.boerse_stand) : dfmt(k[0].asof)), true);
  draw('t_live', ['live'], (el, lv) => {
    el.classList.remove('on', 'off', 'warn');
    el.title = lv.fehler || '';
    if (!lv.aktiv) {
      el.textContent = lv.fehler ? 'Live-Kurse nicht verfügbar · Wochenkurse' : 'Wochenkurse';
      if (lv.fehler) el.classList.add('warn');
      return;
    }
    const age = (Date.now() - Date.parse(lv.boerse_stand)) / 60000;
    if (lv.veraltet) { el.textContent = 'Live-Abruf gestört · Stand ' + tfmt(lv.abruf); el.classList.add('warn'); }
    else if (age <= LIVE_FRESH_MIN) { el.textContent = 'live · aktualisiert ' + tfmt(lv.abruf); el.classList.add('on'); }
    else { el.textContent = 'Börse geschlossen · Krypto live'; el.classList.add('off'); }
  }, true);
  draw('t_twr', ['zeitraeume'], (el, zr) => { const z = zr.find((r) => r.period === 'Max'); put(el, pct.format(z.twr)); }, true);

  // Vergleichs-Auswahl
  draw('bmselect', ['wertpapiere'], (sel, wp) => {
    sel.replaceChildren(new Option('Kein Vergleich', 'none'), ...wp.filter((w) => w.role === 'benchmark').map((b) => new Option(b.short, b.isin.replace('BM_', ''))));
    sel.value = dash.params().bm || 'none';
  });

  // Kennzahlen-Kacheln
  draw('kpi', ['kpi_periode'], (el, rows) => {
    const p = dash.params(); const per = (el.dataset.scope === 'e' ? p.ezeit : p.kzeit) || 'Max';
    const k = el.dataset.k; const r = rows.find((x) => x.period === per) || rows[rows.length - 1];
    mark(el, k, 'period=' + r.period);
    const v = r[k];
    put(el, v == null ? '–' : KFMT[k].format(v), SIGNED.includes(k) && v != null ? v : 0);
  }, true);

  // Hinweis unter den Kennzahlen: Stand der Inflationsdaten
  const MONATE = ['Jänner', 'Februar', 'März', 'April', 'Mai', 'Juni', 'Juli', 'August', 'September', 'Oktober', 'November', 'Dezember'];
  draw('infl_note', ['kpi_periode'], (el, rows) => {
    const bis = rows.find((r) => r.infl_bis)?.infl_bis;
    if (!bis) { el.textContent = 'Keine Inflationsdaten vorhanden; sie kommen mit dem nächsten Kurs-Update (update_kurse).'; return; }
    const [y, m] = bis.split('-');
    el.textContent = `Real = inflationsbereinigt mit dem Verbraucherpreisindex für Österreich (HVPI, Eurostat), Daten bis ${MONATE[+m - 1]} ${y}. Für die Zeit danach ist keine Inflation angesetzt.`;
  }, true);

  // Aufteilung: Donut und Tabelle
  draw('donut', ['aufteilung'], (box, rows) => {
    box.replaceChildren();
    if (box.clientWidth === 0) return;
    const dim = dash.params().dim || 'Klasse';
    const d = rows.filter((r) => r.dim === dim);
    const total = d.reduce((s, r) => s + r.value, 0);
    const S = 240, R = 112, r0 = 86;
    const svg = d3.select(box).append('svg').attr('width', '100%').attr('viewBox', `0 0 ${S} ${S}`);
    const g = svg.append('g').attr('transform', `translate(${S / 2},${S / 2})`);
    const arcs = d3.pie().sort(null).value((r) => r.value).padAngle(0.02)(d);
    const arc = d3.arc().innerRadius(r0).outerRadius(R).cornerRadius(4);
    const t = tip(box);
    g.selectAll('path').data(arcs).join('path').attr('d', arc).attr('fill', (a, i) => dash.colors[i % dash.colors.length])
      .on('pointermove', (ev, a) => {
        tipRows(t, a.data.group, [[dash.colors[a.index % dash.colors.length], eurF.format(a.data.value), pct0.format(a.data.share)]]);
        const [mx, my] = d3.pointer(ev, box); placeTip(box, t, mx, my);
      })
      .on('pointerleave', () => { t.hidden = true; });
    g.append('text').attr('text-anchor', 'middle').attr('y', -4).attr('font-size', 12).attr('fill', 'var(--ink-3)').text('Depotwert');
    g.selectAll('text').filter((_, i) => i === 0).attr('font-weight', 500);
    g.append('text').attr('text-anchor', 'middle').attr('y', 20).attr('font-size', 22).attr('font-weight', 600).attr('letter-spacing', '-0.02em').attr('fill', 'var(--ink)').text(eur0.format(total));
  });
  draw('aufteilungtab', ['aufteilung'], (body, rows) => {
    const dim = dash.params().dim || 'Klasse';
    body.replaceChildren(...rows.filter((r) => r.dim === dim).map((r, i) => {
      const tr = document.createElement('tr'); tr.dataset.key = r.id;
      const td = (text) => { const c = document.createElement('td'); c.textContent = text; tr.append(c); return c; };
      const n1 = td(r.group); const sw = document.createElement('span'); sw.className = 'sw'; sw.style.background = dash.colors[i % dash.colors.length]; n1.prepend(sw);
      td(eurF.format(r.value)); td(pct0.format(r.share));
      return tr;
    }));
  });

  // Konten und Holdings
  draw('konto_depot', ['kennzahlen'], (el, k) => put(el, eurF.format(k[0].value)), true);
  draw('konto_cash', ['kennzahlen'], (el, k) => put(el, eurF.format(k[0].cash)), true);
  draw('konto_total', ['verlauf'], (el, v) => put(el, eurF.format(v[v.length - 1].total)), true);
  draw('konto_pos', ['kennzahlen'], (el, k) => put(el, k[0].positions + ' Positionen'), true);
  const holdList = (el, rows) => {
    el.replaceChildren(...rows.map((r) => {
      const li = document.createElement('li');
      const nm = document.createElement('span'); nm.className = 'nm'; nm.textContent = r.name;
      const pr = document.createElement('span'); pr.className = 'sec'; pr.textContent = seur.format(r.change_eur); pr.title = 'Kurs ' + eurF.format(r.price);
      const ch = document.createElement('b'); ch.textContent = pct.format(r.change); sign(ch, r.change);
      const right = document.createElement('span'); right.style.display = 'inline-flex'; right.style.gap = '10px'; right.append(pr, ch);
      li.append(nm, right); return li;
    }));
  };
  draw('top', ['performer'], (el, rows) => holdList(el, rows.slice(0, Math.min(3, Math.floor(rows.length / 2)))));
  draw('flop', ['performer'], (el, rows) => { const k = Math.min(3, Math.floor(rows.length / 2)); holdList(el, rows.slice(rows.length - k).reverse()); });

  // Wochenrückblick: Summe, Anteil im Plus, Basis
  const wsum = (rows) => {
    const d = rows.reduce((a, r) => a + r.change_eur, 0);
    const base = rows.reduce((a, r) => a + r.value - r.change_eur, 0);
    return { d, p: base ? d / base : 0 };
  };
  draw('woche_eur', ['performer'], (el, rows) => { const w = wsum(rows); put(el, seur.format(w.d), w.d); }, true);
  draw('woche_pct', ['performer'], (el, rows) => { const w = wsum(rows); put(el, pct.format(w.p), w.p); }, true);
  draw('woche_plus', ['performer'], (el, rows) => put(el, `${rows.filter((r) => r.change > 0).length} von ${rows.length}`), true);
  draw('woche_basis', ['performer', 'kennzahlen', 'live'], (el, rows, k, lv) => {
    if (!rows.length) { el.textContent = 'Keine offenen Positionen mit Kursen für beide Wochen.'; return; }
    const jetzt = lv.aktiv && lv.boerse_stand ? 'den Live-Kursen von ' + dtfmt(lv.boerse_stand) : 'den Kursen der Woche ab ' + dfmt(k[0].asof);
    el.textContent = `Vergleich von ${jetzt} mit dem Schlusskurs der Woche ab ${dfmt(rows[0].since)}. Stückzahl × Kursdifferenz, ohne Käufe und Verkäufe.`;
  }, true);

  // Wochenrückblick: alle Positionen als Balken um die Nulllinie
  draw('chart_woche', ['performer'], (box, rows0) => {
    box.replaceChildren();
    const W = box.clientWidth; if (!W || !rows0.length) return;
    const eur = dash.params().wmass === 'eur';
    const val = (r) => (eur ? r.change_eur : r.change);
    const fmt = (v) => (eur ? seur.format(v) : pct.format(v));
    const rows = [...rows0].sort((a, b) => val(b) - val(a));
    const BAR = 20, GAP = 12, H = rows.length * (BAR + GAP) + 8;
    const nameW = Math.min(170, W * 0.34), valW = 84;
    const ext = d3.max(rows, (r) => Math.abs(val(r))) || 1;
    const x = d3.scaleLinear().domain([-ext, ext]).range([nameW, W - valW]).nice();
    const svg = d3.select(box).append('svg').attr('width', W).attr('height', H).attr('role', 'img')
      .attr('aria-label', 'Wochenveränderung aller offenen Positionen');
    // Balken mit 4px gerundetem Ende, gerade an der Nulllinie
    const bar = (r) => {
      const v = val(r), x0 = x(0), x1 = x(v), w = Math.abs(x1 - x0);
      if (w < 0.5) return '';
      const rr = Math.min(4, w, BAR / 2), y0 = 0, y1 = BAR;
      return v >= 0
        ? `M${x0},${y0}H${x1 - rr}Q${x1},${y0} ${x1},${y0 + rr}V${y1 - rr}Q${x1},${y1} ${x1 - rr},${y1}H${x0}Z`
        : `M${x0},${y0}H${x1 + rr}Q${x1},${y0} ${x1},${y0 + rr}V${y1 - rr}Q${x1},${y1} ${x1 + rr},${y1}H${x0}Z`;
    };
    const g = svg.selectAll('g.r').data(rows).join('g').attr('class', 'r').attr('transform', (_, i) => `translate(0,${4 + i * (BAR + GAP)})`);
    g.append('rect').attr('x', 0).attr('y', -GAP / 2).attr('width', W).attr('height', BAR + GAP).attr('fill', 'transparent').attr('class', 'hit');
    g.append('text').attr('x', 0).attr('y', BAR / 2).attr('dy', '0.35em').attr('font-size', 13).attr('font-weight', 500).attr('fill', 'var(--ink)')
      .text((r) => r.name).each(function () {
        const t = d3.select(this); let s = t.text();
        while (this.getComputedTextLength() > nameW - 12 && s.length > 3) { s = s.slice(0, -1); t.text(s + '…'); }
      });
    g.append('path').attr('d', bar).attr('fill', (r) => (val(r) >= 0 ? 'var(--up-bar)' : 'var(--down-bar)'));
    g.append('text').attr('x', W).attr('y', BAR / 2).attr('dy', '0.35em').attr('text-anchor', 'end').attr('font-size', 13).attr('font-weight', 600)
      .attr('fill', (r) => (val(r) > 0 ? 'var(--up)' : val(r) < 0 ? 'var(--down)' : 'var(--ink-2)')).text((r) => fmt(val(r)));
    svg.append('line').attr('x1', x(0)).attr('x2', x(0)).attr('y1', 0).attr('y2', H).attr('stroke', 'var(--axis)');
    const t = tip(box);
    g.on('pointermove', (e, r) => {
      const [mx, my] = d3.pointer(e, box);
      t.innerHTML = '';
      const d = document.createElement('div'); d.className = 'd'; d.textContent = r.name; t.append(d);
      [['Kurs jetzt', eurF.format(r.price)], ['Wochenschluss', eurF.format(r.prev_price)], ['Veränderung', pct.format(r.change)], ['In Euro', seur.format(r.change_eur)]].forEach(([k, v]) => {
        const row = document.createElement('div'); row.className = 'r';
        const s = document.createElement('span'); s.textContent = k; const b = document.createElement('b'); b.textContent = v;
        row.append(s, b); t.append(row);
      });
      placeTip(box, t, mx, my);
    }).on('pointerleave', () => { t.hidden = true; });
  });

  // Assetklassen-Tabelle
  draw('klassentab', ['klassen'], (body, rows) => {
    const per = dash.params().zeitraum || 'Max';
    body.replaceChildren(...rows.filter((r) => r.period === per).sort((a, b) => b.value - a.value).map((r) => {
      const tr = document.createElement('tr'); tr.dataset.key = r.id;
      const td = (text, v) => { const c = document.createElement('td'); c.textContent = text; if (v !== undefined) sign(c, v); tr.append(c); };
      td(r.label); td(pct0.format(r.share)); td(eurF.format(r.value)); td(pct.format(r.twr), r.twr); td(seur.format(r.kursgewinn), r.kursgewinn);
      return tr;
    }));
  });

  // Positionen
  draw('postab', ['positionen'], (body, rows) => {
    const f = dash.params().pfilter || 'Alle';
    const list = rows.filter((r) => r.status === 'offen' && (f === 'Alle' || r.kind === f)).sort((a, b) => {
      const va = a[sortSt.k], vb = b[sortSt.k];
      return (typeof va === 'string' ? va.localeCompare(vb, 'de') : (va ?? -Infinity) - (vb ?? -Infinity)) * sortSt.dir;
    });
    root.querySelectorAll('#tb-pos th').forEach((th) => { const b = th.querySelector('button'); th.setAttribute('aria-sort', b && b.dataset.sort === sortSt.k ? (sortSt.dir > 0 ? 'ascending' : 'descending') : 'none'); });
    const maxW = d3.max(list, (r) => r.weight) || 1;
    body.replaceChildren(...list.map((r) => {
      const tr = document.createElement('tr'); tr.dataset.key = r.isin; tr.className = 'cp-click';
      const td = (text, v) => { const c = document.createElement('td'); c.textContent = text; if (v !== undefined) sign(c, v); tr.append(c); return c; };
      const n1 = td(r.name); const tag = document.createElement('span'); tag.className = 'tag'; tag.textContent = r.kindlabel; n1.append(tag);
      const w = td(''); const bar = document.createElement('span'); bar.className = 'wbar'; bar.style.width = Math.round(48 * r.weight / maxW) + 'px'; w.append(bar, document.createTextNode(pct0.format(r.weight)));
      td(eurF.format(r.value)); td(eurF.format(r.cost)); td(seur.format(r.gain), r.gain); td(pct.format(r.gain_pct), r.gain_pct);
      td(r.dividends ? eurF.format(r.dividends) : '–');
      return tr;
    }));
  });

  // Einzelansicht
  const curPos = (rows) => { const id = dash.params().pos; return rows.find((r) => r.isin === id); };
  draw('pos_name', ['positionen'], (el, rows) => { const r = curPos(rows); if (r) mark(el, 'name', 'isin=' + r.isin); put(el, r ? r.name : '—'); }, true);
  draw('pos_val', ['positionen'], (el, rows) => {
    const r = curPos(rows); const k = el.dataset.k;
    if (!r) { el.textContent = '—'; return; }
    mark(el, k, 'isin=' + r.isin);
    const v = r[k];
    const text = v == null ? '–' : k === 'shares' ? numF(r.shares % 1 ? 4 : 0).format(v) : k === 'irr' ? pct.format(v) : (k === 'gain' || k === 'realized') ? seur.format(v) : eurF.format(v);
    put(el, text, (k === 'gain' || k === 'realized' || k === 'irr') && v != null ? v : 0);
  }, true);
  draw('chart_pos', ['kurse_eur', 'positionen', 'buchungen'], (box, ke, rows, bu) => {
    box.replaceChildren();
    const r = curPos(rows);
    if (!r || box.clientWidth === 0) return;
    const first = new Date(Date.parse(r.first) - 28 * 864e5).toISOString().slice(0, 10);
    const pts = ke.filter((x) => x.week >= first && x[r.isin] != null);
    if (pts.length < 2) return;
    const marks = bu.filter((b) => b.isin === r.isin && (b.type === 'BUY' || b.type === 'SELL')).map((b) => ({ week: b.date, color: b.type === 'BUY' ? dash.colors[2] : dash.colors[3] }));
    const items = [[dash.colors[0], 'Kurs in Euro'], [dash.colors[2], 'Kauf', 'dot'], [dash.colors[3], 'Verkauf', 'dot']];
    if (r.avg_price != null) items.push(['var(--reference)', 'Ø Kaufkurs', 'dash']);
    legend(box, items);
    lineChart(box, pts, [{ name: 'Kurs', color: dash.colors[0], get: (x) => x[r.isin], area: true }], (v) => eurF.format(v), { height: 220, ref: r.avg_price, marks });
  });
  draw('buchtab', ['buchungen', 'positionen'], (body, bu, rows) => {
    const r = curPos(rows);
    body.replaceChildren(...(r ? bu.filter((b) => b.isin === r.isin) : []).map((b) => {
      const tr = document.createElement('tr'); tr.dataset.key = b.id;
      const td = (text, v) => { const c = document.createElement('td'); c.textContent = text; if (v !== undefined) sign(c, v); tr.append(c); };
      td(dfmt(b.date)); td(b.label); td(b.shares == null ? '–' : numF(4).format(b.shares)); td(b.price == null ? '–' : eurF.format(b.price)); td(seur.format(b.amount), b.amount);
      return tr;
    }));
  });

  // Verkaufte Positionen, Dividenden je Wertpapier
  draw('closedtab', ['positionen'], (body, rows) => {
    body.replaceChildren(...rows.filter((r) => r.status === 'geschlossen').sort((x, y) => (x.last < y.last ? 1 : -1)).map((r) => {
      const tr = document.createElement('tr'); tr.dataset.key = r.isin; tr.className = 'cp-click';
      [r.name, dfmt(r.first), dfmt(r.last), seur.format(r.realized), r.dividends ? eurF.format(r.dividends) : '–', seur.format(r.total)].forEach((t, i) => {
        const c = document.createElement('td'); c.textContent = t; if (i === 3) sign(c, r.realized); if (i === 5) sign(c, r.total); tr.append(c);
      });
      return tr;
    }));
  });
  draw('divtab', ['positionen'], (body, rows) => {
    body.replaceChildren(...rows.filter((r) => r.dividends > 0).sort((a, b) => b.dividends - a.dividends).map((r) => {
      const tr = document.createElement('tr'); tr.dataset.key = r.isin;
      [r.name, eurF.format(r.dividends)].forEach((t) => { const c = document.createElement('td'); c.textContent = t; tr.append(c); });
      return tr;
    }));
  });

  // Dividenden
  const ccyF = (v, ccy) => (ccy === 'GBp' ? `${numF(2).format(v)} p` : mk({ style: 'currency', currency: ccy, maximumFractionDigits: 4 }).format(v));
  const cell = (tr, content, cls) => {
    const c = document.createElement('td'); if (cls) c.className = cls;
    if (content instanceof Node) c.append(content); else c.textContent = content;
    tr.append(c); return c;
  };
  const tag = (text, kind) => { const s = document.createElement('span'); s.className = 'cp-tag ' + kind; s.textContent = text; return s; };
  draw('div_big', ['div_summe'], (el, [s]) => put(el, eurF.format(s.erwartet_netto)), true);
  draw('div_brutto', ['div_summe'], (el, [s]) => put(el, eurF.format(s.erwartet_brutto)), true);
  draw('div_erhalten', ['div_summe'], (el, [s]) => put(el, eurF.format(s.erhalten_12m)), true);
  draw('div_next', ['div_summe'], (el, [s]) => {
    el.replaceChildren();
    const n = s.naechste; if (!n) return;
    const k = document.createElement('div'); k.className = 'cp-eyebrow'; k.textContent = 'Nächste Zahlung';
    const v = document.createElement('div'); v.className = 'v'; v.textContent = (n.pay_geschaetzt ? '≈ ' : '') + dfmt(n.pay_date);
    const d = document.createElement('div'); d.className = 'd'; d.textContent = `${n.name} · ${eurF.format(n.netto)}`;
    el.append(k, v, d);
  });
  draw('div_ohne', ['div_summe'], (el, [s]) => {
    el.textContent = !s.daten ? 'Noch keine Dividendendaten; sie kommen mit dem nächsten Kurs-Update (update_kurse).'
      : s.ohne.length ? `Ohne Ausschüttung (thesaurierend oder keine Dividende): ${s.ohne.join(', ')}.` : '';
  }, true);
  draw('divkal', ['div_kalender'], (body, rows) => {
    if (!rows.length) { const tr = document.createElement('tr'); const c = cell(tr, 'Keine erwarteten Zahlungen in den nächsten 12 Monaten.'); c.colSpan = 7; body.replaceChildren(tr); return; }
    body.replaceChildren(...rows.map((r) => {
      const tr = document.createElement('tr'); tr.dataset.key = r.pay_date + r.isin;
      cell(tr, (r.pay_geschaetzt ? '≈ ' : '') + dfmt(r.pay_date));
      cell(tr, r.name); cell(tr, dfmt(r.ex_date));
      cell(tr, ccyF(r.per_share, r.ccy)); cell(tr, numF(3).format(r.shares)); cell(tr, eurF.format(r.netto));
      cell(tr, tag(r.status === 'angekündigt' ? 'Angekündigt' : 'Geschätzt', r.status === 'angekündigt' ? 'fest' : 'schaetz'));
      return tr;
    }));
  });
  draw('divpap', ['div_papiere'], (body, rows) => {
    body.replaceChildren(...rows.map((r) => {
      const tr = document.createElement('tr'); tr.dataset.key = r.isin;
      cell(tr, r.name); cell(tr, r.rhythmus);
      cell(tr, `${ccyF(r.letzte, r.ccy)} (${dfmt(r.letzte_ex)})`);
      cell(tr, r.rendite == null ? '–' : pct0.format(r.rendite)); cell(tr, pct0.format(r.steuer));
      cell(tr, eurF.format(r.erhalten_netto)); cell(tr, eurF.format(r.erwartet_netto));
      return tr;
    }));
  });
  draw('chart_div', ['div_monate', 'div_summe'], (box, rows, [s]) => {
    box.replaceChildren();
    if (box.clientWidth === 0 || !rows.length) return;
    const W = Math.max(280, box.clientWidth), H = 220;
    const c1 = dash.colors[0];
    legend(box, [[c1, 'Erhalten'], [c1, 'Erwartet']]);
    const sw = box.querySelectorAll('.cp-legend i'); sw.forEach((i) => i.classList.add('sq'));
    sw[1].style.background = `repeating-linear-gradient(45deg, ${c1} 0 2px, color-mix(in srgb, ${c1} 35%, transparent) 2px 4px)`;
    const svg = d3.select(box).append('svg').attr('width', '100%').attr('viewBox', `0 0 ${W} ${H}`).attr('height', H)
      .attr('role', 'img').attr('aria-label', 'Erhaltene und erwartete Dividenden je Monat');
    const pid = 'hatch-div';
    const pat = svg.append('defs').append('pattern').attr('id', pid).attr('width', 6).attr('height', 6).attr('patternUnits', 'userSpaceOnUse').attr('patternTransform', 'rotate(45)');
    pat.append('rect').attr('width', 6).attr('height', 6).attr('fill', c1).attr('opacity', 0.35);
    pat.append('line').attr('x1', 0).attr('y1', 0).attr('x2', 0).attr('y2', 6).attr('stroke', c1).attr('stroke-width', 3);
    const tot = (r) => r.erhalten + r.erwartet;
    const y = d3.scaleLinear([0, d3.max(rows, tot) * 1.1 || 1], [H - 24, 8]).nice(4);
    const ticks = y.ticks(4);
    const ml = Math.ceil(measure(svg, ticks.map((v) => eur0.format(v)))) + 10;
    const x = d3.scaleBand(rows.map((r) => r.month), [ml, W - 4]).padding(0.25);
    svg.append('g').selectAll('line').data(ticks).join('line').attr('x1', ml).attr('x2', W - 4).attr('y1', (d) => y(d)).attr('y2', (d) => y(d)).attr('stroke', 'var(--grid)');
    svg.append('g').selectAll('text').data(ticks).join('text').attr('x', ml - 8).attr('y', (d) => y(d)).attr('dy', '0.32em').attr('text-anchor', 'end').attr('font-size', 12).attr('fill', 'var(--ink-3)').text((v) => eur0.format(v));
    const every = Math.max(1, Math.ceil(rows.length / Math.max(2, Math.floor((W - ml) / 56))));
    svg.append('g').selectAll('text').data(rows.filter((r, i) => i % every === 0)).join('text').attr('x', (r) => x(r.month) + x.bandwidth() / 2).attr('y', H - 4).attr('text-anchor', 'middle').attr('font-size', 12).attr('fill', 'var(--ink-3)').text((r) => mfmt(r.month));
    // Trennlinie „heute“ vor dem laufenden Monat
    const cur = s.heute.slice(0, 7);
    if (x(cur) != null) {
      const xh = x(cur) - (x.step() * x.paddingInner()) / 2;
      svg.append('line').attr('x1', xh).attr('x2', xh).attr('y1', 8).attr('y2', H - 24).attr('stroke', 'var(--axis)').attr('stroke-dasharray', '3 3');
      svg.append('text').attr('x', xh + 4).attr('y', 14).attr('font-size', 11).attr('fill', 'var(--ink-3)').text('heute');
    }
    const bw = Math.min(24, x.bandwidth()), off = (x.bandwidth() - bw) / 2;
    const col = (x0, y0, w, h, round) => {
      if (h <= 0) return '';
      const rr = round ? Math.min(4, w / 2, h) : 0;
      return `M${x0},${y0 + h}V${y0 + rr}Q${x0},${y0} ${x0 + rr},${y0}H${x0 + w - rr}Q${x0 + w},${y0} ${x0 + w},${y0 + rr}V${y0 + h}Z`;
    };
    const GAP = 2;
    const g = svg.append('g').selectAll('g').data(rows).join('g');
    g.append('path').attr('fill', c1).attr('d', (r) => col(x(r.month) + off, y(r.erhalten), bw, y(0) - y(r.erhalten), r.erwartet <= 0));
    g.append('path').attr('fill', `url(#${pid})`).attr('d', (r) => {
      if (r.erwartet <= 0) return '';
      const h = y(r.erhalten) - y(tot(r)) - (r.erhalten > 0 ? GAP : 0);
      return col(x(r.month) + off, y(tot(r)), bw, h, true);
    });
    svg.append('line').attr('x1', ml).attr('x2', W - 4).attr('y1', y(0)).attr('y2', y(0)).attr('stroke', 'var(--axis)');
    const t = tip(box); const so = svg.node().offsetTop;
    g.append('rect').attr('x', (r) => x(r.month)).attr('width', x.bandwidth()).attr('y', 0).attr('height', H - 24).attr('fill', 'transparent')
      .on('pointermove', (ev, r) => {
        const items = [];
        if (r.erhalten > 0 || r.month <= cur) items.push([c1, 'Erhalten', eurF.format(r.erhalten)]);
        if (r.month >= cur) items.push([c1, 'Erwartet', eurF.format(r.erwartet)]);
        tipRows(t, mfmt(r.month), items);
        const k = box.clientWidth / W; placeTip(box, t, (x(r.month) + x.bandwidth() / 2) * k, so + y(tot(r)) * k);
      })
      .on('pointerleave', () => { t.hidden = true; });
  });

  // Erträge
  draw('chart_ertr', ['ertraege'], (box, rows) => {
    box.replaceChildren();
    if (box.clientWidth === 0 || !rows.length) return;
    const W = Math.max(280, box.clientWidth), H = 220;
    const c1 = dash.colors[0], c2 = dash.colors[2];
    legend(box, [[c1, 'Dividenden'], [c2, 'Zinsen']]);
    const svg = d3.select(box).append('svg').attr('width', '100%').attr('viewBox', `0 0 ${W} ${H}`).attr('height', H);
    const y = d3.scaleLinear([0, d3.max(rows, (r) => r.total) * 1.1 || 1], [H - 24, 8]).nice(4);
    const ticks = y.ticks(4);
    const ml = Math.ceil(measure(svg, ticks.map((v) => eur0.format(v)))) + 10;
    const x = d3.scaleBand(rows.map((r) => r.month), [ml, W - 4]).padding(0.25);
    svg.append('g').selectAll('line').data(ticks).join('line').attr('x1', ml).attr('x2', W - 4).attr('y1', (d) => y(d)).attr('y2', (d) => y(d)).attr('stroke', 'var(--grid)');
    svg.append('g').selectAll('text').data(ticks).join('text').attr('x', ml - 8).attr('y', (d) => y(d)).attr('dy', '0.32em').attr('text-anchor', 'end').attr('font-size', 12).attr('fill', 'var(--ink-3)').text((v) => eur0.format(v));
    const every = Math.max(1, Math.ceil(rows.length / Math.max(2, Math.floor((W - ml) / 56))));
    svg.append('g').selectAll('text').data(rows.filter((r, i) => i % every === 0)).join('text').attr('x', (r) => x(r.month) + x.bandwidth() / 2).attr('y', H - 4).attr('text-anchor', 'middle').attr('font-size', 12).attr('fill', 'var(--ink-3)').text((r) => mfmt(r.month));
    const bw = Math.min(24, x.bandwidth()), off = (x.bandwidth() - bw) / 2;
    // Säule mit 4px gerundetem oberem Ende und gerader Unterkante
    const col = (x0, y0, w, h, round) => {
      if (h <= 0) return '';
      const rr = round ? Math.min(4, w / 2, h) : 0;
      return `M${x0},${y0 + h}V${y0 + rr}Q${x0},${y0} ${x0 + rr},${y0}H${x0 + w - rr}Q${x0 + w},${y0} ${x0 + w},${y0 + rr}V${y0 + h}Z`;
    };
    const GAP = 2;
    const g = svg.append('g').selectAll('g').data(rows).join('g');
    g.append('path').attr('fill', c2).attr('d', (r) => col(x(r.month) + off, y(r.interest), bw, y(0) - y(r.interest), r.dividends <= 0));
    g.append('path').attr('fill', c1).attr('d', (r) => {
      const h = y(r.interest) - y(r.total) - (r.interest > 0 ? GAP : 0);
      return col(x(r.month) + off, y(r.total), bw, h, true);
    });
    svg.append('line').attr('x1', ml).attr('x2', W - 4).attr('y1', y(0)).attr('y2', y(0)).attr('stroke', 'var(--axis)');
    const t = tip(box); const so = svg.node().offsetTop;
    g.append('rect').attr('x', (r) => x(r.month)).attr('width', x.bandwidth()).attr('y', 0).attr('height', H - 24).attr('fill', 'transparent')
      .on('pointermove', (ev, r) => {
        tipRows(t, mfmt(r.month), [[c1, 'Dividenden', eurF.format(r.dividends)], [c2, 'Zinsen', eurF.format(r.interest)]]);
        const k = box.clientWidth / W; placeTip(box, t, (x(r.month) + x.bandwidth() / 2) * k, so + y(r.total) * k);
      })
      .on('pointerleave', () => { t.hidden = true; });
  });
  draw('jahrtab', ['jahre'], (body, rows) => {
    body.replaceChildren(...rows.map((r) => {
      const tr = document.createElement('tr'); tr.dataset.key = r.year;
      [r.year, eurF.format(r.dividends), eurF.format(r.interest), eurF.format(r.taxes), eurF.format(r.fees)].forEach((t) => { const c = document.createElement('td'); c.textContent = t; tr.append(c); });
      return tr;
    }));
  });

  // Tabs, Auswahl und Sichtbarkeit
  dash.onData(() => {
    const p = dash.params();
    const tab = TABS.includes(p.tab) ? p.tab : 'uebersicht';
    TABS.forEach((t) => { const s = document.getElementById(t); if (s) s.hidden = t !== tab; });
    root.querySelectorAll('button[data-param]').forEach((b) => b.setAttribute('aria-pressed', String((p[b.dataset.param] ?? '') === b.dataset.val)));
    root.querySelectorAll('select[data-param]:not([data-draw])').forEach((s) => { if (p[s.dataset.param]) s.value = p[s.dataset.param]; });
    const det = document.getElementById('pos-detail'); if (det) det.hidden = tab !== 'investments' || !p.pos || p.pos === '-';
    dash.setLink(tab);
  });
})();

dash.load();
