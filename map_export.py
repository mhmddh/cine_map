"""Write the cinema map: one HTML page that opens in any browser.

Each circle is a cinema. Click it to see its movies, dates and times (each time
links to the booking page). The sidebar searches a movie and filters by date,
time and language. No server is needed: the data is stored inside the page;
only the map library (Leaflet) and the map background load from the internet.
"""

import json
from datetime import datetime
from zoneinfo import ZoneInfo


def has_position(cinema):
    return cinema.get("latitude") is not None and cinema.get("longitude") is not None


def export_map(cinemas, movies, showtimes, path):
    """Write the map page and return how many cinemas are placed on the map."""
    placed = [c for c in cinemas if has_position(c)]
    cinema_index = {c["_id"]: i for i, c in enumerate(placed)}

    kept = [s for s in showtimes if s["cinema_id"] in cinema_index]
    used_movies = {s["movie_id"] for s in kept}
    shown_movies = [m for m in movies if m["_id"] in used_movies]
    movie_index = {m["_id"]: i for i, m in enumerate(shown_movies)}
    kept = sorted(
        (s for s in kept if s["movie_id"] in movie_index),
        key=lambda s: (s["date"], s["time"]),
    )
    dates = sorted({s["date"] for s in kept})
    date_index = {d: i for i, d in enumerate(dates)}

    # Short lists instead of dicts keep the page small (~30,000 showtimes).
    data = {
        "generated": datetime.now(ZoneInfo("Europe/Paris")).strftime("%d/%m/%Y %H:%M"),
        "cinemas": [
            [c["name"], c.get("address"), c.get("city"), c.get("postal_code"),
             c["latitude"], c["longitude"]]
            for c in placed
        ],
        "movies": [
            [m["title"], m.get("original_title"), m.get("duration_minutes"),
             m.get("genre"), m.get("poster_url")]
            for m in shown_movies
        ],
        "dates": dates,
        "showtimes": [
            [cinema_index[s["cinema_id"]], movie_index[s["movie_id"]], date_index[s["date"]],
             s["time"], s.get("language") or "", s.get("format") or "", s.get("booking_url") or ""]
            for s in kept
        ],
        "missing": sorted(c["name"] or c["_id"] for c in cinemas if not has_position(c)),
    }
    # "<" never appears in JSON syntax, only inside strings, so escaping it
    # keeps the data from ever closing the <script> tag that holds it.
    payload = json.dumps(data, ensure_ascii=False, separators=(",", ":")).replace("<", "\\u003c")

    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(TEMPLATE.replace("__DATA__", payload), encoding="utf-8")
    return len(placed)


