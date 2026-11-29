/* Texas Site Risk Monte Carlo: page logic. Plain JS + Leaflet, no build step. */
(function () {
  "use strict";
  const S = window.SUMMARY;
  const DB = S.databases, ORDER = S.db_order;
  const REDUCED = window.matchMedia("(prefers-reduced-motion: reduce)").matches;

  // exposure ramp: one hue (indigo), light -> dark. Same bins in every city so they compare.
  const RAMP = ["#eeebfc", "#d5cef8", "#b3a7f1", "#8e7de6", "#6a55d4", "#4934ae", "#2c1f7c"];
  const BINS = [[1, 1], [2, 3], [4, 6], [7, 12], [13, 24], [25, 49], [50, Infinity]];
  const BIN_LABEL = ["1", "2–3", "4–6", "7–12", "13–24", "25–49", "50+"];
  // record families on the map (validated categorical order: blue, orange, aqua, yellow)
  const GROUPS = [
    { name: "Leaking petroleum tanks", color: "#2a78d6", dbs: ["LPST"] },
    { name: "Superfund (federal & state)", color: "#eb6834", dbs: ["NPL", "SEMS", "STATE_SF"] },
    { name: "Cleanup programs", color: "#1baf7a", dbs: ["VCP", "IOP", "BROWNFIELD"] },
    { name: "Waste & dry cleaners", color: "#eda100", dbs: ["IHW", "DRYCLEANER"] },
  ];
  const DB_GROUP = {};
  GROUPS.forEach((g, i) => g.dbs.forEach((d) => (DB_GROUP[d] = i)));

  const $ = (id) => document.getElementById(id);
  const pct = (v, d = 0) => (v * 100).toFixed(d) + "%";
  const fmt = (v) => v.toLocaleString("en-US");
  const esc = (s) => String(s).replace(/[&<>"]/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;" }[c]));
  const attr = (s) => String(s).replace(/&/g, "&amp;").replace(/"/g, "&quot;");
  const cityById = Object.fromEntries(S.cities.map((c) => [c.id, c]));
  let current = null, animToken = 0;

  // ------------------------------------------------------------------ tooltip
  const tip = $("tip");
  function showTip(html, ev) {
    tip.innerHTML = html;
    tip.classList.add("show");
    const pad = 14, w = tip.offsetWidth, h = tip.offsetHeight;
    let x = ev.clientX + pad, y = ev.clientY + pad;
    if (x + w > window.innerWidth - 8) x = ev.clientX - w - pad;
    if (y + h > window.innerHeight - 8) y = ev.clientY - h - pad;
    tip.style.left = x + "px";
    tip.style.top = y + "px";
  }
  const hideTip = () => tip.classList.remove("show");

  // ------------------------------------------------------------------ map
  const map = L.map("map", { preferCanvas: true, zoomSnap: 0.25, zoomDelta: 0.5, zoomControl: false, attributionControl: true, scrollWheelZoom: false }).setView([31.2, -99.3], 6);
  L.control.zoom({ position: "bottomright" }).addTo(map);
  L.tileLayer("https://server.arcgisonline.com/ArcGIS/rest/services/Canvas/World_Light_Gray_Base/MapServer/tile/{z}/{y}/{x}",
    { maxZoom: 16, attribution: "Basemap © Esri, HERE, Garmin, © OpenStreetMap contributors" }).addTo(map);
  map.createPane("labels");
  map.getPane("labels").style.zIndex = 450;
  map.getPane("labels").style.pointerEvents = "none";
  L.tileLayer("https://server.arcgisonline.com/ArcGIS/rest/services/Canvas/World_Light_Gray_Reference/MapServer/tile/{z}/{y}/{x}",
    { maxZoom: 16, pane: "labels" }).addTo(map);
  map.on("focus", () => map.scrollWheelZoom.enable());
  map.on("blur", () => map.scrollWheelZoom.disable());

  const renderer = L.canvas({ padding: 0.3 });
  let hexLayer = L.layerGroup(), dotLayer = L.layerGroup(), recLayer = L.layerGroup(), edgeLayer = L.layerGroup().addTo(map);

  function binOf(v) { for (let i = 0; i < BINS.length; i++) if (v >= BINS[i][0] && v <= BINS[i][1]) return i; return -1; }

  function hexPolygon(lat, lon, sizeMi) {
    const R = sizeMi / Math.sqrt(3), kLat = 69.093, kLon = 69.093 * Math.cos(lat * Math.PI / 180), pts = [];
    for (let k = 0; k < 6; k++) {
      const a = Math.PI / 180 * (90 + 60 * k);
      pts.push([lat + (R * Math.sin(a)) / kLat, lon + (R * Math.cos(a)) / kLon]);
    }
    return pts;
  }

  function buildLayers(c, d) {
    [hexLayer, dotLayer, recLayer].forEach((l) => { map.removeLayer(l); l.clearLayers(); });
    edgeLayer.clearLayers();
    // exposure hexagons
    d.hexes.forEach(([lat, lon, tot, lp]) => {
      const b = binOf(tot);
      const poly = L.polygon(hexPolygon(lat, lon, c.hex_mi), {
        renderer, stroke: true, color: "#ffffff", weight: 0.6, opacity: b < 0 ? 0 : 0.7,
        fillColor: b < 0 ? "#ffffff" : RAMP[b], fillOpacity: b < 0 ? 0.0 : 0.72,
      });
      poly.bindTooltip(`<b>${tot} listing${tot === 1 ? "" : "s"}</b> within ASTM distance of this spot<br><span class="t-sub">${lp} of them leaking-tank cases</span>`,
        { sticky: true, className: "hex-tip", direction: "top", offset: [0, -8] });
      hexLayer.addLayer(poly);
    });
    // city limits
    d.boundary.forEach((ring) => L.polyline(ring, { renderer, color: "#15212a", weight: 1.4, opacity: 0.75, dashArray: "5 4", interactive: false }).addTo(edgeLayer));
    // listed sites
    d.records.forEach(([lat, lon, di, name, addr, extra, open]) => {
      const db = ORDER[di], g = GROUPS[DB_GROUP[db]];
      const m = L.circleMarker([lat, lon], { renderer, radius: db === "LPST" ? 3.2 : 4.6, color: "#fff", weight: 1.2, fillColor: g.color, fillOpacity: 0.95 });
      m.bindPopup(`<div class="pop-db">${esc(DB[db].label)}</div><b>${esc(name || "(name not published)")}</b><br>${esc(addr)}${extra ? `<div class="pop-status">${esc(extra)}</div>` : ""}`);
      recLayer.addLayer(m);
    });
    syncLayers();
  }

  function syncLayers() {
    [[hexLayer, "lyr-hex"], [dotLayer, "lyr-dots"], [recLayer, "lyr-rec"]].forEach(([l, id]) => {
      if ($(id).checked) l.addTo(map); else map.removeLayer(l);
    });
    hexLayer.eachLayer((p) => p.setStyle({ fillOpacity: p.options.opacity === 0 ? 0 : ($("lyr-rec").checked ? 0.45 : 0.72) }));
    drawLegend();
  }
  ["lyr-hex", "lyr-dots", "lyr-rec"].forEach((id) => $(id).addEventListener("change", syncLayers));

  function drawLegend() {
    let h = "";
    if ($("lyr-hex").checked) {
      h += `<div class="lg-block"><div class="lg-title">Listings within ASTM distance</div><div class="ramp">${RAMP.map((c) => `<span style="background:${c}"></span>`).join("")}</div><div class="ramp-labels"><span>1</span><span>4</span><span>13</span><span>50+</span></div></div>`;
    }
    if ($("lyr-dots").checked) {
      h += `<div class="lg-block lg-cats"><div><i style="background:#15212a"></i>Random site, ≥ 1 listing</div><div><i style="background:#fff;box-shadow:inset 0 0 0 1.5px #9aa5ad"></i>Random site, none</div></div>`;
    }
    if ($("lyr-rec").checked) {
      h += `<div class="lg-block lg-cats">${GROUPS.map((g) => `<div><i style="background:${g.color}"></i>${g.name}</div>`).join("")}</div>`;
    }
    $("legend").innerHTML = h;
    $("legend").style.display = h ? "" : "none";
  }

  // Monte Carlo "rain": the random sites arrive one batch per frame
  function rain(d) {
    const token = ++animToken, pts = d.sample, total = pts.length;
    let i = 0, hits = 0, t0 = null;
    const DUR = 2600;
    function frame(ts) {
      if (token !== animToken) return;
      if (t0 === null) t0 = ts;
      const k = REDUCED ? 1 : Math.min(1, (ts - t0) / DUR);
      const end = Math.min(total, Math.ceil(total * (1 - Math.pow(1 - k, 2))));
      for (; i < end; i++) {
        const [lat, lon, tot] = pts[i];
        if (tot) hits++;
        dotLayer.addLayer(L.circleMarker([lat, lon], tot
          ? { renderer, radius: 2.3, stroke: false, fillColor: "#15212a", fillOpacity: 0.85, interactive: false }
          : { renderer, radius: 2.3, color: "#76828b", weight: 1, fill: true, fillColor: "#fff", fillOpacity: 0.9, interactive: false }));
      }
      $("c-n").textContent = fmt(i);
      $("c-hit").textContent = fmt(hits);
      if (i < total) requestAnimationFrame(frame);
    }
    requestAnimationFrame(frame);
  }

  function waffle(d) {
    const w = $("waffle");
    w.innerHTML = d.sample.slice(0, 100).map(([, , t]) => `<i class="${t ? "hit" : ""}"></i>`).join("");
    const dots = [...w.children];
    dots.forEach((el, k) => {
      if (REDUCED) el.classList.add("on");
      else setTimeout(() => el.classList.add("on"), 120 + k * 14);
    });
    const hits = d.sample.slice(0, 100).filter((p) => p[2] > 0).length;
    w.setAttribute("aria-label", `${hits} of the first 100 simulated sites have at least one listing.`);
  }

  // ------------------------------------------------------------------ SVG helpers
  // charts are drawn at their on-screen width so 12px text stays 12px on phones
  const cw = (id, fallback) => Math.max(300, Math.round($(id).clientWidth || fallback));
  function svgEl(w, h, inner) { return `<svg viewBox="0 0 ${w} ${h}" role="img">${inner}</svg>`; }
  function niceTicks(max, n) { const step = max / n; return Array.from({ length: n + 1 }, (_, i) => i * step); }
  function bindTips(root) {
    root.querySelectorAll("[data-tip]").forEach((el) => {
      el.addEventListener("mousemove", (e) => showTip(el.dataset.tip, e));
      el.addEventListener("mouseleave", hideTip);
    });
  }
  const rounded = (x, y, w, h, r) => { r = Math.min(r, w / 2, h / 2); if (w <= 0) return ""; return `M${x},${y}h${w - r}a${r},${r} 0 0 1 ${r},${r}v${h - 2 * r}a${r},${r} 0 0 1 -${r},${r}h-${w - r}z`; };

  // ranking of cities, with 95 % CI whiskers
  function drawRanking() {
    const rows = [...S.cities].sort((a, b) => b.p_any[0] - a.p_any[0]);
    const W = cw("ch-ranking", 720), rowH = 46, L0 = 118, R0 = 64, H = rows.length * rowH + 28, x = (v) => L0 + v * (W - L0 - R0);
    let g = `<g class="grid">${[0, .25, .5, .75, 1].map((t) => `<line x1="${x(t)}" x2="${x(t)}" y1="0" y2="${H - 22}"/>`).join("")}</g>`;
    g += `<g class="axis">${[0, .25, .5, .75, 1].map((t) => `<text x="${x(t)}" y="${H - 4}" text-anchor="middle">${pct(t)}</text>`).join("")}</g>`;
    rows.forEach((c, i) => {
      const y = i * rowH, [p, lo, hi] = c.p_any, bh = 16, by = y + (rowH - bh) / 2 - 3;
      const tipTxt = `<b>${c.name}</b><br>${pct(p, 1)} of the city's land <span class="t-sub">(95% CI ${pct(lo, 1)}–${pct(hi, 1)})</span><br>${fmt(c.n)} random sites`;
      g += `<g class="row${current === c.id ? " sel" : ""}" data-city="${c.id}" data-tip="${attr(tipTxt)}" tabindex="0" role="button" aria-label="${c.name}: ${pct(p, 1)}">
        <rect class="row-bg" x="0" y="${y + 2}" width="${W}" height="${rowH - 8}" rx="8" fill="transparent"/>
        <text class="lbl-ink" x="10" y="${by + bh - 3}">${c.name}</text>
        <path d="${rounded(x(0), by, x(p) - x(0), bh, 4)}" fill="${current === c.id ? "var(--accent)" : "#8e7de6"}"/>
        <line x1="${x(lo)}" x2="${x(hi)}" y1="${by + bh / 2}" y2="${by + bh / 2}" stroke="var(--ink)" stroke-width="1.5"/>
        <line x1="${x(lo)}" x2="${x(lo)}" y1="${by + 3}" y2="${by + bh - 3}" stroke="var(--ink)" stroke-width="1.5"/>
        <line x1="${x(hi)}" x2="${x(hi)}" y1="${by + 3}" y2="${by + bh - 3}" stroke="var(--ink)" stroke-width="1.5"/>
        <text class="val" x="${x(hi) + 8}" y="${by + bh - 3}">${pct(p)}</text></g>`;
    });
    g += `<line class="base" x1="${x(0)}" x2="${x(0)}" y1="0" y2="${H - 22}"/>`;
    const el = $("ch-ranking");
    el.innerHTML = svgEl(W, H, g);
    bindTips(el);
    el.querySelectorAll(".row").forEach((r) => {
      const go = () => { selectCity(r.dataset.city); $("map").scrollIntoView({ behavior: REDUCED ? "auto" : "smooth" }); };
      r.addEventListener("click", go);
      r.addEventListener("keydown", (e) => { if (e.key === "Enter" || e.key === " ") { e.preventDefault(); go(); } });
    });
  }

  // distance to nearest listed site (empirical CDF), crosshair tooltip
  function drawCDF(c) {
    const W = cw("ch-cdf", 700), H = W < 500 ? 260 : 330, m = { l: 46, r: W < 500 ? 100 : 120, t: 12, b: 36 };
    const xs = c.cdf_steps, x = (v) => m.l + v * (W - m.l - m.r), y = (v) => H - m.b - v * (H - m.t - m.b);
    const line = (arr) => arr.map((v, i) => `${i ? "L" : "M"}${x(xs[i]).toFixed(1)},${y(v).toFixed(1)}`).join("");
    let g = `<g class="grid">${[0, .25, .5, .75, 1].map((t) => `<line x1="${m.l}" x2="${W - m.r}" y1="${y(t)}" y2="${y(t)}"/>`).join("")}</g>`;
    g += `<g class="axis">${[0, .25, .5, .75, 1].map((t) => `<text x="${m.l - 8}" y="${y(t) + 4}" text-anchor="end">${pct(t)}</text>`).join("")}`;
    g += [0, .25, .5, .75, 1].map((t) => `<text x="${x(t)}" y="${H - m.b + 20}" text-anchor="middle">${t === 0 ? "0" : t + " mi"}</text>`).join("") + `</g>`;
    [0.25, 0.5].forEach((t) => (g += `<line x1="${x(t)}" x2="${x(t)}" y1="${m.t}" y2="${H - m.b}" stroke="var(--ink-2)" stroke-dasharray="3 4" stroke-width="1"/><text class="lbl" x="${x(t) + 5}" y="${m.t + 12}">${t === .25 ? "¼" : "½"} mi</text>`));
    g += `<line class="base" x1="${m.l}" x2="${W - m.r}" y1="${y(0)}" y2="${y(0)}"/>`;
    g += `<path d="${line(c.cdf_any)}" fill="none" stroke="var(--accent)" stroke-width="2.2" stroke-linejoin="round"/>`;
    g += `<path d="${line(c.cdf_lpst)}" fill="none" stroke="#2a78d6" stroke-width="2.2" stroke-linejoin="round"/>`;
    const ea = c.cdf_any[c.cdf_any.length - 1], el2 = c.cdf_lpst[c.cdf_lpst.length - 1];
    const ya = y(ea), yl = Math.max(y(el2), ya + 30);
    g += `<text class="lbl-ink" x="${W - m.r + 8}" y="${ya + 4}">Any database</text><text class="lbl-ink" x="${W - m.r + 8}" y="${yl + 4}" style="fill:#1f5fae">Leaking tanks</text>`;
    g += `<g id="cdf-hover" style="display:none"><line id="cdf-vl" y1="${m.t}" y2="${H - m.b}" stroke="var(--ink)" stroke-width="1"/><circle id="cdf-a" r="4.5" fill="var(--accent)" stroke="#fff" stroke-width="2"/><circle id="cdf-l" r="4.5" fill="#2a78d6" stroke="#fff" stroke-width="2"/></g>`;
    g += `<rect id="cdf-hit" x="${m.l}" y="${m.t}" width="${W - m.l - m.r}" height="${H - m.t - m.b}" fill="transparent"/>`;
    const el = $("ch-cdf");
    el.innerHTML = svgEl(W, H, g) + `<div class="legend-inline" aria-hidden="true"></div>`;
    const svg = el.querySelector("svg"), hit = el.querySelector("#cdf-hit"), hov = el.querySelector("#cdf-hover");
    hit.addEventListener("mousemove", (e) => {
      const r = svg.getBoundingClientRect(), vx = ((e.clientX - r.left) / r.width) * W;
      const i = Math.max(0, Math.min(xs.length - 1, Math.round(((vx - m.l) / (W - m.l - m.r)) * (xs.length - 1))));
      hov.style.display = "";
      el.querySelector("#cdf-vl").setAttribute("x1", x(xs[i])); el.querySelector("#cdf-vl").setAttribute("x2", x(xs[i]));
      el.querySelector("#cdf-a").setAttribute("cx", x(xs[i])); el.querySelector("#cdf-a").setAttribute("cy", y(c.cdf_any[i]));
      el.querySelector("#cdf-l").setAttribute("cx", x(xs[i])); el.querySelector("#cdf-l").setAttribute("cy", y(c.cdf_lpst[i]));
      showTip(`<b>Within ${xs[i].toFixed(2)} mi</b><br>Any listed site: ${pct(c.cdf_any[i], 1)}<br>Leaking tank: ${pct(c.cdf_lpst[i], 1)}`, e);
    });
    hit.addEventListener("mouseleave", () => { hov.style.display = "none"; hideTip(); });
  }

  // number of listings per random site
  function drawHist(c) {
    const W = cw("ch-hist", 560), H = 300, m = { l: 40, r: 8, t: 26, b: 40 }, bins = c.count_hist;
    const max = Math.max(...bins.map((b) => b[1])), top = Math.ceil(max * 10) / 10;
    const bw = (W - m.l - m.r) / bins.length, y = (v) => H - m.b - (v / top) * (H - m.t - m.b);
    let g = `<g class="grid">${niceTicks(top, 4).map((t) => `<line x1="${m.l}" x2="${W - m.r}" y1="${y(t)}" y2="${y(t)}"/>`).join("")}</g>`;
    g += `<g class="axis">${niceTicks(top, 4).map((t) => `<text x="${m.l - 8}" y="${y(t) + 4}" text-anchor="end">${pct(t)}</text>`).join("")}</g>`;
    bins.forEach(([lab, v], i) => {
      const x0 = m.l + i * bw + 3, w = bw - 6, h = y(0) - y(v);
      g += `<g data-tip="${attr(`<b>${lab} listing${lab === "1" ? "" : "s"}</b><br>${pct(v, 1)} of random sites`)}"><rect x="${m.l + i * bw}" y="${m.t}" width="${bw}" height="${H - m.t - m.b}" fill="transparent"/>
        <path d="${h > 0 ? `M${x0},${y(0)}v-${Math.max(0, h - 4)}a4,4 0 0 1 4,-4h${w - 8}a4,4 0 0 1 4,4v${Math.max(0, h - 4)}z` : ""}" fill="${i === 0 ? "#c4cbd0" : "var(--accent)"}"/>
        <text class="axis" x="${x0 + w / 2}" y="${H - m.b + 18}" text-anchor="middle" fill="var(--muted)" font-size="12">${lab}</text>
        ${v >= 0.04 ? `<text class="val" x="${x0 + w / 2}" y="${y(v) - 7}" text-anchor="middle">${pct(v)}</text>` : ""}</g>`;
    });
    g += `<line class="base" x1="${m.l}" x2="${W - m.r}" y1="${y(0)}" y2="${y(0)}"/>`;
    g += `<text class="lbl" x="${(W + m.l) / 2}" y="${H - 4}" text-anchor="middle">listings in the report</text>`;
    const el = $("ch-hist");
    el.innerHTML = svgEl(W, H, g);
    bindTips(el);
  }

  // share by database
  function drawDB(c) {
    const rows = ORDER.map((k) => ({ k, v: c.p_db[k] })).sort((a, b) => b.v[0] - a.v[0]);
    const W = cw("ch-db", 560), rowH = 34, L0 = 168, R0 = 56, H = rows.length * rowH + 4, top = Math.max(0.1, Math.ceil(rows[0].v[2] * 10) / 10);
    const x = (v) => L0 + (v / top) * (W - L0 - R0);
    let g = "";
    rows.forEach(({ k, v }, i) => {
      const y = i * rowH, bh = 12, by = y + (rowH - bh) / 2;
      const d = DB[k];
      g += `<g data-tip="${attr(`<b>${esc(d.label)}</b><br>${pct(v[0], 1)} of random sites <span class="t-sub">(95% CI ${pct(v[1], 1)}–${pct(v[2], 1)})</span><br>ASTM distance: ${d.astm_mi} mi, source ${d.source}`)}">
        <rect x="0" y="${y}" width="${W}" height="${rowH}" fill="transparent"/>
        <text class="lbl-ink" x="0" y="${by + 10}" style="font-weight:500">${esc(d.short)} <tspan fill="var(--muted)" font-size="11.5">${d.astm_mi} mi</tspan></text>
        <path d="${rounded(x(0), by, Math.max(2, x(v[0]) - x(0)), bh, 4)}" fill="var(--accent)"/>
        <text class="val" x="${Math.max(x(v[0]), x(v[2])) + 8}" y="${by + 10}">${v[0] < 0.01 && v[0] > 0 ? "<1%" : pct(v[0])}</text></g>`;
    });
    g += `<line class="base" x1="${x(0)}" x2="${x(0)}" y1="0" y2="${H}"/>`;
    const el = $("ch-db");
    el.innerHTML = svgEl(W, H, g);
    bindTips(el);
  }

  // Monte Carlo convergence: running estimate and 95 % band, log-x
  function drawConv(c) {
    const W = cw("ch-conv", 640), H = W < 500 ? 260 : 330, m = { l: 48, r: 16, t: 14, b: 40 }, pts = c.convergence;
    const n0 = Math.log10(pts[0][0]), n1 = Math.log10(pts[pts.length - 1][0]);
    const lo = Math.max(0, Math.floor((Math.min(...pts.map((p) => p[2])) - 0.02) * 20) / 20);
    const hi = Math.min(1, Math.ceil((Math.max(...pts.map((p) => p[3])) + 0.02) * 20) / 20);
    const x = (n) => m.l + ((Math.log10(n) - n0) / (n1 - n0)) * (W - m.l - m.r), y = (v) => H - m.b - ((v - lo) / (hi - lo)) * (H - m.t - m.b);
    const ticksY = []; for (let t = lo; t <= hi + 1e-9; t += (hi - lo) > 0.3 ? 0.1 : 0.05) ticksY.push(+t.toFixed(2));
    let g = `<g class="grid">${ticksY.map((t) => `<line x1="${m.l}" x2="${W - m.r}" y1="${y(t)}" y2="${y(t)}"/>`).join("")}</g>`;
    g += `<g class="axis">${ticksY.map((t) => `<text x="${m.l - 8}" y="${y(t) + 4}" text-anchor="end">${pct(t)}</text>`).join("")}`;
    g += [100, 1000, 10000, 100000].filter((n) => n >= pts[0][0] && n <= pts[pts.length - 1][0] * 1.001).map((n) => `<text x="${x(n)}" y="${H - m.b + 20}" text-anchor="middle">${fmt(n)}</text>`).join("") + "</g>";
    const band = pts.map((p, i) => `${i ? "L" : "M"}${x(p[0]).toFixed(1)},${y(p[3]).toFixed(1)}`).join("") + pts.slice().reverse().map((p) => `L${x(p[0]).toFixed(1)},${y(p[2]).toFixed(1)}`).join("") + "Z";
    g += `<path d="${band}" fill="var(--accent-soft)"/>`;
    g += `<line x1="${m.l}" x2="${W - m.r}" y1="${y(c.p_any[0])}" y2="${y(c.p_any[0])}" stroke="var(--ink-2)" stroke-dasharray="3 4"/>`;
    g += `<path d="${pts.map((p, i) => `${i ? "L" : "M"}${x(p[0]).toFixed(1)},${y(p[1]).toFixed(1)}`).join("")}" fill="none" stroke="var(--accent)" stroke-width="2" stroke-linejoin="round"/>`;
    g += `<text class="lbl" x="${(W + m.l) / 2}" y="${H - 4}" text-anchor="middle">random sites simulated</text>`;
    g += `<g id="cv-hover" style="display:none"><line id="cv-vl" y1="${m.t}" y2="${H - m.b}" stroke="var(--ink)"/><circle id="cv-c" r="4.5" fill="var(--accent)" stroke="#fff" stroke-width="2"/></g>`;
    g += `<rect id="cv-hit" x="${m.l}" y="${m.t}" width="${W - m.l - m.r}" height="${H - m.t - m.b}" fill="transparent"/>`;
    const el = $("ch-conv");
    el.innerHTML = svgEl(W, H, g);
    const svg = el.querySelector("svg"), hov = el.querySelector("#cv-hover");
    el.querySelector("#cv-hit").addEventListener("mousemove", (e) => {
      const r = svg.getBoundingClientRect(), vx = ((e.clientX - r.left) / r.width) * W;
      let best = 0; pts.forEach((p, i) => { if (Math.abs(x(p[0]) - vx) < Math.abs(x(pts[best][0]) - vx)) best = i; });
      const p = pts[best];
      hov.style.display = "";
      ["x1", "x2"].forEach((a) => el.querySelector("#cv-vl").setAttribute(a, x(p[0])));
      el.querySelector("#cv-c").setAttribute("cx", x(p[0])); el.querySelector("#cv-c").setAttribute("cy", y(p[1]));
      showTip(`<b>After ${fmt(p[0])} sites</b><br>Estimate ${pct(p[1], 1)}<br><span class="t-sub">95% CI ${pct(p[2], 1)}–${pct(p[3], 1)} (±${((p[3] - p[2]) * 50).toFixed(1)} pts)</span>`, e);
    });
    el.querySelector("#cv-hit").addEventListener("mouseleave", () => { hov.style.display = "none"; hideTip(); });
  }

  function drawFacts(c) {
    const recs = Object.values(c.records_in_city).reduce((a, b) => a + b, 0);
    const lead = c.p_db.LPST[0] / c.p_any[0];
    $("detail-lede").innerHTML = `Leaking petroleum tanks alone explain most of it: they put <strong>${pct(c.p_db.LPST[0])}</strong> of ${c.name} inside a ½-mile search radius, so ${pct(Math.min(1, lead))} of the flagged area has at least one tank case. Open, unresolved tank cases reach ${pct(c.p_open_lpst[0], 1)} of the city.`;
    $("facts").innerHTML = [
      ["Average listings per site", c.mean_listings.toFixed(1), ""],
      ["Listed sites inside city limits", fmt(recs), ""],
      ["Listed sites per square mile", c.density_per_sqmi.toFixed(1), ""],
      ["Busiest half-mile hexagon", fmt(c.peak_hex[2]), " listings"],
    ].map(([k, v, s]) => `<div><dt>${k}</dt><dd>${v}<small>${s}</small></dd></div>`).join("");
  }

  function drawTables() {
    let h = `<table><caption>All cities</caption><thead><tr><th>City</th><th>Land area (sq mi)</th><th>Share with ≥ 1 listing</th><th>95% CI</th><th>Avg. listings</th><th>Leaking tanks ½ mi</th><th>Open tank case ½ mi</th></tr></thead><tbody>`;
    S.cities.forEach((c) => (h += `<tr><td>${c.name}</td><td>${fmt(c.area_sqmi)}</td><td>${pct(c.p_any[0], 1)}</td><td>${pct(c.p_any[1], 1)}–${pct(c.p_any[2], 1)}</td><td>${c.mean_listings.toFixed(2)}</td><td>${pct(c.p_db.LPST[0], 1)}</td><td>${pct(c.p_open_lpst[0], 1)}</td></tr>`));
    h += `</tbody></table><table><caption>Share of random sites with ≥ 1 record, by database</caption><thead><tr><th>Database (ASTM distance)</th>${S.cities.map((c) => `<th>${c.name}</th>`).join("")}</tr></thead><tbody>`;
    ORDER.forEach((k) => (h += `<tr><td>${esc(DB[k].label)} (${DB[k].astm_mi} mi)</td>${S.cities.map((c) => `<td>${pct(c.p_db[k][0], 1)}</td>`).join("")}</tr>`));
    h += `</tbody></table>`;
    $("tables").innerHTML = h;
    $("sources").innerHTML = "Data: " + Object.entries(S.sources).map(([k, v]) => `${esc(k)} (downloaded ${v})`).join("; ") + `. ${fmt(S.total_points)} random sites in total, seed ${S.settings.seed}.`;
    $("m-n").textContent = fmt(S.settings.points_per_city);
    $("m-seed").textContent = S.settings.seed;
    const v = S.validation;
    $("verified").innerHTML = v ? `<strong>Checked against the source.</strong> At ${v.total / 3} spots (the busiest hexagon and two random sites per city), the counts for leaking tanks, voluntary cleanups and dry cleaners were compared with counts made by TCEQ's own map server: ${v.identical} of ${v.total} identical.` : "";
  }

  // ------------------------------------------------------------------ city switching
  const loaded = {};
  function loadCity(id) {
    if (window.CITY_DATA && window.CITY_DATA[id]) return Promise.resolve(window.CITY_DATA[id]);
    if (!loaded[id]) loaded[id] = new Promise((res, rej) => {
      const s = document.createElement("script");
      s.src = `data/${id}.js?v=${S.version}`;
      s.onload = () => res(window.CITY_DATA[id]);
      s.onerror = rej;
      document.head.appendChild(s);
    });
    return loaded[id];
  }

  // Frame a city: zoom computed by hand and clamped, so a container measured mid-layout
  // can never send the map to street level. Asymmetric padding keeps the city clear of the panels.
  function fitCity(b) {
    const el = $("map"), W = el.clientWidth || 1000, H = el.clientHeight || 620;
    const mid = W > 720, box = el.getBoundingClientRect();
    const pad = { l: 12, r: 12, t: 30, b: mid ? 80 : 30 };
    if (mid) {  // keep the city clear of the floating panel (left) and the layer box (right)
      pad.l = document.querySelector(".hero-panel").getBoundingClientRect().right - box.left + 16;
      pad.r = box.right - document.querySelector(".layer-box").getBoundingClientRect().left + 16;
      if (W - pad.l - pad.r < 320) pad.r = 30;
      if (W - pad.l - pad.r < 320) pad.l = 30;
    }
    const availW = Math.max(200, W - pad.l - pad.r), availH = Math.max(200, H - pad.t - pad.b);
    const p0 = map.project(b.getNorthWest(), 0), p1 = map.project(b.getSouthEast(), 0);
    const z = Math.log2(Math.min(availW / Math.max(1e-9, p1.x - p0.x), availH / Math.max(1e-9, p1.y - p0.y)));
    const zoom = Math.max(7, Math.min(12.5, Math.floor((isFinite(z) ? z : 9) * 4) / 4));
    const c = map.project(b.getCenter(), zoom).subtract(L.point((pad.l - pad.r) / 2, (pad.t - pad.b) / 2));
    map.setView(map.unproject(c, zoom), zoom, { animate: false });
  }

  function selectCity(id) {
    current = id;
    const c = cityById[id];
    document.querySelectorAll(".city-tabs button").forEach((b) => b.setAttribute("aria-pressed", b.dataset.city === id));
    $("h-city").textContent = c.name;
    document.querySelectorAll(".h-city2").forEach((e) => (e.textContent = c.name));
    $("h-pct").textContent = pct(c.p_any[0]);
    $("h-n").textContent = fmt(c.n);
    drawRanking(); drawCDF(c); drawHist(c); drawDB(c); drawConv(c); drawFacts(c);
    loadCity(id).then((d) => {
      if (current !== id) return;
      const b = L.latLngBounds(d.boundary.flat());
      map.invalidateSize();
      fitCity(b);
      buildLayers(c, d);
      waffle(d);
      rain(d);
    });
    if (history.replaceState) history.replaceState(null, "", "#" + id);
  }

  $("city-tabs").innerHTML = S.cities.map((c) => `<button type="button" data-city="${c.id}" aria-pressed="false">${c.name}</button>`).join("");
  $("city-tabs").addEventListener("click", (e) => { const b = e.target.closest("button"); if (b) selectCity(b.dataset.city); });
  drawTables();
  const start = location.hash.slice(1);
  selectCity(cityById[start] ? start : S.cities[0].id);
  let rT, lastW = window.innerWidth; window.addEventListener("resize", () => { clearTimeout(rT); rT = setTimeout(() => { map.invalidateSize(); if (window.innerWidth !== lastW) { lastW = window.innerWidth; const c = cityById[current]; drawRanking(); drawCDF(c); drawHist(c); drawDB(c); drawConv(c); } }, 150); });
})();
