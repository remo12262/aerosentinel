/* AEROSENTINEL frontend logic — vanilla JS, no build step */
(function () {
  "use strict";

  const $ = (id) => document.getElementById(id);

  // ---------- UTC clock ----------
  function tickClock() {
    const now = new Date();
    $("utc-clock").textContent =
      now.toISOString().slice(11, 19) + " UTC \u00b7 " + now.toISOString().slice(0, 10);
  }
  tickClock();
  setInterval(tickClock, 1000);

  // ---------- helpers ----------
  async function api(path, options) {
    const res = await fetch(path, options);
    let data = null;
    try { data = await res.json(); } catch (_) { /* noop */ }
    if (!res.ok) {
      const msg = (data && data.detail) ? data.detail : ("HTTP " + res.status);
      throw new Error(msg);
    }
    return data;
  }

  function renderMarkdown(el, text) {
    if (window.marked) {
      el.innerHTML = window.marked.parse(text);
    } else {
      el.textContent = text;
    }
  }

  function fmtDate(iso) {
    if (!iso) return "n/a";
    return iso.slice(0, 16).replace("T", " ");
  }

  const CAT_LABELS = {
    cyber: "Cyber",
    aviation_safety: "Aviation Safety",
    travel_advisory: "Travel Advisory",
    geopolitical: "Geopolitical",
    humanitarian: "Humanitarian",
  };

  // ---------- health / status strip ----------
  async function loadHealth() {
    try {
      const h = await api("/api/health");
      $("stat-items").textContent = h.items_count;
      $("stat-sources").textContent = h.sources_configured;
      $("stat-lastfetch").textContent = h.last_fetch ? fmtDate(h.last_fetch) : "never";
    } catch (e) {
      $("sys-status").innerHTML = '<span class="dot" style="background:var(--danger)"></span>DEGRADED';
    }
  }

  // ---------- feed ----------
  let currentCategory = "all";

  async function loadFeed() {
    const q = encodeURIComponent($("feed-search").value.trim());
    const data = await api(`/api/items?category=${currentCategory}&q=${q}&limit=120`);
    const feed = $("feed");
    feed.innerHTML = "";
    if (!data.items.length) {
      feed.innerHTML = '<div class="empty-state">No intelligence items match. ' +
        'Run <strong>REFRESH SOURCES</strong> or adjust filters.</div>';
      return;
    }
    for (const item of data.items) {
      const div = document.createElement("div");
      div.className = "item b-" + item.category;
      const a = document.createElement("a");
      a.href = item.link;
      a.target = "_blank";
      a.rel = "noopener noreferrer";
      a.textContent = item.title;
      const title = document.createElement("h3");
      title.className = "item-title";
      title.appendChild(a);

      const meta = document.createElement("div");
      meta.className = "item-meta";
      meta.innerHTML =
        `<span class="badge badge-${item.category}">${CAT_LABELS[item.category] || item.category}</span>` +
        `<span class="item-source">${item.source_name}</span>` +
        `<span class="item-date">${fmtDate(item.published_at || item.fetched_at)}</span>`;

      div.appendChild(meta);
      div.appendChild(title);
      if (item.summary) {
        const p = document.createElement("p");
        p.className = "item-summary";
        p.textContent = item.summary;
        div.appendChild(p);
      }
      feed.appendChild(div);
    }
  }

  document.querySelectorAll(".tab").forEach((tab) => {
    tab.addEventListener("click", () => {
      document.querySelectorAll(".tab").forEach((t) => t.classList.remove("active"));
      tab.classList.add("active");
      currentCategory = tab.dataset.cat;
      loadFeed();
    });
  });

  let searchTimer = null;
  $("feed-search").addEventListener("input", () => {
    clearTimeout(searchTimer);
    searchTimer = setTimeout(loadFeed, 350);
  });

  // ---------- refresh sources ----------
  $("btn-refresh").addEventListener("click", async () => {
    const btn = $("btn-refresh");
    btn.disabled = true;
    btn.textContent = "COLLECTING\u2026";
    const reportEl = $("refresh-report");
    reportEl.hidden = true;
    try {
      const r = await api("/api/refresh", { method: "POST" });
      reportEl.innerHTML = r.report.map((s) =>
        s.status === "ok"
          ? `<span class="src-ok">\u25cf ${s.name}: +${s.new_items}</span>`
          : `<span class="src-err">\u25cf ${s.name}: ERROR</span>`
      ).join("");
      reportEl.hidden = false;
      await loadHealth();
      await loadFeed();
    } catch (e) {
      reportEl.innerHTML = `<span class="src-err">Collection failed: ${e.message}</span>`;
      reportEl.hidden = false;
    } finally {
      btn.disabled = false;
      btn.textContent = "REFRESH SOURCES";
    }
  });

  // ---------- daily briefing ----------
  $("btn-briefing").addEventListener("click", async () => {
    const btn = $("btn-briefing");
    const errEl = $("briefing-error");
    errEl.hidden = true;
    btn.disabled = true;
    btn.textContent = "ANALYZING\u2026";
    try {
      const b = await api("/api/briefing", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ access_code: $("briefing-code").value }),
      });
      $("briefing-meta").textContent =
        `DAILY BRIEFING \u00b7 ${fmtDate(b.created_at)} \u00b7 ${b.model_used}`;
      renderMarkdown($("briefing-content"), b.content);
      $("briefing-output").hidden = false;
      loadArchive();
    } catch (e) {
      errEl.textContent = e.message;
      errEl.hidden = false;
    } finally {
      btn.disabled = false;
      btn.textContent = "GENERATE BRIEFING";
    }
  });

  // ---------- event assessment ----------
  $("btn-assessment").addEventListener("click", async () => {
    const btn = $("btn-assessment");
    const errEl = $("assessment-error");
    errEl.hidden = true;
    btn.disabled = true;
    btn.textContent = "ANALYZING\u2026";
    try {
      const b = await api("/api/assessment", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          access_code: $("ev-code").value,
          event_name: $("ev-name").value,
          location: $("ev-location").value,
          date: $("ev-date").value,
          notes: $("ev-notes").value,
        }),
      });
      $("assessment-meta").textContent =
        `THREAT ASSESSMENT \u00b7 ${fmtDate(b.created_at)} \u00b7 ${b.model_used}`;
      renderMarkdown($("assessment-content"), b.content);
      $("assessment-output").hidden = false;
      loadArchive();
    } catch (e) {
      errEl.textContent = e.message;
      errEl.hidden = false;
    } finally {
      btn.disabled = false;
      btn.textContent = "GENERATE ASSESSMENT";
    }
  });

  // ---------- copy buttons ----------
  function bindCopy(btnId, contentId) {
    $(btnId).addEventListener("click", async () => {
      try {
        await navigator.clipboard.writeText($(contentId).innerText);
        $(btnId).textContent = "Copied";
        setTimeout(() => { $(btnId).textContent = "Copy"; }, 1500);
      } catch (_) { /* clipboard unavailable */ }
    });
  }
  bindCopy("btn-copy-briefing", "briefing-content");
  bindCopy("btn-copy-assessment", "assessment-content");

  // ---------- archive ----------
  async function loadArchive() {
    try {
      const data = await api("/api/briefings?limit=10");
      const el = $("archive");
      el.innerHTML = "";
      if (!data.briefings.length) {
        el.innerHTML = '<div class="empty-state">No briefings generated yet.</div>';
        return;
      }
      for (const b of data.briefings) {
        const div = document.createElement("div");
        div.className = "archive-item";
        const type = b.briefing_type === "daily" ? "DAILY BRIEFING" : "THREAT ASSESSMENT";
        div.innerHTML = `<div class="meta"><span class="type">${type}</span> \u00b7 ${fmtDate(b.created_at)}</div>` +
          `<div class="meta">${(b.input_context || "").slice(0, 90)}</div>`;
        div.addEventListener("click", () => {
          if (b.briefing_type === "daily") {
            $("briefing-meta").textContent = `DAILY BRIEFING \u00b7 ${fmtDate(b.created_at)} \u00b7 ${b.model_used}`;
            renderMarkdown($("briefing-content"), b.content);
            $("briefing-output").hidden = false;
            $("briefing-output").scrollIntoView({ behavior: "smooth", block: "start" });
          } else {
            $("assessment-meta").textContent = `THREAT ASSESSMENT \u00b7 ${fmtDate(b.created_at)} \u00b7 ${b.model_used}`;
            renderMarkdown($("assessment-content"), b.content);
            $("assessment-output").hidden = false;
            $("assessment-output").scrollIntoView({ behavior: "smooth", block: "start" });
          }
        });
        el.appendChild(div);
      }
    } catch (_) { /* archive is non-critical */ }
  }

  // ---------- init ----------
  loadHealth();
  loadFeed();
  loadArchive();
})();