TEMPLATE = r"""<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>Where to watch? Cinemas in Paris & Île-de-France</title>
<link rel="stylesheet" href="https://unpkg.com/leaflet@1.9.4/dist/leaflet.css"
      integrity="sha256-p4NxAoJBhIIN+hmNHrzRCf9tD/miZyoHS5obTRR9BMY=" crossorigin="">
<script src="https://unpkg.com/leaflet@1.9.4/dist/leaflet.js"
        integrity="sha256-20nQCchB9co0qIjJZRGuk2/Z9VM+kNiyxNV1lvTlZBo=" crossorigin=""></script>
<style>
  * { box-sizing: border-box; }
  [hidden] { display: none !important; }
  html, body { margin: 0; height: 100%; }
  body { display: flex; font: 14px/1.4 system-ui, -apple-system, "Segoe UI", Roboto, sans-serif; color: #1f2328; }
  #side { width: 340px; flex: none; display: flex; flex-direction: column; background: #fafafa; border-right: 1px solid #ddd; }
  #filters { padding: 14px; border-bottom: 1px solid #e3e3e3; }
  h1 { font-size: 17px; margin: 0 0 2px; }
  .muted { color: #6a737d; font-size: 12px; }
  label { display: block; margin: 10px 0 3px; font-size: 12px; font-weight: 600; color: #444; }
  input, select, button { width: 100%; padding: 6px 8px; font: inherit; background: #fff; border: 1px solid #ccc; border-radius: 6px; }
  .row { display: flex; gap: 8px; }
  .row > div { flex: 1; }
  button { margin-top: 12px; cursor: pointer; background: #f0f0f0; }
  button:hover { background: #e4e4e4; }
  #stats { margin-top: 10px; font-weight: 600; }
  #card { display: flex; gap: 10px; padding: 10px 14px; border-bottom: 1px solid #e3e3e3; }
  #card img { width: 60px; border-radius: 4px; }
  #list-title { padding: 8px 14px 4px; }
  #list { flex: 1; overflow-y: auto; margin: 0; padding: 0; list-style: none; }
  #list li { display: flex; justify-content: space-between; gap: 8px; padding: 7px 14px; border-bottom: 1px solid #eee; cursor: pointer; }
  #list li:hover { background: #fdeef3; }
  #list small { display: block; color: #6a737d; }
  .count { color: #d6336c; font-weight: 600; white-space: nowrap; }
  #missing { padding: 8px 14px; }
  #map { flex: 1; }
  .popup { max-height: 340px; overflow-y: auto; padding-right: 4px; }
  .popup h3 { margin: 0 0 2px; font-size: 15px; }
  .movie { margin-top: 9px; }
  .day { margin: 2px 0; }
  .day .d { display: inline-block; width: 82px; color: #6a737d; font-size: 12px; }
  .t { display: inline-block; margin: 2px 3px 2px 0; padding: 1px 6px; border-radius: 4px; background: #fdeef3; color: #a61e4d; font-size: 12px; text-decoration: none; }
  a.t:hover { background: #d6336c; color: #fff; }
  .t small { opacity: .75; }
  .leaflet-bar a.locate { font-size: 16px; cursor: pointer; }
  .leaflet-bar a.locate.busy { opacity: .5; cursor: progress; }
  #where { margin-top: 6px; }
  @media (max-width: 700px) {
    body { flex-direction: column; }
    #side { width: auto; height: 45vh; border-right: 0; border-bottom: 1px solid #ddd; }
  }
</style>
</head>
<body>
<aside id="side">
  <div id="filters">
    <h1>Where to watch? Paris & Île-de-France</h1>
    <div class="muted" id="generated"></div>
    <label for="q">Movie</label>
    <input id="q" list="titles" placeholder="Search a movie…" autocomplete="off">
    <datalist id="titles"></datalist>
    <label for="date">Date</label>
    <select id="date"></select>
    <div class="row">
      <div><label for="from">From</label><input id="from" type="time"></div>
      <div><label for="to">To</label><input id="to" type="time"></div>
    </div>
    <label for="lang">Language</label>
    <select id="lang"><option value="">All languages</option></select>
    <button id="reset" type="button">Reset filters</button>
    <div id="stats"></div>
    <div id="where" class="muted"></div>
  </div>
  <div id="card" hidden></div>
  <div id="list-title" class="muted">Cinemas, by number of showtimes. Click one to see it on the map.</div>
  <ul id="list"></ul>
  <div id="missing" class="muted"></div>
</aside>
<div id="map"></div>

<script id="data" type="application/json">__DATA__</script>
<script>
const $ = id => document.getElementById(id);

if (!window.L) {
  document.body.innerHTML = '<p style="padding:20px">This page needs an internet connection to load the map.</p>';
} else {
  start();
}

function start() {
  // cinema: [name, address, city, postal code, latitude, longitude]
  // movie: [title, original title, duration, genre, poster]
  // showtime: [cinema, movie, date, "HH:MM", language, format, booking url]
  const DATA = JSON.parse($("data").textContent);
  const C = DATA.cinemas, M = DATA.movies, D = DATA.dates, S = DATA.showtimes;
  const PARIS = [48.8566, 2.3522];
  const LANGS = { VF: "VF (French)", VO: "VO (original)", VOSTFR: "VOSTFR (original, subtitles)" };

  const esc = v => String(v ?? "").replace(/[&<>"']/g, ch =>
    ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" })[ch]);
  const norm = v => String(v ?? "").normalize("NFD").replace(/[\u0300-\u036f]/g, "").toLowerCase().trim();
  const safeUrl = u => (/^https?:\/\//i.test(u || "") ? u : "");
  const dayLabel = iso => new Date(iso + "T12:00:00")
    .toLocaleDateString("en-GB", { weekday: "short", day: "numeric", month: "short" });
  const plural = (n, word) => `${n} ${word}${n > 1 ? "s" : ""}`;

  // ---- filters
  const pad = n => String(n).padStart(2, "0");
  const now = new Date();
  const today = `${now.getFullYear()}-${pad(now.getMonth() + 1)}-${pad(now.getDate())}`;
  // Showtimes that started while the page was left open are hidden too.
  const nowKey = () => { const t = new Date(); return `${today} ${pad(t.getHours())}:${pad(t.getMinutes())}`; };
  const firstDay = D.findIndex(d => d >= today);
  const defaultDate = firstDay >= 0 ? String(firstDay) : "";

  $("generated").textContent = `Upcoming showtimes from messeances.fr, updated ${DATA.generated}`;
  $("titles").innerHTML = [...new Set(M.map(m => m[0]))].sort((a, b) => a.localeCompare(b, "fr"))
    .map(t => `<option value="${esc(t)}">`).join("");
  $("date").innerHTML = '<option value="">All dates</option>' + D.map((d, i) => d < today ? "" :
    `<option value="${i}">${d === today ? "Today, " : ""}${esc(dayLabel(d))}</option>`).join("");
  $("date").value = defaultDate;
  $("lang").innerHTML += [...new Set(S.map(s => s[4]).filter(Boolean))].sort()
    .map(l => `<option value="${esc(l)}">${esc(LANGS[l] || l)}</option>`).join("");
  $("missing").textContent = DATA.missing.length ? "Not on the map (no location): " + DATA.missing.join(", ") : "";

  const keys = M.map(m => norm(m[0]) + " | " + norm(m[1]));

  // Movies matching the search box: exact title first (e.g. picked from the list), else partial.
  function searchMovies() {
    const q = norm($("q").value);
    if (!q) return null;
    const exact = [], partial = [];
    M.forEach((m, i) => {
      if (norm(m[0]) === q || norm(m[1]) === q) exact.push(i);
      else if (keys[i].includes(q)) partial.push(i);
    });
    return { ids: new Set(exact.length ? exact : partial), exact: exact.length > 0 };
  }

  // ---- map
  const map = L.map("map").setView(PARIS, 11);
  // Esri's gray map: works even when the page is opened from disk (OpenStreetMap blocks that)
  L.tileLayer("https://server.arcgisonline.com/ArcGIS/rest/services/Canvas/World_Light_Gray_Base/MapServer/tile/{z}/{y}/{x}", {
    maxZoom: 16,
    attribution: "Tiles &copy; Esri &mdash; Esri, DeLorme, NAVTEQ",
  }).addTo(map);
  const layer = L.layerGroup().addTo(map);
  const markers = new Map();
  let byCinema = new Map();   // cinema -> its showtimes that match the filters

  // ---- the visitor's location (asked only when they click the button)
  const me = L.layerGroup().addTo(map);   // kept apart so update() never clears it
  let here = null;                        // L.LatLng once found
  const metres = ci => here ? here.distanceTo([C[ci][4], C[ci][5]]) : null;
  const distLabel = ci => {
    const d = metres(ci);
    return d === null ? "" : d < 1000 ? `${Math.round(d / 10) * 10} m` : `${(d / 1000).toFixed(1)} km`;
  };

  const locateBtn = (() => {
    const Locate = L.Control.extend({
      options: { position: "topleft" },
      onAdd() {
        const box = L.DomUtil.create("div", "leaflet-bar leaflet-control");
        const a = L.DomUtil.create("a", "locate", box);
        a.href = "#"; a.title = "Show my location"; a.setAttribute("role", "button");
        a.setAttribute("aria-label", "Show my location"); a.textContent = "📍";
        L.DomEvent.disableClickPropagation(box);
        L.DomEvent.on(a, "click", e => { L.DomEvent.preventDefault(e); locate(); });
        return box;
      },
    });
    const control = new Locate().addTo(map);
    return control.getContainer().querySelector("a");
  })();

  function locate() {
    if (!navigator.geolocation) { $("where").textContent = "Your browser cannot share its location."; return; }
    locateBtn.classList.add("busy");
    $("where").textContent = "Finding your location…";
    map.locate({ enableHighAccuracy: true, timeout: 15000, maximumAge: 60000 });
  }

  map.on("locationfound", e => {
    locateBtn.classList.remove("busy");
    here = e.latlng;
    me.clearLayers();
    L.circle(here, { radius: e.accuracy, color: "#1a73e8", weight: 1, fillOpacity: 0.08, interactive: false }).addTo(me);
    L.circleMarker(here, { radius: 7, color: "#fff", weight: 2, fillColor: "#1a73e8", fillOpacity: 1 })
      .bindTooltip("You are here", { direction: "top" }).addTo(me);
    update(false);
    // Show the visitor and the nearest cinema that matches the filters.
    let nearest = null;
    for (const ci of markers.keys()) if (nearest === null || metres(ci) < metres(nearest)) nearest = ci;
    if (nearest === null) {
      map.setView(here, 14);
      $("where").textContent = "Showing your location.";
    } else {
      map.fitBounds(L.latLngBounds([here, markers.get(nearest).getLatLng()]).pad(0.3), { maxZoom: 15 });
      $("where").textContent = `Nearest cinema: ${C[nearest][0]} (${distLabel(nearest)}).`;
    }
  });

  map.on("locationerror", e => {
    locateBtn.classList.remove("busy");
    $("where").textContent = e.code === 1
      ? "Location blocked. Allow it for this site in your browser to see the cinemas near you."
      : "Could not find your location. Please try again.";
  });

  function update(fitToMovie) {
    map.closePopup();
    const found = searchMovies();
    const day = $("date").value === "" ? -1 : Number($("date").value);
    const from = $("from").value, to = $("to").value, lang = $("lang").value;

    byCinema = new Map();
    const movieIds = new Set();
    let count = 0;
    const current = nowKey();
    for (const s of S) {
      if (D[s[2]] + " " + s[3] < current) continue;   // already started
      if ((day >= 0 && s[2] !== day) || (found && !found.ids.has(s[1])) ||
          (from && s[3] < from) || (to && s[3] > to) || (lang && s[4] !== lang)) continue;
      if (!byCinema.has(s[0])) byCinema.set(s[0], []);
      byCinema.get(s[0]).push(s);
      movieIds.add(s[1]);
      count++;
    }

    layer.clearLayers();
    markers.clear();
    for (const [ci, rows] of byCinema) {
      const c = C[ci];
      const films = new Set(rows.map(r => r[1])).size;
      const marker = L.circleMarker([c[4], c[5]], {
        radius: Math.min(18, 5 + Math.sqrt(rows.length)),
        color: "#fff", weight: 1.5, fillColor: "#d6336c", fillOpacity: 0.85,
      })
        .bindTooltip(`<b>${esc(c[0])}</b><br>${plural(films, "movie")}, ${plural(rows.length, "showtime")}` +
                     (here ? `<br>${distLabel(ci)} away` : ""),
                     { direction: "top" })
        .bindPopup(() => popup(ci), { maxWidth: 360, minWidth: 240 })
        .addTo(layer);
      markers.set(ci, marker);
    }

    $("stats").textContent = count
      ? `${plural(count, "showtime")} · ${plural(byCinema.size, "cinema")} · ${plural(movieIds.size, "movie")}`
      : "No showtimes match these filters.";
    showList();
    showCard(found);
    if (fitToMovie && found && found.exact && markers.size) {
      map.fitBounds(L.latLngBounds([...markers.values()].map(m => m.getLatLng())).pad(0.2), { maxZoom: 14 });
    }
  }

  // Popup of one cinema: each movie, then one line per date with its times.
  function popup(ci) {
    const c = C[ci];
    const films = new Map();
    for (const s of byCinema.get(ci) || []) {
      if (!films.has(s[1])) films.set(s[1], new Map());
      const days = films.get(s[1]);
      if (!days.has(s[2])) days.set(s[2], []);
      days.get(s[2]).push(s);
    }
    const oneDay = $("date").value !== "";
    const place = [c[1], [c[3], c[2]].filter(Boolean).join(" ")].filter(Boolean).join(", ");
    let html = `<div class="popup"><h3>${esc(c[0])}</h3><div class="muted">${esc(place)}` +
               (here ? ` · ${distLabel(ci)} away` : "") + "</div>";
    const order = [...films.keys()].sort((a, b) => M[a][0].localeCompare(M[b][0], "fr"));
    for (const mi of order) {
      const m = M[mi];
      html += `<div class="movie"><b>${esc(m[0])}</b>${m[2] ? ` <span class="muted">${m[2]} min</span>` : ""}`;
      for (const [di, rows] of films.get(mi)) {
        html += '<div class="day">' + (oneDay ? "" : `<span class="d">${esc(dayLabel(D[di]))}</span>`) +
                rows.map(timeChip).join("") + "</div>";
      }
      html += "</div>";
    }
    return html + "</div>";
  }

  function timeChip(s) {
    const extra = [s[4], s[5] && s[5] !== "2D" ? s[5] : ""].filter(Boolean).join(" ");
    const label = `${esc(s[3])}${extra ? ` <small>${esc(extra)}</small>` : ""}`;
    const url = safeUrl(s[6]);
    return url
      ? `<a class="t" href="${esc(url)}" target="_blank" rel="noopener" title="Book">${label}</a>`
      : `<span class="t">${label}</span>`;
  }

  function showList() {
    // Nearest first once the visitor shared their location, else most showtimes first.
    const items = [...byCinema].sort((a, b) =>
      (here ? metres(a[0]) - metres(b[0]) : b[1].length - a[1].length) ||
      C[a[0]][0].localeCompare(C[b[0]][0], "fr"));
    $("list-title").textContent = here
      ? "Cinemas, nearest first. Click one to see it on the map."
      : "Cinemas, by number of showtimes. Click one to see it on the map.";
    $("list").innerHTML = items.map(([ci, rows]) =>
      `<li data-ci="${ci}"><span>${esc(C[ci][0])}<small>${esc(C[ci][3])} ${esc(C[ci][2])}` +
      (here ? ` · ${distLabel(ci)}` : "") + `</small></span>` +
      `<span class="count">${rows.length}</span></li>`).join("");
  }

  // Poster and details when the search points to exactly one movie.
  function showCard(found) {
    const card = $("card");
    if (!found || found.ids.size !== 1) { card.hidden = true; return; }
    const m = M[[...found.ids][0]];
    const poster = safeUrl(m[4]);
    const details = [m[2] ? m[2] + " min" : "", m[3] || ""].filter(Boolean).join(" · ");
    card.innerHTML = (poster ? `<img src="${esc(poster)}" alt="">` : "") +
      `<div><b>${esc(m[0])}</b>` +
      (m[1] && m[1] !== m[0] ? `<div class="muted">${esc(m[1])}</div>` : "") +
      `<div class="muted">${esc(details)}</div></div>`;
    card.hidden = false;
  }

  $("list").addEventListener("click", e => {
    const li = e.target.closest("li");
    const marker = li && markers.get(Number(li.dataset.ci));
    if (!marker) return;
    map.setView(marker.getLatLng(), Math.max(map.getZoom(), 14), { animate: false });
    marker.openPopup();
  });
  $("q").addEventListener("input", () => update(true));
  $("from").addEventListener("input", () => update(false));
  $("to").addEventListener("input", () => update(false));
  $("date").addEventListener("change", () => update(false));
  $("lang").addEventListener("change", () => update(false));
  $("reset").addEventListener("click", () => {
    $("q").value = $("from").value = $("to").value = $("lang").value = "";
    $("date").value = defaultDate;
    map.setView(PARIS, 11);
    update(false);
  });

  update(false);
}
</script>
</body>
</html>
"""
