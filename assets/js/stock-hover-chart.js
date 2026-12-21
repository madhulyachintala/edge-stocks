/* Hover chart preview for EDGE stock symbols (All Edge Stocks, Daily Setups, Weekly Setups).
   Draws a TradingView-style chart (Lightweight Charts) with EMAs + RSI from data/chart_ohlc.json (written by scripts/fetch_edge_setups.py).
   Daily: EMA 21/50. Weekly (hover inside Weekly Setups): EMA 10/21. RSI 14 pane on both. */
(function () {
  const W = Math.min(760, innerWidth - 40), H = Math.min(520, innerHeight - 40), DELAY = 200, GAP = 18, DATA_URL = "data/chart_ohlc.json";
  let pop, title, body, timer, active = null, dataPromise = null;

  const css = n => getComputedStyle(document.documentElement).getPropertyValue(n).trim();
  const fmt = n => Number(n).toLocaleString("en-IN", { minimumFractionDigits: 2, maximumFractionDigits: 2 });

  function loadData() {
    if (!dataPromise) {
      dataPromise = fetch(DATA_URL, { cache: "no-cache" })
        .then(r => { if (!r.ok) throw new Error(r.status); return r.json(); })
        .catch(err => { dataPromise = null; throw err; });
    }
    return dataPromise;
  }

  function build() {
    pop = document.createElement("div");
    pop.className = "stock-hover";
    pop.hidden = true;
    pop.style.width = W + "px";
    pop.style.height = H + "px";
    pop.innerHTML = '<div class="stock-hover-hd"></div><div class="stock-hover-body"></div>';
    document.body.appendChild(pop);
    title = pop.querySelector(".stock-hover-hd");
    body = pop.querySelector(".stock-hover-body");
  }

  function place(e) {
    let x = e.clientX + GAP, y = e.clientY + GAP;
    if (x + W > innerWidth - 8) x = e.clientX - W - GAP;
    if (x < 8) x = 8;
    if (y + H > innerHeight - 8) y = innerHeight - H - 8;
    if (y < 8) y = 8;
    pop.style.left = x + "px";
    pop.style.top = y + "px";
  }

  // EMA seeded with the simple average of the first `period` closes (same as TradingView).
  function emaSeries(rows, period) {
    const k = 2 / (period + 1), out = [];
    let prev = null, sum = 0;
    rows.forEach((r, i) => {
      sum += r[4];
      if (i === period - 1) { prev = sum / period; out.push({ time: r[0], value: prev }); }
      else if (i >= period) { prev = r[4] * k + prev * (1 - k); out.push({ time: r[0], value: prev }); }
    });
    return out;
  }

  // Wilder's RSI
  function rsiSeries(rows, period) {
    const out = []; let ag = 0, al = 0;
    for (let i = 1; i < rows.length; i++) {
      const d = rows[i][4] - rows[i - 1][4], g = Math.max(d, 0), l = Math.max(-d, 0);
      if (i <= period) { ag += g / period; al += l / period; }
      else { ag = (ag * (period - 1) + g) / period; al = (al * (period - 1) + l) / period; }
      if (i >= period) out.push({ time: rows[i][0], value: al === 0 ? 100 : 100 - 100 / (1 + ag / al) });
    }
    return out;
  }

  let chart = null;

  function draw(rows, tf) {
    if (chart) { chart.remove(); chart = null; }
    body.innerHTML = "";
    const L = window.LightweightCharts;
    if (!L) throw new Error("lightweight-charts.js not loaded");
    const up = css("--up") || "#0a7d4f", dn = css("--dn") || "#c0392b", mut = css("--mut"), line = css("--line"), bg = css("--surf") || "#fff";
    chart = L.createChart(body, {
      width: body.clientWidth, height: body.clientHeight,
      layout: { background: { type: "solid", color: bg }, textColor: mut, fontFamily: '"IBM Plex Mono", monospace', fontSize: 11, panes: { separatorColor: line } },
      grid: { vertLines: { color: line }, horzLines: { color: line } },
      rightPriceScale: { borderColor: line },
      timeScale: { borderColor: line, fixLeftEdge: true, fixRightEdge: true, timeVisible: false },
      crosshair: { vertLine: { visible: false, labelVisible: false }, horzLine: { visible: false, labelVisible: false } },
      handleScroll: false, handleScale: false
    });
    const candles = chart.addSeries(L.CandlestickSeries, {
      upColor: up, downColor: dn, borderUpColor: up, borderDownColor: dn, wickUpColor: up, wickDownColor: dn
    });
    candles.setData(rows.map(r => ({ time: r[0], open: r[1], high: r[2], low: r[3], close: r[4] })));

    const spec = tf === "weekly" ? [[10, "#2962ff", 2], [21, "#ff9800", 1.5]] : [[21, "#2962ff", 2], [50, "#ff9800", 1.5]];
    const ema = spec.map(([n, color, w]) => {
      const data = emaSeries(rows, n);
      const ser = chart.addSeries(L.LineSeries, { color, lineWidth: w, priceLineVisible: false, lastValueVisible: false, crosshairMarkerVisible: false });
      ser.setData(data);
      return { n, color, last: data.length ? data[data.length - 1].value : null };
    });

    const rsi = rsiSeries(rows, 14);
    const rs = chart.addSeries(L.LineSeries, { color: "#9c27b0", lineWidth: 1.5, priceLineVisible: false, lastValueVisible: true, crosshairMarkerVisible: false }, 1);
    rs.setData(rsi);
    [70, 30].forEach(v => rs.createPriceLine({ price: v, color: line, lineWidth: 1, lineStyle: 2, axisLabelVisible: false }));
    const panes = chart.panes();
    if (panes[1]) panes[1].setHeight(Math.round(body.clientHeight * 0.26));
    chart.timeScale().fitContent();

    const last = rows[rows.length - 1], prev = rows[rows.length - 2];
    return { ema, rsi: rsi.length ? rsi[rsi.length - 1].value : null, chg: prev ? (last[4] / prev[4] - 1) * 100 : null, close: last[4] };
  }

  async function show(link, e) {
    if (!pop) build();
    const sym = link.textContent.trim();
    const weekly = !!link.closest("#edge-panel-weekly");
    const tf = weekly ? "weekly" : "daily";
    active = sym + "|" + tf;
    place(e);
    title.textContent = sym + " · " + (weekly ? "Weekly" : "Daily");
    body.innerHTML = '<div class="stock-hover-msg">Loading chart…</div>';
    pop.hidden = false;
    try {
      const data = await loadData();
      if (active !== sym + "|" + tf || pop.hidden) return;     // cursor already moved on
      const rows = (data[tf] || {})[sym];
      if (!rows || rows.length < 2) {
        body.innerHTML = '<div class="stock-hover-msg">No ' + tf + ' chart data for ' + sym + ' yet.<br>Run <code>python scripts/fetch_edge_setups.py</code> to generate it.</div>';
        return;
      }
      const s = draw(rows, tf);
      const legend = s.ema.map(x => '<span style="color:' + x.color + '">EMA ' + x.n + (x.last != null ? " " + fmt(x.last) : "") + '</span>').join("  ");
      title.innerHTML = '<b>' + sym + '</b> · ' + (weekly ? "Weekly" : "Daily") + (s.chg == null ? "" : ' <span style="color:' + (s.chg >= 0 ? css("--up") : css("--dn")) + '">' + (s.chg >= 0 ? "+" : "") + s.chg.toFixed(2) + '%</span>') +
        '<div class="stock-hover-legend">' + legend + '  <span style="color:#9c27b0">RSI 14' + (s.rsi != null ? " " + s.rsi.toFixed(1) : "") + '</span></div>';
    } catch (err) {
      body.innerHTML = '<div class="stock-hover-msg">Chart data not found (' + DATA_URL + ').<br>Run <code>python scripts/fetch_edge_setups.py</code>.</div>';
    }
  }

  function hide() {
    clearTimeout(timer);
    active = null;
    if (chart) { chart.remove(); chart = null; }
    if (pop) pop.hidden = true;
  }

  document.addEventListener("mouseover", e => {
    const link = e.target.closest && e.target.closest(".edge-symbol-link");
    if (!link) return;
    clearTimeout(timer);
    const ev = { clientX: e.clientX, clientY: e.clientY };
    timer = setTimeout(() => show(link, ev), DELAY);
  });
  document.addEventListener("mousemove", e => { if (pop && !pop.hidden) place(e); });
  document.addEventListener("mouseout", e => {
    const link = e.target.closest && e.target.closest(".edge-symbol-link");
    if (link && !link.contains(e.relatedTarget)) hide();
  });
  addEventListener("scroll", hide, true);
  addEventListener("blur", hide);
})();
