/* TTSD K-5 Audit Website Controller (Zero CDN / Offline Safe) */
(function () {
  var NAV_PAGES = [
    { href: "index.html", label: "Overview" },
    { href: "forecast.html", label: "Forecast" },
    { href: "handover.html", label: "Handover" },
    { href: "options.html", label: "Scenario Lab" },
    { href: "map.html", label: "Map & Streets" },
    { href: "factcheck.html", label: "Fact-Check" },
    { href: "action.html", label: "Board Q&A" },
    { href: "reports.html", label: "Evidence & Data" },
    { href: "workbench.html", label: "Workbench" },
    { href: "overview_old.html", label: "overview_old" }
  ];

  var ESC_MAP = { "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" };
  function esc(str) {
    return String(str == null ? "" : str).replace(/[&<>"']/g, function (ch) {
      return ESC_MAP[ch];
    });
  }

  function fmtUsdM(v) {
    var n = Number(v || 0);
    var m = n / 1e6;
    if (m > 0.004) return "+$" + Math.abs(m).toFixed(2) + "M";
    if (m < -0.004) return "-$" + Math.abs(m).toFixed(2) + "M";
    return "$0.00M";
  }

  function fmtUsd(v) {
    var n = Number(v || 0);
    var abs = Math.abs(Math.round(n));
    return (n < 0 ? "-$" : "$") + abs.toLocaleString("en-US");
  }

  function utilBadgeClass(u) {
    if (u >= 100) return "badge badge-err";
    if (u >= 95) return "badge badge-warn";
    if (u >= 85) return "badge badge-info";
    return "badge badge-ok";
  }

  function utilColor(u) {
    if (u >= 100) return "var(--chart-red)";
    if (u >= 95) return "var(--chart-amber)";
    if (u >= 85) return "var(--chart-cyan)";
    return "var(--chart-blue)";
  }

  function verdictBadgeClass(verdict) {
    if (verdict === "verified") return "badge badge-ok";
    if (verdict === "discrepancy") return "badge badge-err";
    if (verdict === "unverifiable_publicly" || verdict === "unverifiable") return "badge badge-neutral";
    return "badge badge-warn";
  }

  function verdictLabel(verdict) {
    var map = {
      verified: "Verified",
      verified_with_caveat: "Verified w/ Caveat",
      discrepancy: "Discrepancy",
      unverifiable_publicly: "Unverifiable Publicly"
    };
    return map[verdict] || verdict;
  }

  function showToast(msg) {
    var el = document.getElementById("site-toast");
    if (!el) {
      el = document.createElement("div");
      el.id = "site-toast";
      el.className = "toast hidden";
      document.body.appendChild(el);
    }
    el.textContent = msg;
    el.classList.remove("hidden");
    clearTimeout(el._timer);
    el._timer = setTimeout(function () { el.classList.add("hidden"); }, 2200);
  }

  function fallbackCopy(text) {
    var ta = document.createElement("textarea");
    ta.value = text;
    ta.style.position = "fixed";
    ta.style.left = "-9999px";
    document.body.appendChild(ta);
    ta.select();
    try { document.execCommand("copy"); } catch (e) {}
    document.body.removeChild(ta);
  }

  function copyText(text, btnEl) {
    var done = function () {
      showToast("Copied to clipboard");
      if (btnEl) {
        var orig = btnEl.getAttribute("data-orig-text") || btnEl.textContent;
        btnEl.setAttribute("data-orig-text", orig);
        btnEl.textContent = "Copied!";
        clearTimeout(btnEl._copyTimer);
        btnEl._copyTimer = setTimeout(function () { btnEl.textContent = orig; }, 1600);
      }
    };
    if (navigator.clipboard && navigator.clipboard.writeText) {
      navigator.clipboard.writeText(text).then(done).catch(function () { fallbackCopy(text); done(); });
    } else {
      fallbackCopy(text);
      done();
    }
  }

  function currentFileName() {
    var parts = (window.location.pathname || "").replace(/\/+$/, "").split("/");
    var name = parts[parts.length - 1] || "index.html";
    return name.indexOf(".") === -1 ? name + ".html" : name;
  }

  function setMode(mode) {
    var m = mode === "detail" ? "detail" : "brief";
    document.body.setAttribute("data-mode", m);
    try { localStorage.setItem("ttsd_reading_mode", m); } catch (e) {}
    document.querySelectorAll(".mode-btn").forEach(function (b) {
      b.classList.toggle("active", b.getAttribute("data-mode-val") === m);
    });
  }

  function setTheme(theme) {
    var t = theme === "dark" ? "dark" : "light";
    document.documentElement.setAttribute("data-theme", t);
    try { localStorage.setItem("ttsd_theme", t); } catch (e) {}
    var btn = document.getElementById("theme-toggle-btn");
    if (btn) btn.textContent = t === "dark" ? "Light" : "Dark";
  }

  function renderHeaderFooter() {
    var active = currentFileName();
    var header = document.getElementById("site-header");
    if (header) {
      header.className = "site-header";
      header.innerHTML =
        '<div class="nav-inner">' +
        '  <a class="brand" href="index.html">' +
        '    <span class="brand-mark">AR</span>' +
        '    <span>TTSD K–5 Audit<span class="brand-sub">Public-Data Review · Early-2027 Vote</span></span>' +
        "  </a>" +
        '  <button type="button" class="mobile-menu-btn" id="mobile-menu-btn" aria-expanded="false">Menu</button>' +
        '  <nav class="nav-links" id="nav-links" aria-label="Primary navigation">' +
        NAV_PAGES.map(function (p) {
          return '<a class="nav-link' + (active === p.href ? " active" : "") + '" href="' + p.href + '">' + esc(p.label) + "</a>";
        }).join("") +
        "  </nav>" +
        '  <div class="nav-actions">' +
        '    <div class="mode-toggle" role="group" aria-label="Reading depth">' +
        '      <button type="button" class="mode-btn" data-mode-val="brief">Brief</button>' +
        '      <button type="button" class="mode-btn" data-mode-val="detail">Detail</button>' +
        "    </div>" +
        '    <button type="button" class="btn-terms" id="theme-toggle-btn" title="Toggle light/dark theme">Dark</button>' +
        '    <button type="button" class="btn-terms" id="open-glossary-btn">Terms</button>' +
        '    <button type="button" class="btn-es" id="open-es-btn">Español</button>' +
        "  </div>" +
        "</div>";

      var mBtn = document.getElementById("mobile-menu-btn");
      var nLinks = document.getElementById("nav-links");
      if (mBtn && nLinks) {
        mBtn.addEventListener("click", function () {
          var open = nLinks.classList.toggle("open");
          mBtn.setAttribute("aria-expanded", open ? "true" : "false");
        });
      }

      header.querySelectorAll(".mode-btn").forEach(function (btn) {
        btn.addEventListener("click", function () {
          var val = btn.getAttribute("data-mode-val");
          setMode(val);
          showToast(val === "detail" ? "Full Technical Detail enabled" : "Quick Brief mode enabled");
        });
      });

      var tBtn = document.getElementById("theme-toggle-btn");
      if (tBtn) {
        tBtn.addEventListener("click", function () {
          var cur = document.documentElement.getAttribute("data-theme") || "light";
          setTheme(cur === "dark" ? "light" : "dark");
        });
      }
      var esBtn = document.getElementById("open-es-btn");
      if (esBtn) esBtn.addEventListener("click", openSpanishDrawer);
      var glBtn = document.getElementById("open-glossary-btn");
      if (glBtn) glBtn.addEventListener("click", function () { openGlossaryDrawer(""); });
    }

    var footer = document.getElementById("site-footer");
    if (footer) {
      footer.className = "site-footer";
      var nFiles = window.TTSD_DATA && window.TTSD_DATA.manifest_summary ? window.TTSD_DATA.manifest_summary.total_files : 103;
      footer.innerHTML =
        '<div class="container footer-grid">' +
        "  <div>" +
        "    <strong>Independent Public-Data Audit — Tigard-Tualatin School District 23J</strong><br>" +
        "    <span>" + nFiles + " SHA-256 verified public files · 26,881 parcels · 1,696 privacy-clean streets · Zero external CDNs.</span>" +
        "  </div>" +
        '  <div style="display:flex;gap:12px;align-items:center;flex-wrap:wrap;">' +
        '    <a href="handover.html">Reviewer Handover</a>' +
        '    <a href="options.html">Policy Simulator</a>' +
        '    <a href="map.html">Street Lookup</a>' +
        '    <a href="factcheck.html">20-Claim Audit</a>' +
        '    <a href="reports.html">Reports &amp; CSV/JSON</a>' +
        '    <a href="workbench.html">1-File Workbench</a>' +
        '    <a href="overview_old.html">overview_old</a>' +
        "  </div>" +
        "</div>";
    }
  }

  function ensureOverlays() {
    if (!document.getElementById("cite-popover")) {
      var pop = document.createElement("div");
      pop.id = "cite-popover";
      pop.className = "cite-popover hidden";
      document.body.appendChild(pop);
    }
    if (!document.getElementById("hover-tooltip")) {
      var tip = document.createElement("div");
      tip.id = "hover-tooltip";
      tip.className = "hover-tooltip hidden";
      document.body.appendChild(tip);
    }
    if (!document.getElementById("glossary-drawer")) {
      var gl = document.createElement("div");
      gl.id = "glossary-drawer";
      gl.className = "drawer-backdrop hidden";
      gl.innerHTML =
        '<div class="drawer-panel" role="dialog" aria-label="Key Terms Explained">' +
        '  <div style="display:flex;justify-content:space-between;align-items:flex-start;gap:12px;margin-bottom:12px;">' +
        '    <div><span class="badge badge-info">Plain-English Glossary</span><h2 style="margin-top:6px;">Key Terms Explained</h2><p class="text-muted" style="font-size:13px;margin:0;">Every statute, agency acronym, and forecast term in plain English.</p></div>' +
        '    <button type="button" class="btn btn-sm" id="close-glossary-btn">Close</button>' +
        "  </div>" +
        '  <input id="glossary-search" type="search" placeholder="Search terms (e.g. ORS, TWI, FCI, SGR)..." style="width:100%;margin-bottom:14px;" />' +
        '  <div id="glossary-drawer-list" style="display:flex;flex-direction:column;gap:10px;"></div>' +
        '  <div style="margin-top:16px;padding-top:12px;border-top:1px solid var(--border);font-size:12.5px;">' +
        '    <a href="reports.html#glossary">Open full Key Terms section on Reports &amp; Data &rarr;</a>' +
        "  </div>" +
        "</div>";
      document.body.appendChild(gl);
      gl.addEventListener("click", function (e) { if (e.target === gl) gl.classList.add("hidden"); });
      document.getElementById("close-glossary-btn").addEventListener("click", function () { gl.classList.add("hidden"); });
      document.getElementById("glossary-search").addEventListener("input", function (e) { renderGlossaryList(e.target.value); });
    }
    if (!document.getElementById("es-drawer")) {
      var es = document.createElement("div");
      es.id = "es-drawer";
      es.className = "drawer-backdrop hidden";
      es.innerHTML =
        '<div class="drawer-panel" role="dialog" aria-label="Resumen en Español">' +
        '  <div style="display:flex;justify-content:space-between;align-items:flex-start;gap:12px;margin-bottom:14px;">' +
        '    <div><span class="badge badge-info">Resumen en Español</span><h2 id="es-title" style="margin-top:6px;"></h2><p id="es-sub" class="text-muted" style="font-size:13px;margin:0;"></p></div>' +
        '    <button type="button" class="btn btn-sm" id="close-es-btn">Cerrar</button>' +
        "  </div>" +
        '  <div id="es-body"></div>' +
        '  <div style="display:flex;gap:8px;margin-top:18px;padding-top:14px;border-top:1px solid var(--border);flex-wrap:wrap;">' +
        '    <button type="button" class="btn btn-sm btn-primary" onclick="window.print()">Imprimir</button>' +
        '    <a class="btn btn-sm" href="options.html">Abrir Simulador</a>' +
        '    <a class="btn btn-sm" href="map.html">Buscar Calle</a>' +
        '    <a class="btn btn-sm" href="action.html">Preguntas</a>' +
        "  </div>" +
        "</div>";
      document.body.appendChild(es);
      es.addEventListener("click", function (e) { if (e.target === es) es.classList.add("hidden"); });
      document.getElementById("close-es-btn").addEventListener("click", function () { es.classList.add("hidden"); });
    }
    if (!document.getElementById("global-lightbox")) {
      var lb = document.createElement("div");
      lb.id = "global-lightbox";
      lb.className = "lightbox-backdrop hidden";
      lb.innerHTML =
        '<div class="lightbox-card">' +
        '  <div style="display:flex;justify-content:space-between;align-items:center;gap:12px;margin-bottom:12px;flex-wrap:wrap;">' +
        '    <div><span id="lb-ms" class="badge badge-info"></span> <strong id="lb-title" style="margin-left:6px;"></strong></div>' +
        '    <div style="display:flex;gap:8px;align-items:center;">' +
        '      <a id="lb-download" class="btn btn-sm" href="#" download>Download PNG</a>' +
        '      <button type="button" class="btn btn-sm" id="lb-close">Close</button>' +
        "    </div>" +
        "  </div>" +
        '  <img id="lb-img" src="" alt="" />' +
        '  <p id="lb-caption" style="margin:10px 0 0;font-size:13.5px;color:var(--ink-2);"></p>' +
        "</div>";
      document.body.appendChild(lb);
      lb.addEventListener("click", function (e) { if (e.target === lb) lb.classList.add("hidden"); });
      document.getElementById("lb-close").addEventListener("click", function () { lb.classList.add("hidden"); });
    }
  }

  function renderGlossaryList(filterText) {
    var listEl = document.getElementById("glossary-drawer-list");
    var terms = (window.TTSD_DATA && window.TTSD_DATA.glossary) || [];
    if (!listEl) return;
    var q = String(filterText || "").trim().toLowerCase();
    var filtered = terms.filter(function (t) {
      return !q || (t.term + " " + t.short + " " + t.plain_english + " " + t.ttsd_example).toLowerCase().indexOf(q) !== -1;
    });
    if (!filtered.length) {
      listEl.innerHTML = '<div class="card-subtle text-muted">No terms match your search.</div>';
      return;
    }
    listEl.innerHTML = filtered.map(function (t) {
      return (
        '<div class="card-subtle">' +
        '  <div style="display:flex;justify-content:space-between;align-items:baseline;gap:8px;flex-wrap:wrap;">' +
        '    <strong style="font-size:14px;">' + esc(t.term) + "</strong>" +
        '    <span class="text-muted" style="font-size:11.5px;">' + esc(t.short) + "</span>" +
        "  </div>" +
        '  <p style="margin:6px 0;font-size:13px;">' + esc(t.plain_english) + "</p>" +
        '  <div style="font-size:12.5px;color:var(--blue-ink);background:var(--surface-blue);padding:7px 9px;border-radius:6px;">' +
        "    <strong>In TTSD:</strong> " + esc(t.ttsd_example) +
        "  </div>" +
        (t.external_url ? '<div style="margin-top:6px;"><a href="' + esc(t.external_url) + '" target="_blank" rel="noopener noreferrer" style="font-size:12px;font-weight:700;">' + esc(t.external_label || "Official Source ↗") + "</a></div>" : "") +
        "</div>"
      );
    }).join("");
  }

  function openGlossaryDrawer(initialQuery) {
    var gl = document.getElementById("glossary-drawer");
    if (!gl) return;
    var inp = document.getElementById("glossary-search");
    if (inp) { inp.value = initialQuery || ""; renderGlossaryList(inp.value); }
    gl.classList.remove("hidden");
  }

  function openSpanishDrawer() {
    var drawer = document.getElementById("es-drawer");
    var d = window.TTSD_DATA && window.TTSD_DATA.spanish_summary;
    if (!drawer || !d) return;
    document.getElementById("es-title").textContent = d.title;
    document.getElementById("es-sub").textContent = d.subtitle;
    document.getElementById("es-body").innerHTML =
      '<div class="pull-quote">' + esc(d.shared_ground) + "</div>" +
      '<p style="font-size:14px;">' + esc(d.core_problem) + "</p>" +
      '<h3 style="margin-top:14px;">Alternativas Recomendadas</h3>' +
      d.recommendations.map(function (r) {
        return '<div class="card-subtle" style="margin-bottom:10px;"><span class="badge badge-ok">' + esc(r.badge) + '</span><div style="font-weight:700;margin:6px 0 4px;">' + esc(r.title) + '</div><p style="margin:0;font-size:13.5px;">' + esc(r.detail) + "</p></div>";
      }).join("") +
      '<div class="callout-v4" style="margin:12px 0;">' + esc(d.twi_note) + "</div>" +
      '<h3 style="margin-top:14px;">Datos Verificados Clave</h3><ul style="padding-left:18px;font-size:13.5px;">' +
      d.key_facts.map(function (f) { return '<li style="margin-bottom:6px;">' + esc(f) + "</li>"; }).join("") +
      '</ul><p style="font-size:13.5px;font-weight:600;color:var(--blue-ink);">' + esc(d.cta) + "</p>";
    drawer.classList.remove("hidden");
  }

  function openLightbox(src, title, caption, topic) {
    var lb = document.getElementById("global-lightbox");
    if (!lb) return;
    document.getElementById("lb-img").src = src;
    document.getElementById("lb-img").alt = title || "Figure";
    document.getElementById("lb-title").textContent = title || "";
    document.getElementById("lb-caption").textContent = caption || "";
    document.getElementById("lb-ms").textContent = topic || "Figure";
    document.getElementById("lb-download").href = src;
    lb.classList.remove("hidden");
  }

  function openCitePopover(btnEl, key) {
    var pop = document.getElementById("cite-popover");
    var citations = window.TTSD_DATA && window.TTSD_DATA.citations;
    if (!pop || !citations || !citations[key]) return;
    var c = citations[key];
    pop.innerHTML =
      '<div style="display:flex;justify-content:space-between;align-items:flex-start;gap:10px;">' +
      '  <strong style="font-size:13.5px;">' + esc(c.title) + "</strong>" +
      '  <button type="button" id="close-cite-pop" style="border:0;background:transparent;font-size:16px;cursor:pointer;color:var(--muted);line-height:1;">&times;</button>' +
      "</div>" +
      '<div style="font-size:11.5px;font-weight:700;color:var(--blue-ink);margin:4px 0 7px;">' + esc(c.source) + "</div>" +
      '<p style="margin:0 0 11px;font-size:13px;line-height:1.48;">' + esc(c.summary) + "</p>" +
      '<div style="display:flex;gap:8px;flex-wrap:wrap;align-items:center;">' +
      (c.external_url ? '<a class="btn btn-sm btn-primary" href="' + esc(c.external_url) + '" target="_blank" rel="noopener noreferrer">' + esc(c.external_label || "Open Source ↗") + "</a>" : "") +
      '<a class="btn btn-sm" href="' + esc(c.link) + '">' + esc(c.internal_label || "Explore →") + "</a>" +
      "</div>";
    pop.classList.remove("hidden");
    var rect = btnEl.getBoundingClientRect();
    var popW = Math.min(370, window.innerWidth - 24);
    var left = Math.min(rect.left, Math.max(12, window.innerWidth - popW - 12));
    var top = rect.bottom + 8;
    if (top + 220 > window.innerHeight - 12) top = Math.max(12, rect.top - 220);
    pop.style.left = left + "px";
    pop.style.top = top + "px";
    document.getElementById("close-cite-pop").addEventListener("click", function () { pop.classList.add("hidden"); });
  }

  function showTip(evt, htmlStr) {
    var tip = document.getElementById("hover-tooltip");
    if (!tip) return;
    tip.innerHTML = htmlStr;
    tip.classList.remove("hidden");
    var x = evt.clientX + 12, y = evt.clientY + 12;
    if (x + 295 > window.innerWidth) x = Math.max(8, evt.clientX - 290);
    if (y + 160 > window.innerHeight) y = Math.max(8, evt.clientY - 150);
    tip.style.left = x + "px";
    tip.style.top = y + "px";
  }

  function hideTip() {
    var tip = document.getElementById("hover-tooltip");
    if (tip) tip.classList.add("hidden");
  }

  function initGlobalDelegation() {
    document.addEventListener("click", function (e) {
      var chip = e.target.closest(".cite-chip");
      if (chip) { e.stopPropagation(); openCitePopover(chip, chip.getAttribute("data-cite")); return; }
      var termBtn = e.target.closest("[data-term]");
      if (termBtn) { e.stopPropagation(); openGlossaryDrawer(termBtn.getAttribute("data-term")); return; }
      var zoomImg = e.target.closest("[data-fig-zoom]");
      if (zoomImg) {
        openLightbox(
          zoomImg.getAttribute("src") || zoomImg.getAttribute("data-fig-src"),
          zoomImg.getAttribute("data-fig-title") || zoomImg.getAttribute("alt"),
          zoomImg.getAttribute("data-fig-caption") || "",
          zoomImg.getAttribute("data-fig-ms") || ""
        );
        return;
      }
      var pop = document.getElementById("cite-popover");
      if (pop && !pop.classList.contains("hidden") && !pop.contains(e.target)) pop.classList.add("hidden");
    });
    document.addEventListener("keydown", function (e) {
      if (e.key === "Escape") {
        var pop = document.getElementById("cite-popover");
        if (pop) pop.classList.add("hidden");
        ["es-drawer", "glossary-drawer", "global-lightbox"].forEach(function (id) {
          var el = document.getElementById(id);
          if (el) el.classList.add("hidden");
        });
      }
    });
  }

  /* ================= PAGE 1: INDEX ================= */
  function initIndexPage() {
    var data = window.TTSD_DATA;
    var tbl = document.getElementById("home-facility-table");
    if (tbl && data.facility_comparison) {
      tbl.innerHTML =
        "<thead><tr><th>Facility &amp; Capital Metric</th><th>Alberta Rider (Proposed Closure)</th><th>Mary Woodward ($25M Remodel)</th><th>Deer Creek (West Receiver)</th><th>Source</th></tr></thead><tbody>" +
        data.facility_comparison.map(function (r) {
          var s = r.url
            ? '<a href="' + esc(r.url) + '" target="_blank" rel="noopener noreferrer" style="font-size:12px;font-weight:700;white-space:nowrap;">' + esc(r.cite) + " &#8599;</a>"
            : '<a href="reports/v4_boundaries_and_transportation.html" style="font-size:12px;font-weight:700;white-space:nowrap;">' + esc(r.cite) + " &rarr;</a>";
          return "<tr><td><strong>" + esc(r.metric) + "</strong></td><td>" + esc(r.ar) + "</td><td>" + esc(r.mw) + "</td><td>" + esc(r.dc) + "</td><td>" + s + "</td></tr>";
        }).join("") +
        "</tbody>";
    }

    var tTbl = document.getElementById("home-transport-table");
    if (tTbl && data.options) {
      var pick = [
        "Status_Quo_Baseline",
        "Option_0_TTSD_Proposed_B2",
        "Option_1_Keep_AR_West_Redraw",
        "Option_1b_West_Redraw_Plus_TWI",
        "Option_2_Mothball_Swing_Reopen"
      ];
      tTbl.innerHTML =
        '<thead><tr><th>Option</th><th class="num">2028–29 Moves</th><th class="num">Walk &le;1.0 Mi (Mean)</th><th class="num">Extra Bus Routes (Perm + Swing)</th><th class="num">10-Yr Net Ex-Trans.</th><th class="num">After 30% Local Bus</th><th class="num">After 100% Gross Bus</th></tr></thead><tbody>' +
        pick.map(function (oid) {
          var o = data.options.find(function (x) { return x.option_id === oid; });
          var vt = o.v4_transport;
          var netPre = o.finance_10yr.net_10yr_true_savings_ex_replacement;
          var netLoc = vt.net_10yr_after_transport_local_usd;
          var netGrs = vt.net_10yr_after_transport_gross_usd;
          return (
            "<tr>" +
            '<td><a href="options.html?opt=' + esc(oid) + '"><strong>' + esc(o.short_label) + "</strong></a></td>" +
            '<td class="num">' + o.reassigned_2028_29.toFixed(0) + "</td>" +
            '<td class="num">' + vt.walk_zone_pct_base.toFixed(1) + "% (" + vt.mean_road_miles_base.toFixed(2) + " mi)</td>" +
            '<td class="num">' + vt.perm_total_routes_base.toFixed(2) + (vt.swing_total_route_years_base > 0 ? " + " + vt.swing_total_route_years_base + " swing rt-yrs" : "") + "</td>" +
            '<td class="num">' + fmtUsdM(netPre) + "</td>" +
            '<td class="num"><strong class="' + (netLoc < 0 ? "text-err" : (netLoc > 0 ? "text-ok" : "")) + '">' + fmtUsdM(netLoc) + "</strong></td>" +
            '<td class="num"><strong class="' + (netGrs < 0 ? "text-err" : (netGrs > 0 ? "text-ok" : "")) + '">' + fmtUsdM(netGrs) + "</strong></td>" +
            "</tr>"
          );
        }).join("") +
        "</tbody>";
    }
  }

  /* ================= PAGE 2: OPTIONS & COST SIMULATOR ================= */
  function initOptionsPage() {
    var data = window.TTSD_DATA;
    var PRESETS = [
      "Option_0_TTSD_Proposed_B2",
      "Option_1_Keep_AR_West_Redraw",
      "Option_1b_West_Redraw_Plus_TWI",
      "Option_2_Mothball_Swing_Reopen",
      "Option_5A_Trigger_West_Redraw",
      "Option_3a_With_B2_Cascade",
      "Option_4_Alt_Closure_Mary_Woodward",
      "Status_Quo_Baseline"
    ];
    var TABLE_SCENS = [
      { id: "v2_Base", label: "With Housing (Base)" },
      { id: "v2_Conservative", label: "Slower Housing" },
      { id: "v2_Aggressive", label: "Faster Housing" },
      { id: "v1_Base", label: "Demographics Only" },
      { id: "2036-37 Base", label: "2036–37 Outlook" }
    ];
    var TRANS_BASES = [
      { id: "local", label: "Net Local 30% (ORS 327.013 70% Grant)" },
      { id: "gross", label: "Gross Taxpayer 100%" },
      { id: "exclude", label: "Exclude Transport (v3)" }
    ];
    var STATE = {
      optionId: "Option_0_TTSD_Proposed_B2",
      ktPct: 100,
      arArtPct: 34.4,
      capBasis: "closure",
      transBasis: "local",
      lrPacing: "Base",
      tableScenario: "v2_Base"
    };

    var qOpt = new URLSearchParams(window.location.search || "").get("opt");
    if (qOpt && data.options.some(function (o) { return o.option_id === qOpt; })) STATE.optionId = qOpt;

    function schoolCap(s, opt, basis) {
      if (basis === "lrfp_main") return s.capacities.lrfp_main;
      if (basis === "lrfp_portables") return s.capacities.lrfp_portables;
      if (opt.sim.dc_portables_retained && s.name === "Deer Creek") return s.capacities.lrfp_portables;
      return s.capacities.closure;
    }

    function syncSplit() {
      var opt = data.options.find(function (o) { return o.option_id === STATE.optionId; });
      STATE.arArtPct = Number((opt.sim.default_ar_art_share * 100).toFixed(1));
      document.getElementById("sim-split-slider").value = String(STATE.arArtPct);
    }

    function applyPreset(oid, kt, cap, tb) {
      STATE.optionId = oid;
      STATE.ktPct = kt;
      STATE.capBasis = cap;
      if (tb) STATE.transBasis = tb;
      document.getElementById("sim-opt-select").value = oid;
      document.getElementById("sim-kt-slider").value = String(kt);
      syncSplit();
      render();
    }

    syncSplit();
    var howBtn = document.getElementById("sim-howto-toggle");
    var howBody = document.getElementById("sim-howto-body");
    howBtn.addEventListener("click", function () {
      var h = howBody.classList.toggle("hidden");
      howBtn.textContent = h ? "Show Guide" : "Hide Guide";
    });
    document.getElementById("try-slow-kt").addEventListener("click", function () {
      applyPreset("Option_0_TTSD_Proposed_B2", 75, "closure");
      showToast("Loaded Option 0 with 25% slower Kingston Terrace");
    });
    document.getElementById("try-opt1").addEventListener("click", function () {
      applyPreset("Option_1_Keep_AR_West_Redraw", 100, "closure");
      showToast("Loaded Option 1 (lowest busing & moves)");
    });
    document.getElementById("try-opt1b").addEventListener("click", function () {
      applyPreset("Option_1b_West_Redraw_Plus_TWI", 100, "closure");
      showToast("Loaded Option 1b (zero schools >=95%)");
    });
    document.getElementById("try-lrfp").addEventListener("click", function () {
      applyPreset("Option_0_TTSD_Proposed_B2", 100, "lrfp_main");
      showToast("Loaded Option 0 vs. 2024 LRFP capacity (6,425)");
    });
    document.getElementById("sim-reset-btn").addEventListener("click", function () {
      STATE.lrPacing = "Base";
      applyPreset("Option_0_TTSD_Proposed_B2", 100, "closure", "local");
    });

    var sel = document.getElementById("sim-opt-select");
    sel.innerHTML = data.options.map(function (o) {
      return '<option value="' + esc(o.option_id) + '">' + esc(o.option_label) + "</option>";
    }).join("");
    sel.value = STATE.optionId;
    sel.addEventListener("change", function () {
      STATE.optionId = sel.value;
      syncSplit();
      render();
    });

    var FRIENDLY_PRESETS = { Status_Quo_Baseline: "Do Nothing (Current Borders)" };
    var presetWrap = document.getElementById("sim-preset-pills");
    presetWrap.innerHTML = PRESETS.map(function (id) {
      var o = data.options.find(function (x) { return x.option_id === id; });
      var lbl = FRIENDLY_PRESETS[id] || o.short_label;
      return '<button type="button" class="pill-btn" data-opt="' + esc(id) + '">' + esc(lbl) + "</button>";
    }).join("");
    presetWrap.querySelectorAll("button").forEach(function (b) {
      b.addEventListener("click", function () {
        STATE.optionId = b.getAttribute("data-opt");
        sel.value = STATE.optionId;
        syncSplit();
        render();
      });
    });

    document.getElementById("sim-cap-btns").innerHTML = [
      { id: "closure", lbl: "Closure (5,850)" },
      { id: "lrfp_main", lbl: "LRFP Main (6,425)" },
      { id: "lrfp_portables", lbl: "LRFP + Port. (6,825)" }
    ].map(function (b) {
      return '<button type="button" class="pill-btn" data-cap="' + b.id + '">' + esc(b.lbl) + "</button>";
    }).join("");
    document.querySelectorAll("#sim-cap-btns button").forEach(function (b) {
      b.addEventListener("click", function () { STATE.capBasis = b.getAttribute("data-cap"); render(); });
    });

    document.getElementById("sim-trans-btns").innerHTML = TRANS_BASES.map(function (t) {
      return '<button type="button" class="pill-btn" data-tb="' + t.id + '">' + esc(t.label) + "</button>";
    }).join("");
    document.querySelectorAll("#sim-trans-btns button").forEach(function (b) {
      b.addEventListener("click", function () { STATE.transBasis = b.getAttribute("data-tb"); render(); });
    });

    document.getElementById("sim-lr-btns").innerHTML = ["Low", "Base", "High"].map(function (p) {
      return '<button type="button" class="pill-btn" data-lr="' + p + '">' + p + " Pacing</button>";
    }).join("");
    document.querySelectorAll("#sim-lr-btns button").forEach(function (b) {
      b.addEventListener("click", function () { STATE.lrPacing = b.getAttribute("data-lr"); render(); });
    });

    document.getElementById("sim-kt-slider").addEventListener("input", function (e) {
      STATE.ktPct = parseInt(e.target.value, 10);
      render();
    });
    document.getElementById("sim-split-slider").addEventListener("input", function (e) {
      STATE.arArtPct = parseFloat(e.target.value);
      render();
    });

    document.getElementById("sim-table-scen-btns").innerHTML = TABLE_SCENS.map(function (s) {
      return '<button type="button" class="pill-btn" data-scen="' + esc(s.id) + '">' + esc(s.label) + "</button>";
    }).join("");
    document.querySelectorAll("#sim-table-scen-btns button").forEach(function (b) {
      b.addEventListener("click", function () { STATE.tableScenario = b.getAttribute("data-scen"); renderScorecard(); });
    });

    function render() {
      var opt = data.options.find(function (o) { return o.option_id === STATE.optionId; });
      var vt = opt.v4_transport;
      document.querySelectorAll("#sim-preset-pills button").forEach(function (b) { b.classList.toggle("active", b.getAttribute("data-opt") === STATE.optionId); });
      document.querySelectorAll("#sim-cap-btns button").forEach(function (b) { b.classList.toggle("active", b.getAttribute("data-cap") === STATE.capBasis); });
      document.querySelectorAll("#sim-trans-btns button").forEach(function (b) { b.classList.toggle("active", b.getAttribute("data-tb") === STATE.transBasis); });
      document.querySelectorAll("#sim-lr-btns button").forEach(function (b) { b.classList.toggle("active", b.getAttribute("data-lr") === STATE.lrPacing); });

      var ktMult = STATE.ktPct / 100.0;
      var ktYield = ktMult * data.sim_globals.dc_kt_base_excess_2031;
      var deltaKt = (ktMult - 1.0) * data.sim_globals.dc_kt_base_excess_2031;
      document.getElementById("sim-kt-label").textContent = STATE.ktPct + "% (" + ktYield.toFixed(1) + " K-5)";

      var arArtFrac = STATE.arArtPct / 100.0;
      document.getElementById("sim-split-label").textContent = STATE.arArtPct.toFixed(1) + "% Art / " + (100 - STATE.arArtPct).toFixed(1) + "% DC";
      var shiftStudents = (arArtFrac - opt.sim.default_ar_art_share) * data.sim_globals.ar_sq_v2b_2031;
      document.getElementById("sim-split-note").textContent = opt.sim.ar_closes
        ? "Shifting " + (shiftStudents >= 0 ? "+" : "") + shiftStudents.toFixed(1) + " AR students vs. default."
        : "Alberta Rider stays open in this option.";

      var simHc = {};
      var baseHc = opt.variants.v2_Base.schools_hc;
      data.schools.forEach(function (s) { simHc[s.name] = baseHc[s.name]; });
      simHc["Alberta Rider"] += deltaKt * (opt.sim.kt_routing["Alberta Rider"] || 0);
      simHc["Deer Creek"] += deltaKt * (opt.sim.kt_routing["Deer Creek"] || 0);
      if (opt.sim.ar_closes) { simHc["Art Rutkin"] += shiftStudents; simHc["Deer Creek"] -= shiftStudents; }

      var totalHc = 0, totalCap = 0, ge95 = 0, ge100 = 0;
      var totalSections = 0, totalOptSections = 0, totalSmall = 0, totalAwk = 0, overRooms = 0;
      var rows = data.schools.map(function (s) {
        var closed = (s.name === "Alberta Rider" && opt.sim.ar_closes) || (s.name === "Mary Woodward" && opt.sim.mw_closes);
        var hc = closed ? 0 : Math.max(0, simHc[s.name]);
        var cap = schoolCap(s, opt, STATE.capBasis);
        var util = closed ? 0 : (100.0 * hc / cap);
        if (!closed) {
          totalHc += hc; totalCap += cap;
          if (util >= 95) ge95++;
          if (util >= 100) ge100++;
          var secsSingle = 0, smallLt38 = 0, awk = 0;
          s.grades_2031_shares.forEach(function (sh) {
            var g = hc * sh;
            if (g > 0) secsSingle += Math.ceil(g / 25.0);
            if (g < 38.0) smallLt38++;
            if (g > 50.0 && g < 63.0) awk++;
          });
          totalSections += secsSingle;
          totalOptSections += hc > 0 ? Math.ceil(hc / 25.0) : 0;
          totalSmall += smallLt38; totalAwk += awk;
          if (secsSingle > Math.round(cap / 25.0)) overRooms++;
        }
        return { school: s, closed: closed, hc: hc, cap: cap, util: util };
      });

      var dcRow = rows.find(function (r) { return r.school.name === "Deer Creek"; });
      var artRow = rows.find(function (r) { return r.school.name === "Art Rutkin"; });
      var arRow = rows.find(function (r) { return r.school.name === "Alberta Rider"; });

      var dcRiskTriggered = dcRow.util >= 100.0;
      var dcRiskUsd = dcRiskTriggered ? data.sim_globals.dc_portable_risk_mid_usd : 0.0;
      var fin = opt.finance_10yr;
      var preTransNet = fin.true_10yr_site_facility_savings + fin.swing_site_portable_bond_avoidance - fin.reopening_transition_friction_cost - fin.bond_2025_stranded_exposure - dcRiskUsd;
      var permTransUsd = STATE.transBasis === "exclude" ? 0 : (STATE.transBasis === "gross" ? vt.perm_10yr_transport_gross_usd : vt.perm_10yr_transport_local_usd);
      var swingTransUsd = STATE.transBasis === "exclude" ? 0 : (STATE.transBasis === "gross" ? vt.swing_10yr_transport_gross_usd : vt.swing_10yr_transport_local_usd);
      var totalTransUsd = permTransUsd + swingTransUsd;
      var netAfterTrans = preTransNet - totalTransUsd;
      var netInclRepl = netAfterTrans - fin.replacement_school_capital_risk_if_disposed;

      var lrScen = data.sim_globals.long_range_2036.scenarios[STATE.lrPacing];
      var west36Base = lrScen["West-Side Total"].projected[5];
      var dcExc36 = lrScen["Deer Creek"].housing_excess[5];
      var west36Sim = west36Base + (ktMult - 1.0) * Math.min(dcExc36, data.sim_globals.dc_kt_base_excess_2031);
      var westCap = opt.sim.ar_closes ? (opt.sim.dc_portables_retained ? 1675 : 1600) : (opt.sim.mw_closes ? 1650 : 2100);
      var west36Util = 100.0 * west36Sim / westCap;
      var west36Headroom = westCap - west36Sim;

      var basisTitle = STATE.transBasis === "exclude" ? "Excl. Transport" : (STATE.transBasis === "gross" ? "After 100% Gross Bus" : "After 30% Local Bus");
      var vBadge = ge100 > 0 || west36Util >= 100 ? "badge badge-err" : (ge95 > 0 || west36Util >= 95 ? "badge badge-warn" : "badge badge-ok");
      var vText = ge100 > 0 ? "Capacity Breach (" + ge100 + " >=100%)" : (ge95 > 0 ? "Tight Capacity (" + ge95 + " >=95%)" : "Balanced (0 >=95%)");

      var banner = document.getElementById("sim-verdict-banner");
      banner.style.borderLeft = "4px solid " + (ge100 > 0 ? "var(--red)" : (ge95 > 0 ? "var(--amber)" : "var(--green)"));
      banner.innerHTML =
        '<div style="display:flex;justify-content:space-between;align-items:center;gap:10px;flex-wrap:wrap;margin-bottom:6px;">' +
        '  <strong style="font-size:15.5px;">' + esc(opt.option_label) + "</strong>" +
        '  <span class="' + vBadge + '">' + esc(vText) + "</span>" +
        "</div>" +
        '<p style="margin:0;font-size:14px;">' + esc(opt.description) + " Deer Creek: " + dcRow.util.toFixed(1) + "%, Art Rutkin: " + artRow.util.toFixed(1) + "%" +
        (arRow.closed ? " (AR closed)" : ", AR: " + arRow.util.toFixed(1) + "%") +
        ". Walk &le;1.0 mi: " + vt.walk_zone_pct_base.toFixed(1) + "% (+" + vt.perm_total_routes_base.toFixed(2) + " perm routes). Net 10-Yr (" + esc(basisTitle) + "): <strong>" + fmtUsdM(netAfterTrans) + "</strong>.</p>" +
        '<div class="tech-detail">2028–29 Moves: ' + opt.reassigned_2028_29.toFixed(0) + " · 2036–37 West (" + esc(STATE.lrPacing) + "): " + west36Util.toFixed(1) + "% (" + (west36Headroom >= 0 ? "+" : "") + west36Headroom.toFixed(0) + " seats) · Incl. $50M Replacement Risk: " + fmtUsdM(netInclRepl) + ".</div>";

      var distUtil = totalCap > 0 ? (100.0 * totalHc / totalCap) : 0;
      document.getElementById("sim-dist-badge").innerHTML =
        totalHc.toFixed(1) + " / " + totalCap.toLocaleString() + " (" + distUtil.toFixed(1) + '%) · <span class="' + (ge100 > 0 ? "text-err" : (ge95 > 0 ? "text-warn" : "text-ok")) + '">&ge;95%: ' + ge95 + " | &ge;100%: " + ge100 + "</span>";

      var svg = document.getElementById("sim-bars-svg");
      var padL = 110, padR = 148, padT = 24, padB = 26, W = 680, H = 390;
      var plotW = W - padL - padR, rowH = (H - padT - padB) / 11;
      var xPx = function (u) { return padL + (Math.min(130, Math.max(0, u)) / 130) * plotW; };
      var bHtml = '<rect x="' + xPx(70).toFixed(1) + '" y="' + padT + '" width="' + (xPx(90) - xPx(70)).toFixed(1) + '" height="' + (H - padT - padB) + '" fill="var(--green-tint)" opacity="0.7" />';
      [0, 50, 70, 90, 95, 100, 120].forEach(function (t) {
        var x = xPx(t).toFixed(1), isD = t === 95 || t === 100;
        var col = t === 100 ? "var(--red)" : (t === 95 ? "var(--amber)" : "var(--border)");
        bHtml += '<line x1="' + x + '" y1="' + padT + '" x2="' + x + '" y2="' + (H - padB) + '" stroke="' + col + '" stroke-width="' + (isD ? "1.6" : "1") + '" ' + (isD ? 'stroke-dasharray="4 3"' : "") + " />";
        bHtml += t === 95
          ? '<text x="' + x + '" y="15" text-anchor="middle" fill="var(--amber)" font-size="11" font-weight="700">95%</text>'
          : '<text x="' + x + '" y="' + (H - 8) + '" text-anchor="middle" fill="' + (t === 100 ? "var(--red)" : "var(--muted)") + '" font-size="11.5" font-weight="' + (t === 100 ? "700" : "500") + '">' + t + "%</text>";
      });
      rows.forEach(function (r, idx) {
        var y = padT + idx * rowH, bh = rowH - 8;
        bHtml += '<text x="' + (padL - 8) + '" y="' + (y + bh * 0.72).toFixed(1) + '" text-anchor="end" fill="' + (r.closed ? "var(--muted)" : "var(--ink)") + '" font-size="12" font-weight="' + (r.school.west_side ? "700" : "500") + '">' + esc(r.school.short_name) + "</text>";
        bHtml += '<rect x="' + padL + '" y="' + (y + 2) + '" width="' + plotW + '" height="' + bh + '" rx="4" fill="var(--surface-2)" opacity="0.75" />';
        if (r.closed) {
          bHtml += '<text x="' + (padL + 8) + '" y="' + (y + bh * 0.72).toFixed(1) + '" fill="var(--muted)" font-size="11.5" font-style="italic">Closed / Swing Space</text>';
        } else {
          var w = Math.max(2, xPx(r.util) - padL), c = utilColor(r.util);
          bHtml += '<rect class="sim-bar" data-name="' + esc(r.school.name) + '" data-hc="' + r.hc.toFixed(1) + '" data-cap="' + r.cap + '" data-util="' + r.util.toFixed(1) + '" x="' + padL + '" y="' + (y + 2) + '" width="' + w.toFixed(1) + '" height="' + bh + '" rx="4" fill="' + c + '" />';
          var flag = r.util >= 100 ? " OVER" : (r.util >= 95 ? " HIGH" : "");
          bHtml += '<text x="' + (W - padR + 8) + '" y="' + (y + bh * 0.72).toFixed(1) + '" fill="' + (r.util >= 95 ? c : "var(--ink)") + '" font-size="12" font-weight="700">' + r.hc.toFixed(0) + "/" + r.cap + " (" + r.util.toFixed(1) + "%)" + flag + "</text>";
        }
      });
      svg.innerHTML = bHtml;
      svg.querySelectorAll(".sim-bar").forEach(function (el) {
        el.addEventListener("mousemove", function (e) {
          showTip(e, "<strong>" + esc(el.getAttribute("data-name")) + "</strong><br>" + el.getAttribute("data-hc") + " / " + el.getAttribute("data-cap") + " seats (<strong>" + el.getAttribute("data-util") + "%</strong>)");
        });
        el.addEventListener("mouseleave", hideTip);
      });

      // Walk-Zone & Busing Card (v4)
      var dBus = vt.delta_bus_students_vs_sq;
      document.getElementById("sim-walk-card").innerHTML =
        '<div style="display:flex;justify-content:space-between;align-items:center;margin-bottom:8px;"><h3>ORS 327.043 Walk Zone &amp; Busing</h3><span class="badge ' + (vt.walk_zone_pct_base < 55 ? "badge-err" : "badge-ok") + '">' + vt.walk_zone_pct_base.toFixed(1) + "% Walk</span></div>" +
        '<div class="grid-2" style="gap:8px;font-size:12.5px;">' +
        '  <div class="card-subtle" style="padding:9px;"><div class="text-muted">Mean Road Miles</div><strong class="tabular" style="font-size:1.1rem;">' + vt.mean_road_miles_base.toFixed(2) + ' mi</strong><div class="text-muted" style="font-size:11px;">Range ' + vt.walk_zone_pct_high_circ.toFixed(1) + "%–" + vt.walk_zone_pct_low_circ.toFixed(1) + "%</div></div>" +
        '  <div class="card-subtle" style="padding:9px;"><div class="text-muted">Delta Bus Riders</div><strong class="tabular ' + (dBus > 100 ? "text-err" : "") + '" style="font-size:1.1rem;">' + (dBus >= 0 ? "+" : "") + dBus.toFixed(1) + '</strong><div class="text-muted" style="font-size:11px;">Total ' + vt.bus_eligible_students_base.toFixed(0) + " riders</div></div>" +
        '  <div class="card-subtle" style="padding:9px;"><div class="text-muted">Perm. Bus Routes</div><strong class="tabular" style="font-size:1.1rem;">+' + vt.perm_total_routes_base.toFixed(2) + '</strong><div class="text-muted" style="font-size:11px;">' + vt.perm_corridor_delta_routes_base.toFixed(2) + " corr + " + vt.perm_twi_hub_shuttle_routes_base.toFixed(2) + " TWI</div></div>" +
        '  <div class="card-subtle" style="padding:9px;"><div class="text-muted">2-Yr Swing Shuttles</div><strong class="tabular" style="font-size:1.1rem;">' + vt.swing_total_route_years_base + ' rt-yrs</strong><div class="text-muted" style="font-size:11px;">' + (vt.swing_years > 0 ? "Dur " + vt.swing_durham_routes_base + " + BP " + vt.swing_bridgeport_routes_base : "No swing busing") + "</div></div>" +
        "</div>";

      // 10-Yr Net Financial Card (responsive to Transport Basis + DC portable risk!)
      document.getElementById("sim-finance-card").innerHTML =
        '<div style="display:flex;justify-content:space-between;align-items:center;margin-bottom:8px;"><h3>10-Year Net Value (2027–2036)</h3><span class="badge badge-info">' + esc(basisTitle) + "</span></div>" +
        '<div style="display:flex;flex-direction:column;gap:5px;font-size:12.5px;">' +
        '  <div style="display:flex;justify-content:space-between;"><span>Site+Facility Savings (' + fin.closure_operating_years + ' yrs):</span><strong class="tabular">' + fmtUsdM(fin.true_10yr_site_facility_savings) + "</strong></div>" +
        '  <div style="display:flex;justify-content:space-between;"><span>Swing Portable Bond Avoidance:</span><strong class="tabular">' + fmtUsdM(fin.swing_site_portable_bond_avoidance) + "</strong></div>" +
        (fin.reopening_transition_friction_cost > 0 ? '  <div style="display:flex;justify-content:space-between;" class="text-warn"><span>2030 Reopening Friction:</span><strong class="tabular">-' + fmtUsdM(fin.reopening_transition_friction_cost).replace("+$", "$") + "</strong></div>" : "") +
        (fin.bond_2025_stranded_exposure > 0 ? '  <div style="display:flex;justify-content:space-between;" class="text-err"><span>2025 Stranded Bond (Woodward):</span><strong class="tabular">-' + fmtUsdM(fin.bond_2025_stranded_exposure).replace("+$", "$") + "</strong></div>" : "") +
        '  <div style="display:flex;justify-content:space-between;" class="' + (dcRiskTriggered ? "text-err" : "text-muted") + '"><span>DC Portable Risk (' + dcRow.util.toFixed(1) + '%):</span><strong class="tabular">' + (dcRiskTriggered ? "-$1.15M" : "$0.00M") + "</strong></div>" +
        '  <div style="display:flex;justify-content:space-between;" class="' + (permTransUsd > 0 ? "text-err" : "text-muted") + '"><span>Perm. Bus Routes (' + vt.active_operating_years + ' yrs):</span><strong class="tabular">-' + fmtUsdM(permTransUsd).replace("+$", "$") + "</strong></div>" +
        '  <div style="display:flex;justify-content:space-between;" class="' + (swingTransUsd > 0 ? "text-err" : "text-muted") + '"><span>Swing Shuttles (' + vt.swing_total_route_years_base + ' rt-yrs):</span><strong class="tabular">-' + fmtUsdM(swingTransUsd).replace("+$", "$") + "</strong></div>" +
        '  <div style="border-top:1px solid var(--border);padding-top:6px;display:flex;justify-content:space-between;font-weight:700;font-size:13.5px;"><span>Net 10-Yr (' + esc(basisTitle) + '):</span><span class="tabular ' + (netAfterTrans < 0 ? "text-err" : (netAfterTrans > 0 ? "text-ok" : "")) + '">' + fmtUsdM(netAfterTrans) + "</span></div>" +
        '  <div style="display:flex;justify-content:space-between;font-size:12px;"><span>$50M Asset Risk (Net Incl. Repl):</span><strong class="tabular ' + (fin.replacement_school_capital_risk_if_disposed > 0 ? "text-err" : "text-ok") + '">' + (fin.replacement_school_capital_risk_if_disposed > 0 ? "Exposed (" + fmtUsdM(netInclRepl) + ")" : "Retained (+$50M)") + "</strong></div>" +
        "</div>";

      var splitGap = Math.max(0, totalSections - totalOptSections);
      var livePressure = 2.0 * totalSmall + 1.0 * totalAwk + 0.5 * splitGap;
      var meanClass = totalSections > 0 ? (totalHc / totalSections) : 0;
      document.getElementById("sim-split-card").innerHTML =
        '<div style="display:flex;justify-content:space-between;align-items:center;margin-bottom:8px;"><h3>Split-Grade &amp; 2036–37 Outlook</h3><span class="badge ' + (totalSmall === 0 ? "badge-ok" : "badge-warn") + '">' + totalSmall + " grades &lt;38</span></div>" +
        '<div class="grid-2" style="gap:8px;font-size:12.5px;">' +
        '  <div class="card-subtle" style="padding:9px;"><div class="text-muted">Single-Grade Sections</div><strong class="tabular" style="font-size:1.1rem;">' + totalSections + " (" + meanClass.toFixed(2) + " avg)</strong></div>" +
        '  <div class="card-subtle" style="padding:9px;"><div class="text-muted">Rooms Over / Split Idx</div><strong class="tabular" style="font-size:1.1rem;">' + overRooms + " / " + livePressure.toFixed(1) + "</strong></div>" +
        '  <div class="card-subtle" style="padding:9px;"><div class="text-muted">2036 West K–5 (' + esc(STATE.lrPacing) + ')</div><strong class="tabular" style="font-size:1.1rem;">' + west36Sim.toFixed(0) + " (" + west36Util.toFixed(1) + "%)</strong></div>" +
        '  <div class="card-subtle" style="padding:9px;"><div class="text-muted">2036 Seat Balance</div><strong class="tabular ' + (west36Headroom < 0 ? "text-err" : "text-ok") + '" style="font-size:1.1rem;">' + (west36Headroom >= 0 ? "+" : "") + west36Headroom.toFixed(0) + " / " + westCap + "</strong></div>" +
        "</div>";

      renderScorecard();
    }

    function renderScorecard() {
      var scen = STATE.tableScenario;
      var is2036 = scen === "2036-37 Base";
      document.querySelectorAll("#sim-table-scen-btns button").forEach(function (b) { b.classList.toggle("active", b.getAttribute("data-scen") === scen); });
      var tbLabel = STATE.transBasis === "exclude" ? "Net (Ex-Trans)" : (STATE.transBasis === "gross" ? "Net (100% Gross)" : "Net (30% Local)");
      var head =
        '<thead><tr><th>Policy Option</th><th class="num">Moves</th><th class="num">AR</th><th class="num">Art</th><th class="num">Deer Creek</th><th class="num">Woodward</th><th class="num">Walk &le;1 Mi</th><th class="num">+Routes</th><th class="num">&ge;95 / &ge;100</th><th class="num">' + esc(tbLabel) + "</th></tr></thead>";
      var rowsHtml = data.options.map(function (opt) {
        var vt = opt.v4_transport;
        var u = is2036 ? opt.outlook_2036_base.west_utils : opt.variants[scen].schools_util_pct;
        var ge = is2036 ? (opt.outlook_2036_base.west_ge_95 + " / " + opt.outlook_2036_base.west_ge_100) : (opt.variants[scen].schools_ge_95 + " / " + opt.variants[scen].schools_ge_100);
        var netVal = STATE.transBasis === "exclude" ? opt.finance_10yr.net_10yr_true_savings_ex_replacement : (STATE.transBasis === "gross" ? vt.net_10yr_after_transport_gross_usd : vt.net_10yr_after_transport_local_usd);
        var shortLbl = FRIENDLY_PRESETS[opt.option_id] || opt.short_label;
        return (
          '<tr class="clickable-row ' + (opt.option_id === STATE.optionId ? "row-selected" : "") + '" data-opt-id="' + esc(opt.option_id) + '">' +
          "<td><strong>" + esc(shortLbl) + '</strong><div class="text-muted" style="font-size:11.5px;">' + esc(opt.option_label) + "</div></td>" +
          '<td class="num">' + opt.reassigned_2028_29.toFixed(0) + "</td>" +
          '<td class="num">' + (opt.sim.ar_closes ? '<span class="text-muted">Closed</span>' : u["Alberta Rider"].toFixed(1) + "%") + "</td>" +
          '<td class="num"><span class="' + utilBadgeClass(u["Art Rutkin"]) + '">' + u["Art Rutkin"].toFixed(1) + "%</span></td>" +
          '<td class="num"><span class="' + utilBadgeClass(u["Deer Creek"]) + '">' + u["Deer Creek"].toFixed(1) + "%</span></td>" +
          '<td class="num">' + (opt.sim.mw_closes ? '<span class="text-muted">Closed</span>' : u["Mary Woodward"].toFixed(1) + "%") + "</td>" +
          '<td class="num">' + vt.walk_zone_pct_base.toFixed(1) + "%</td>" +
          '<td class="num">' + vt.perm_total_routes_base.toFixed(1) + "</td>" +
          '<td class="num">' + ge + "</td>" +
          '<td class="num"><strong class="' + (netVal < 0 ? "text-err" : (netVal > 0 ? "text-ok" : "")) + '">' + fmtUsdM(netVal) + "</strong></td>" +
          "</tr>"
        );
      }).join("");
      var tbl = document.getElementById("sim-scorecard-table");
      tbl.innerHTML = head + "<tbody>" + rowsHtml + "</tbody>";
      tbl.querySelectorAll("tbody tr").forEach(function (tr) {
        tr.addEventListener("click", function () {
          STATE.optionId = tr.getAttribute("data-opt-id");
          document.getElementById("sim-opt-select").value = STATE.optionId;
          syncSplit();
          render();
          window.scrollTo({ top: 120, behavior: "smooth" });
        });
      });
    }

    render();
  }

  /* ================= PAGE 3: MAP & LIVE STREET LOOKUP ================= */
  function initMapPage() {
    var data = window.TTSD_DATA;
    var METRICS = [
      { key: "util_2026_27_pct", label: "Nov 2026 Utilization %", fmt: function (v) { return v.toFixed(1) + "%"; }, tone: "risk" },
      { key: "incremental_k5_2027_31", label: "2027–31 New Housing K–5", fmt: function (v) { return (v >= 0 ? "+" : "") + v.toFixed(1); }, tone: "risk" },
      { key: "acs_65_plus_pct", label: "ACS 65+ Householders %", fmt: function (v) { return v.toFixed(1) + "%"; }, tone: "warn" },
      { key: "acs_kids_lt18_pct", label: "ACS Households w/ Kids <18 %", fmt: function (v) { return v.toFixed(1) + "%"; }, tone: "good" },
      { key: "sfr_1990_2009_pct", label: "1990–2009 Built SFR %", fmt: function (v) { return v.toFixed(1) + "%"; }, tone: "warn" },
      { key: "sfr_resale_5yr_pct", label: "5-Yr Existing Home Resale %", fmt: function (v) { return v.toFixed(1) + "%"; }, tone: "blue" },
      { key: "sale_price_2022_25", label: "2022–25 Median Sale Price", fmt: function (v) { return "$" + Math.round(v / 1000) + "k"; }, tone: "blue" }
    ];
    var STATE = {
      layer: "option0",
      metric: "util_2026_27_pct",
      selectedSchool: "Alberta Rider",
      selectedShift: 4,
      showPins: true,
      showWalkCircles: true,
      streetQuery: "",
      streetFilter: "all",
      selectedStreetIdx: null
    };

    function fillColor(val, minV, maxV, tone) {
      var t = maxV > minV ? Math.max(0, Math.min(1, (val - minV) / (maxV - minV))) : 0.5;
      var pct = Math.round(18 + t * 66);
      var base = "#1a73e8";
      if (tone === "risk") base = t > 0.7 ? "#d93025" : (t > 0.42 ? "#e37400" : "#1a73e8");
      else if (tone === "good") base = "#188038";
      else if (tone === "warn") base = "#e37400";
      return "color-mix(in srgb, " + base + " " + pct + "%, var(--card-bg))";
    }

    function renderMap() {
      document.querySelectorAll("#map-layer-pills button").forEach(function (b) { b.classList.toggle("active", b.getAttribute("data-layer") === STATE.layer); });
      document.getElementById("map-metric-wrap").classList.toggle("hidden", STATE.layer !== "current");
      document.querySelectorAll("[data-quick-school]").forEach(function (b) { b.classList.toggle("active", b.getAttribute("data-quick-school") === STATE.selectedSchool); });

      var mDef = METRICS.find(function (m) { return m.key === STATE.metric; });
      var vals = data.schools.map(function (s) { return Number(s.metrics[mDef.key] || 0); });
      var minV = Math.min.apply(null, vals), maxV = Math.max.apply(null, vals);

      var svg = document.getElementById("map-svg");
      var html = '<rect x="0" y="0" width="760" height="520" fill="var(--map-bg)" />';

      if (STATE.layer === "option1") {
        data.option1_boundaries.forEach(function (b) {
          var isSel = b.name === STATE.selectedSchool;
          var fill = b.boundary_modified ? "color-mix(in srgb, #188038 28%, var(--card-bg))" : "var(--surface)";
          html += '<path class="map-zone" data-school="' + esc(b.name) + '" d="' + esc(b.svg_path) + '" fill="' + fill + '" fill-rule="evenodd" stroke="' + (isSel ? "var(--ink)" : "#64748b") + '" stroke-width="' + (isSel ? "3.2" : "1.3") + '" style="cursor:pointer;" />';
        });
      } else {
        data.schools.forEach(function (s) {
          var isSel = s.name === STATE.selectedSchool;
          var fill = STATE.layer === "current" ? fillColor(Number(s.metrics[mDef.key] || 0), minV, maxV, mDef.tone) : "var(--surface)";
          html += '<path class="map-zone" data-school="' + esc(s.name) + '" d="' + esc(s.map.svg_path) + '" fill="' + fill + '" fill-rule="evenodd" stroke="' + (isSel ? "var(--ink)" : "#64748b") + '" stroke-width="' + (isSel ? "3" : "1.2") + '" style="cursor:pointer;" />';
        });
      }

      if (STATE.layer === "option0") {
        data.shifts.forEach(function (sh) {
          var isSelSh = sh.shift_num === STATE.selectedShift;
          html += '<path class="map-shift-poly" data-shift="' + sh.shift_num + '" d="' + esc(sh.svg_path) + '" fill="' + esc(sh.color) + '" fill-opacity="' + (isSelSh ? "0.52" : "0.28") + '" fill-rule="evenodd" stroke="' + esc(sh.color) + '" stroke-width="' + (isSelSh ? "2.6" : "1.3") + '" style="cursor:pointer;" />';
        });
      }

      var walkR = data.map_meta.walk_circle_svg_r || 51.8;
      if (STATE.showWalkCircles) {
        data.schools.forEach(function (s) {
          var isSel = s.name === STATE.selectedSchool;
          html += '<circle cx="' + s.map.pin_x + '" cy="' + s.map.pin_y + '" r="' + walkR + '" fill="none" stroke="' + (isSel ? "var(--blue)" : "#64748b") + '" stroke-width="' + (isSel ? "2" : "1") + '" stroke-dasharray="4 3" opacity="' + (isSel ? "0.95" : "0.42") + '" style="pointer-events:none;" />';
        });
      }

      if (STATE.layer === "option0") {
        var SH_OFF = { 1: { dx: 24, dy: -16 }, 2: { dx: 18, dy: 6 }, 4: { dx: 24, dy: 24 }, 7: { dx: -22, dy: -18 } };
        data.shifts.forEach(function (sh) {
          var so = SH_OFF[sh.shift_num] || { dx: 0, dy: 0 };
          var bx = sh.label_x + so.dx, by = sh.label_y + so.dy;
          html += '<g class="map-shift-poly" data-shift="' + sh.shift_num + '" style="cursor:pointer;"><circle cx="' + bx + '" cy="' + by + '" r="8.5" fill="' + esc(sh.color) + '" stroke="#ffffff" stroke-width="1.5" />' +
            '<text x="' + bx + '" y="' + (by + 3.2) + '" text-anchor="middle" fill="#ffffff" font-size="9.5" font-weight="800">#' + sh.shift_num + "</text></g>";
        });
      }

      var OFF = { "Alberta Rider": { dx: 2, dy: -12 }, "Deer Creek": { dx: -14, dy: 8 }, "Bridgeport": { dx: 12, dy: 8 }, "Metzger": { dx: -14, dy: 12 }, "Mary Woodward": { dx: -16, dy: -6 } };
      data.schools.forEach(function (s) {
        var off = OFF[s.name] || { dx: 0, dy: 0 };
        var lx = s.map.label_x + off.dx, ly = s.map.label_y + off.dy;
        var isSel = s.name === STATE.selectedSchool;
        var subTxt = STATE.layer === "current"
          ? mDef.fmt(Number(s.metrics[mDef.key] || 0))
          : (STATE.layer === "option0" && (s.name === "Alberta Rider" || s.name === "Metzger" || s.name === "Bridgeport")
              ? (s.name === "Alberta Rider" ? "Closed (Opt 0)" : "TWI Magnet")
              : (s.metrics.util_2026_27_pct + "%"));
        html += '<g style="pointer-events:none;paint-order:stroke fill;stroke:var(--map-label-halo);stroke-width:3.5px;stroke-linejoin:round;">' +
          '<text x="' + lx + '" y="' + (ly - 4) + '" text-anchor="middle" fill="var(--ink)" font-size="10.5" font-weight="' + (isSel ? "800" : "600") + '">' + esc(s.short_name) + "</text>" +
          '<text x="' + lx + '" y="' + (ly + 9) + '" text-anchor="middle" fill="var(--ink)" font-size="10.5" font-weight="700">' + esc(subTxt) + "</text>" +
          "</g>";
      });

      if (STATE.showPins) {
        data.schools.forEach(function (s) {
          var isSel = s.name === STATE.selectedSchool;
          html += '<circle cx="' + s.map.pin_x + '" cy="' + s.map.pin_y + '" r="' + (isSel ? "5.5" : "4") + '" fill="' + (isSel ? "var(--blue)" : "var(--ink)") + '" stroke="#ffffff" stroke-width="1.5" style="pointer-events:none;" />';
        });
      }

      if (STATE.selectedStreetIdx !== null && data.street_lookup.rows[STATE.selectedStreetIdx]) {
        var sr = data.street_lookup.rows[STATE.selectedStreetIdx];
        var sx = sr[12], sy = sr[13];
        html += '<g style="pointer-events:none;"><circle cx="' + sx + '" cy="' + sy + '" r="11" fill="var(--red)" fill-opacity="0.22" stroke="var(--red)" stroke-width="2" />' +
          '<circle cx="' + sx + '" cy="' + sy + '" r="4.5" fill="var(--red)" stroke="#ffffff" stroke-width="1.5" />' +
          '<text x="' + sx + '" y="' + (sy - 13) + '" text-anchor="middle" fill="var(--red)" font-size="10.5" font-weight="800" style="paint-order:stroke fill;stroke:var(--map-label-halo);stroke-width:3px;">' + esc(sr[0]) + "</text></g>";
      }

      // Legend bottom-left
      var legTitle = STATE.layer === "current" ? mDef.label : (STATE.layer === "option0" ? "Option 0 (2028–29 Shifts #1–#9)" : "Option 1 (West Redraw Concept)");
      var legSub = STATE.layer === "current" ? ("Low " + mDef.fmt(minV) + " · High " + mDef.fmt(maxV)) : (STATE.showWalkCircles ? "Dashed circles = 1.0-mi road walk zone" : "Click zone or shift # to inspect");
      html += '<g transform="translate(14, 444)"><rect x="0" y="0" width="232" height="62" rx="8" fill="var(--card-bg)" stroke="var(--border)" />' +
        '<text x="11" y="21" fill="var(--ink)" font-size="11" font-weight="700">' + esc(legTitle) + "</text>" +
        '<text x="11" y="39" fill="var(--muted)" font-size="10.5">' + esc(legSub) + "</text>" +
        '<text x="11" y="53" fill="var(--muted)" font-size="10">EPSG:2913 · 1.28x road circuity</text></g>';

      svg.innerHTML = html;
      svg.querySelectorAll(".map-zone").forEach(function (el) {
        var sName = el.getAttribute("data-school");
        var s = data.schools.find(function (x) { return x.name === sName; });
        el.addEventListener("click", function () { STATE.selectedSchool = sName; renderMap(); });
        el.addEventListener("mousemove", function (e) {
          showTip(e, "<strong>" + esc(s.name) + "</strong><br>Nov 2026: " + s.prelim_2026_27 + " / " + s.capacities.closure + " (" + s.metrics.util_2026_27_pct + "%)<br>" + esc(mDef.label) + ": " + esc(mDef.fmt(Number(s.metrics[mDef.key] || 0))));
        });
        el.addEventListener("mouseleave", hideTip);
      });
      svg.querySelectorAll(".map-shift-poly").forEach(function (el) {
        var snum = parseInt(el.getAttribute("data-shift"), 10);
        var sh = data.shifts.find(function (x) { return x.shift_num === snum; });
        el.addEventListener("click", function (e) { e.stopPropagation(); STATE.selectedShift = snum; renderMap(); });
        el.addEventListener("mousemove", function (e) {
          showTip(e, "<strong>Shift #" + sh.shift_num + " (" + esc(sh.map_ref) + ")</strong><br>" + esc(sh.sending_school) + " &rarr; " + esc(sh.receiving_school) + "<br>" + sh.n_res_parcels.toLocaleString() + " parcels · " + sh.mean_current_road_mi.toFixed(2) + " &rarr; " + sh.mean_option0_road_mi.toFixed(2) + " mi");
        });
        el.addEventListener("mouseleave", hideTip);
      });

      renderProfile();
      renderShiftCard();
    }

    function renderProfile() {
      var s = data.schools.find(function (x) { return x.name === STATE.selectedSchool; });
      var m = s.metrics, cap = s.capacities;
      var sqWz = data.options.find(function (o) { return o.option_id === "Status_Quo_Baseline"; }).v4_transport.schools_walkzone[s.name];
      var o0Wz = data.options.find(function (o) { return o.option_id === "Option_0_TTSD_Proposed_B2"; }).v4_transport.schools_walkzone[s.name];
      var o1Wz = data.options.find(function (o) { return o.option_id === "Option_1_Keep_AR_West_Redraw"; }).v4_transport.schools_walkzone[s.name];
      document.getElementById("map-school-profile").innerHTML =
        '<div style="display:flex;justify-content:space-between;align-items:flex-start;gap:10px;margin-bottom:10px;">' +
        '  <div><h2 style="margin:0;font-size:1.15rem;">' + esc(s.name) + ' Elementary</h2><div class="text-muted" style="font-size:12px;">Built ' + cap.year_built + " · " + (s.west_side ? "West-Side Super-Zone" : "Central / East TTSD") + "</div></div>" +
        '  <span class="' + utilBadgeClass(m.util_2026_27_pct) + '">' + m.util_2026_27_pct + "% Util</span>" +
        "</div>" +
        '<div class="grid-2" style="gap:8px;font-size:12.5px;">' +
        '  <div class="card-subtle" style="padding:9px;"><div class="text-muted">Nov 2026 / Cap</div><strong class="tabular">' + s.prelim_2026_27 + " / " + cap.closure + " (LRFP " + cap.lrfp_main + ")</strong></div>" +
        '  <div class="card-subtle" style="padding:9px;"><div class="text-muted">2031–32 v1 &rarr; v2</div><strong class="tabular">' + m.v1_base_2031_32 + " &rarr; " + m.v2_base_2031_32 + " (+" + m.incremental_k5_2027_31 + ")</strong></div>" +
        '  <div class="card-subtle" style="padding:9px;"><div class="text-muted">Walk &le;1 Mi (SQ / Opt 1)</div><strong class="tabular">' + sqWz.walk_pct.toFixed(1) + "% / " + o1Wz.walk_pct.toFixed(1) + "%</strong></div>" +
        '  <div class="card-subtle" style="padding:9px;"><div class="text-muted">Opt 0 Walk % (Mean Mi)</div><strong class="tabular">' + (o0Wz.status === "closed" ? "Closed" : o0Wz.walk_pct.toFixed(1) + "% (" + o0Wz.mean_mi.toFixed(2) + " mi)") + "</strong></div>" +
        '  <div class="card-subtle" style="padding:9px;"><div class="text-muted">ACS 65+ / Kids &lt;18</div><strong class="tabular">' + m.acs_65_plus_pct + "% (#" + m.rank_65_plus + ") / " + m.acs_kids_lt18_pct + "% (#" + m.rank_kids_lt18 + ")</strong></div>" +
        '  <div class="card-subtle" style="padding:9px;"><div class="text-muted">5-Yr Resale / Price</div><strong class="tabular">' + m.sfr_resale_5yr_pct + "% (#" + m.rank_resale_5yr + ") · " + fmtUsd(m.sale_price_2022_25) + "</strong></div>" +
        "</div>";
    }

    function renderShiftCard() {
      var sh = data.shifts.find(function (x) { return x.shift_num === STATE.selectedShift; }) || data.shifts[0];
      document.getElementById("map-shift-card").innerHTML =
        '<div style="display:flex;justify-content:space-between;align-items:center;gap:8px;flex-wrap:wrap;margin-bottom:8px;">' +
        '  <h3 style="margin:0;">Shift #' + sh.shift_num + ": " + esc(sh.sending_school) + " &rarr; " + esc(sh.receiving_school) + "</h3>" +
        '  <span class="badge badge-info">' + esc(sh.map_ref) + " · " + sh.reported_movers_k3 + " K–3 movers</span>" +
        "</div>" +
        '<div style="display:flex;gap:5px;flex-wrap:wrap;margin-bottom:10px;">' +
        data.shifts.map(function (x) {
          return '<button type="button" class="pill-btn map-pick-shift' + (x.shift_num === sh.shift_num ? " active" : "") + '" data-sh="' + x.shift_num + '" style="padding:3px 9px;font-size:11.5px;">#' + x.shift_num + "</button>";
        }).join("") +
        "</div>" +
        '<div class="grid-2" style="gap:8px;font-size:12.5px;">' +
        '  <div class="card-subtle" style="padding:8px;"><div class="text-muted">Res. Parcels (Fam-Elig)</div><strong class="tabular">' + sh.n_res_parcels.toLocaleString() + " (" + sh.n_family_eligible_res.toLocaleString() + ")</strong></div>" +
        '  <div class="card-subtle" style="padding:8px;"><div class="text-muted">Road Mi (Cur &rarr; Opt 0)</div><strong class="tabular">' + sh.mean_current_road_mi.toFixed(2) + " &rarr; " + sh.mean_option0_road_mi.toFixed(2) + " (" + (sh.mean_delta_road_mi >= 0 ? "+" : "") + sh.mean_delta_road_mi.toFixed(2) + ")</strong></div>" +
        '  <div class="card-subtle" style="padding:8px;"><div class="text-muted">Lose / Gain &le;1 Mi Lots</div><strong class="tabular text-err">' + sh.parcels_losing_walk_zone.toLocaleString() + ' lost</strong> / <strong class="text-ok">' + sh.parcels_gaining_walk_zone.toLocaleString() + " gained</strong></div>" +
        '  <div class="card-subtle" style="padding:8px;"><div class="text-muted">2020 DHC Age 0–9</div><strong class="tabular">' + sh.dhc_2020_age_0_9.toFixed(0) + " children</strong></div>" +
        "</div>" +
        '<div class="tech-detail">' + esc(sh.neighborhood_desc) + " Top streets: " + esc(sh.top_streets) + ". " + esc(data.map_meta.shift_5_note) + "</div>";

      document.querySelectorAll(".map-pick-shift").forEach(function (b) {
        b.addEventListener("click", function () {
          STATE.selectedShift = parseInt(b.getAttribute("data-sh"), 10);
          STATE.layer = "option0";
          renderMap();
        });
      });
    }

    function renderSubmarkets() {
      var sub = data.alberta_rider_submarkets;
      var bm = sub.submarkets[0], kc = sub.submarkets[1];
      document.getElementById("map-submarket-card").innerHTML =
        '<h3 style="margin-bottom:4px;">Alberta Rider Paradox: Two Sub-Markets</h3>' +
        '<div class="grid-2" style="gap:8px;font-size:12px;">' +
        '  <div class="card-subtle" style="padding:9px;border-left:3px solid var(--amber);"><strong class="text-warn">King City 55+</strong><div class="tabular">' + kc.n_sfr_parcels + " SFR + " + kc.n_mfr_102_condos + " condos</div><div class=\"tabular\">" + fmtUsd(kc.sfr_median_sale_price_2022_2025) + " · " + kc.sfr_pct_resale_turnover_5yr_2021_2025 + "% resale · ~0 kids</div></div>" +
        '  <div class="card-subtle" style="padding:9px;border-left:3px solid var(--blue);"><strong class="text-blue">Bull Mountain</strong><div class="tabular">' + bm.n_sfr_parcels + " SFR · " + bm.sfr_pct_built_1990_2009 + '% 1990–09</div><div class="tabular">' + fmtUsd(bm.sfr_median_sale_price_2022_2025) + " · " + bm.sfr_pct_resale_turnover_5yr_2021_2025 + "% resale · GPR 1.005</div></div>" +
        "</div>";
    }

    function renderStreetLookup() {
      var rows = data.street_lookup.rows;
      var q = STATE.streetQuery.trim().toUpperCase();
      var matches = [];
      for (var i = 0; i < rows.length; i++) {
        var r = rows[i];
        var st = r[0], city = r[1], cur = r[2], sh = r[3], opt0 = r[4], opt1 = r[5], loses = r[10];
        if (STATE.streetFilter === "loses_walk" && !loses) continue;
        if (STATE.streetFilter === "shift_1" && sh !== 1) continue;
        if (STATE.streetFilter === "shift_3" && sh !== 3) continue;
        if (STATE.streetFilter === "shift_4" && sh !== 4) continue;
        if (STATE.streetFilter === "shift_7_8" && sh !== 7 && sh !== 8) continue;
        if (STATE.streetFilter === "opt1_changed" && cur === opt1) continue;
        if (q && (st + " " + city + " " + cur + " " + opt0 + " " + opt1).toUpperCase().indexOf(q) === -1) continue;
        matches.push({ idx: i, r: r });
      }
      var shown = matches.slice(0, 40);
      document.getElementById("map-street-count").textContent = matches.length.toLocaleString() + " matching street segments (showing " + shown.length + " of 1,696 total across 26,881 parcels, zero PII)";

      var selCard = document.getElementById("map-street-selected-card");
      if (STATE.selectedStreetIdx !== null && rows[STATE.selectedStreetIdx]) {
        var sr = rows[STATE.selectedStreetIdx];
        var dMi = sr[9];
        selCard.classList.remove("hidden");
        selCard.innerHTML =
          '<div style="display:flex;justify-content:space-between;align-items:center;gap:10px;flex-wrap:wrap;margin-bottom:8px;">' +
          '  <div><strong style="font-size:1.05rem;">' + esc(sr[0]) + "</strong> <span class=\"badge badge-info\">" + esc(sr[1]) + "</span> <span class=\"text-muted\" style=\"font-size:12px;\">" + sr[6] + " residential parcels</span></div>" +
          (sr[10] ? '<span class="badge badge-err">Loses &le;1.0 Mi Walk Zone in Opt 0</span>' : (sr[8] <= 1.0 ? '<span class="badge badge-ok">Inside &le;1.0 Mi Walk Zone</span>' : '<span class="badge badge-neutral">&gt;1.0 Mi Bus Eligible</span>')) +
          "</div>" +
          '<div class="grid-3" style="gap:10px;font-size:13px;">' +
          '  <div class="card-subtle" style="padding:10px;"><div class="text-muted">Current (2026–27)</div><strong>' + esc(sr[2]) + '</strong><div class="tabular">' + sr[7].toFixed(2) + " mi road proxy</div></div>" +
          '  <div class="card-subtle" style="padding:10px;"><div class="text-muted">Option 0 (2028–29' + (sr[3] > 0 ? " · Shift #" + sr[3] : "") + ')</div><strong>' + esc(sr[4]) + '</strong><div class="tabular">' + sr[8].toFixed(2) + " mi (" + (dMi >= 0 ? "+" : "") + dMi.toFixed(2) + " mi)</div></div>" +
          '  <div class="card-subtle" style="padding:10px;"><div class="text-muted">Option 1 (West Redraw)</div><strong>' + esc(sr[5]) + '</strong><div class="tabular">' + sr[11].toFixed(2) + " mi road proxy</div></div>" +
          "</div>";
      } else {
        selCard.classList.add("hidden");
      }

      var tbl = document.getElementById("map-street-table");
      tbl.innerHTML =
        '<thead><tr><th>Normalized Street (Zero PII)</th><th>City</th><th>Current School</th><th>Opt 0 (Shift)</th><th>Opt 1</th><th class="num">Parcels</th><th class="num">Cur Mi</th><th class="num">Opt 0 Mi (Delta)</th><th class="num">Opt 1 Mi</th><th>Walk Zone</th></tr></thead><tbody>' +
        shown.map(function (m) {
          var r = m.r;
          var isSel = m.idx === STATE.selectedStreetIdx;
          var badge = r[10] ? '<span class="badge badge-err">Loses Walk</span>' : (r[8] <= 1.0 ? '<span class="badge badge-ok">&le;1.0 Mi</span>' : '<span class="badge badge-neutral">Bus</span>');
          return (
            '<tr class="clickable-row' + (isSel ? " row-selected" : "") + '" data-st-idx="' + m.idx + '">' +
            "<td><strong>" + esc(r[0]) + "</strong></td>" +
            "<td>" + esc(r[1]) + "</td>" +
            "<td>" + esc(r[2]) + "</td>" +
            "<td>" + esc(r[4]) + (r[3] > 0 ? ' <span class="badge badge-info">#' + r[3] + "</span>" : "") + "</td>" +
            "<td>" + esc(r[5]) + "</td>" +
            '<td class="num">' + r[6] + "</td>" +
            '<td class="num">' + r[7].toFixed(2) + "</td>" +
            '<td class="num">' + r[8].toFixed(2) + " (" + (r[9] >= 0 ? "+" : "") + r[9].toFixed(2) + ")</td>" +
            '<td class="num">' + r[11].toFixed(2) + "</td>" +
            "<td>" + badge + "</td>" +
            "</tr>"
          );
        }).join("") +
        "</tbody>";

      tbl.querySelectorAll("tbody tr").forEach(function (tr) {
        tr.addEventListener("click", function () {
          STATE.selectedStreetIdx = parseInt(tr.getAttribute("data-st-idx"), 10);
          var sr = rows[STATE.selectedStreetIdx];
          if (sr[3] > 0) STATE.selectedShift = sr[3];
          STATE.selectedSchool = sr[2];
          renderStreetLookup();
          renderMap();
        });
      });
    }

    var mSel = document.getElementById("map-metric-select");
    mSel.innerHTML = METRICS.map(function (m) { return '<option value="' + m.key + '">' + esc(m.label) + "</option>"; }).join("");
    mSel.value = STATE.metric;
    mSel.addEventListener("change", function () { STATE.metric = mSel.value; renderMap(); });

    document.querySelectorAll("#map-layer-pills button").forEach(function (b) {
      b.addEventListener("click", function () { STATE.layer = b.getAttribute("data-layer"); renderMap(); });
    });
    document.querySelectorAll("[data-quick-school]").forEach(function (b) {
      b.addEventListener("click", function () { STATE.selectedSchool = b.getAttribute("data-quick-school"); renderMap(); });
    });
    document.getElementById("map-chk-pins").addEventListener("change", function (e) { STATE.showPins = e.target.checked; renderMap(); });
    document.getElementById("map-chk-walk").addEventListener("change", function (e) { STATE.showWalkCircles = e.target.checked; renderMap(); });

    document.getElementById("map-street-search").addEventListener("input", function (e) {
      STATE.streetQuery = e.target.value;
      renderStreetLookup();
    });
    document.querySelectorAll("#map-street-filter-pills button").forEach(function (b) {
      b.addEventListener("click", function () {
        STATE.streetFilter = b.getAttribute("data-sf");
        document.querySelectorAll("#map-street-filter-pills button").forEach(function (x) { x.classList.toggle("active", x === b); });
        renderStreetLookup();
      });
    });

    renderMap();
    renderSubmarkets();
    renderStreetLookup();
  }

  /* ================= PAGE 4: FORECAST (2015-2037) ================= */
  function initForecastPage() {
    var data = window.TTSD_DATA;
    var STATE = { entity: "District Neighborhood K-5", zeroAxis: true, showPi: true, showV1: true, showFlo: true, showClosure: true, showVintages: false, lrPacing: "Base", lrKeepAr: true, btMode: "horizon" };

    function buildLinePath(pts, xPx, yPx) {
      var d = "", pen = false;
      pts.forEach(function (p) {
        if (p.value == null) { pen = false; return; }
        d += (pen ? "L" : "M") + xPx(p.year).toFixed(1) + "," + yPx(p.value).toFixed(1);
        pen = true;
      });
      return d;
    }

    function renderForecast() {
      var ent = data.forecast_entities[STATE.entity];
      if (!ent) return;
      var isDist = STATE.entity === "District Neighborhood K-5";
      document.getElementById("ev-chart-title").textContent = ent.label + " (2015–2031)";
      var flo35 = ent.flo_dec_2025.find(function (p) { return p.year === 2035; });
      document.getElementById("ev-flo-badge").textContent = flo35
        ? "FLO Dec. 2025 (2035–36): " + flo35.value.toFixed(0) + " vs. Our Forecast (2031–32): " + ent.v2_base[ent.v2_base.length - 1].toFixed(1)
        : "Our Forecast w/ Homes (2031–32): " + ent.v2_base[ent.v2_base.length - 1].toFixed(1);

      var allY = [ent.prelim_2026_27];
      ent.ode_2015_2025.forEach(function (p) { if (p.value != null) allY.push(p.value); });
      ent.v2_base.forEach(function (v) { allY.push(v); });
      if (STATE.showV1) ent.v1_base.forEach(function (v) { allY.push(v); });
      if (STATE.showPi) { ent.p10.forEach(function (v) { allY.push(v); }); ent.p90.forEach(function (v) { allY.push(v); }); }
      if (STATE.showFlo) ent.flo_dec_2025.filter(function (p) { return p.year <= 2031; }).forEach(function (p) { allY.push(p.value); });
      if (isDist && STATE.showClosure) allY.push(3953);
      if (STATE.showVintages) ent.historical_vintages.forEach(function (hv) { hv.points.forEach(function (p) { allY.push(p.value); }); });

      var rawMin = Math.min.apply(null, allY), rawMax = Math.max.apply(null, allY), span = Math.max(40, rawMax - rawMin);
      var yMin = 0, yMax = 600, ticks = [];
      if (STATE.zeroAxis) {
        var steps = [100, 200, 500, 1000, 2000];
        var step = 1000;
        for (var si = 0; si < steps.length; si++) {
          if (Math.ceil((rawMax * 1.05) / steps[si]) <= 7) { step = steps[si]; break; }
        }
        var nTicks = Math.max(4, Math.ceil((rawMax * 1.05) / step));
        yMin = 0;
        yMax = nTicks * step;
        for (var ti = 0; ti <= nTicks; ti++) ticks.push(ti * step);
      } else {
        yMin = Math.max(0, Math.floor((rawMin - span * 0.12) / 10) * 10);
        yMax = Math.ceil((rawMax + span * 0.12) / 10) * 10;
        for (var zi = 0; zi <= 5; zi++) ticks.push(yMin + ((yMax - yMin) * zi) / 5);
      }

      document.querySelectorAll("#ev-axis-pills button").forEach(function (b) {
        b.classList.toggle("active", (b.getAttribute("data-axis") === "zero") === STATE.zeroAxis);
      });
      var clsWrap = document.getElementById("ev-chk-closure-wrap");
      if (clsWrap) clsWrap.style.display = isDist ? "" : "none";

      var axisNote = document.getElementById("ev-axis-note");
      if (axisNote) {
        axisNote.textContent = STATE.zeroAxis
          ? "Y-axis anchored at 0 (0–" + yMax.toLocaleString() + " students): shows true scale of the trend"
          : "Zoomed Y-axis (" + yMin.toLocaleString() + "–" + yMax.toLocaleString() + " students): magnifies year-to-year swings";
      }

      var leg = document.getElementById("ev-traj-legend");
      if (leg) {
        leg.innerHTML =
          '<span style="display:inline-flex;align-items:center;gap:6px;"><span style="width:16px;height:3px;background:var(--ink);display:inline-block;border-radius:2px;"></span>Actual State Counts + Nov. \'26</span>' +
          '<span style="display:inline-flex;align-items:center;gap:6px;"><span style="width:16px;height:3px;background:var(--chart-blue);display:inline-block;border-radius:2px;"></span>Our Forecast (w/ Homes)</span>' +
          (STATE.showV1 ? '<span style="display:inline-flex;align-items:center;gap:6px;"><span style="width:16px;height:0;border-top:2.5px dashed var(--chart-cyan);display:inline-block;"></span>Without New Homes</span>' : "") +
          (STATE.showFlo ? '<span style="display:inline-flex;align-items:center;gap:6px;"><span style="width:16px;height:0;border-top:2.5px dotted var(--chart-amber);display:inline-block;"></span>FLO Dec. 2025</span>' : "") +
          (isDist && STATE.showClosure ? '<span style="display:inline-flex;align-items:center;gap:6px;"><span style="width:9px;height:9px;background:var(--red);border-radius:50%;display:inline-block;"></span>District Report 2028–29 (3,953)</span>' : "");
      }

      var padL = 52, padR = 24, padT = 22, padB = 34, W = 740, H = 340, plotW = W - padL - padR, plotH = H - padT - padB;
      var xPx = function (yr) { return padL + ((yr - 2015) / 16) * plotW; };
      var yPx = function (val) { return padT + plotH - ((val - yMin) / Math.max(1, yMax - yMin)) * plotH; };
      var halo = 'paint-order:stroke;stroke:var(--card-bg);stroke-width:3.5px;stroke-linejoin:round;';

      var html = "";
      ticks.forEach(function (val) {
        var y = yPx(val).toFixed(1), isZero = val === 0;
        html += '<line x1="' + padL + '" y1="' + y + '" x2="' + (W - padR) + '" y2="' + y + '" stroke="' + (isZero ? "var(--ink)" : "var(--border-light)") + '" stroke-width="' + (isZero ? "1.3" : "1") + '" opacity="' + (isZero ? "0.65" : "1") + '" />';
        html += '<text x="' + (padL - 8) + '" y="' + (parseFloat(y) + 4) + '" text-anchor="end" fill="var(--muted)" font-size="11.5">' + Math.round(val).toLocaleString() + "</text>";
      });
      for (var yr = 2015; yr <= 2031; yr += 2) {
        html += '<text x="' + xPx(yr).toFixed(1) + '" y="' + (H - 10) + '" text-anchor="middle" fill="var(--muted)" font-size="11.5">' + yr + "-" + String(yr + 1).slice(-2) + "</text>";
      }
      html += '<line x1="' + xPx(2026).toFixed(1) + '" y1="' + padT + '" x2="' + xPx(2026).toFixed(1) + '" y2="' + (H - padB) + '" stroke="var(--border)" stroke-dasharray="4 3" />';
      html += '<text x="' + (xPx(2026) + 5).toFixed(1) + '" y="' + (padT + 12) + '" fill="var(--muted)" font-size="10.5" font-weight="600">Nov. 2026 Start</text>';

      if (STATE.showVintages) {
        ent.historical_vintages.forEach(function (hv) {
          var d = buildLinePath(hv.points, xPx, yPx);
          if (d) html += '<path d="' + d + '" fill="none" stroke="var(--muted)" stroke-width="1.2" opacity="0.32" />';
        });
      }
      if (STATE.showPi) {
        var yrs = ent.forecast_years;
        var poly80 = yrs.map(function (y, idx) { return xPx(y).toFixed(1) + "," + yPx(ent.p90[idx]).toFixed(1); }).concat(yrs.slice().reverse().map(function (y, idx) { return xPx(y).toFixed(1) + "," + yPx(ent.p10[yrs.length - 1 - idx]).toFixed(1); })).join(" ");
        var poly50 = yrs.map(function (y, idx) { return xPx(y).toFixed(1) + "," + yPx(ent.p75[idx]).toFixed(1); }).concat(yrs.slice().reverse().map(function (y, idx) { return xPx(y).toFixed(1) + "," + yPx(ent.p25[yrs.length - 1 - idx]).toFixed(1); })).join(" ");
        html += '<polygon points="' + poly80 + '" fill="var(--chart-blue)" opacity="0.14" /><polygon points="' + poly50 + '" fill="var(--chart-blue)" opacity="0.24" />';
      }
      var odeD = buildLinePath(ent.ode_2015_2025, xPx, yPx);
      if (odeD) html += '<path d="' + odeD + '" fill="none" stroke="var(--ink)" stroke-width="2.6" />';
      var ode25 = ent.ode_2015_2025.find(function (p) { return p.year === 2025; });
      if (ode25 && ode25.value != null) html += '<line x1="' + xPx(2025).toFixed(1) + '" y1="' + yPx(ode25.value).toFixed(1) + '" x2="' + xPx(2026).toFixed(1) + '" y2="' + yPx(ent.prelim_2026_27).toFixed(1) + '" stroke="var(--ink)" stroke-width="2" stroke-dasharray="3 2" />';
      if (STATE.showV1) html += '<path d="' + buildLinePath(ent.forecast_years.map(function (y, idx) { return { year: y, value: ent.v1_base[idx] }; }), xPx, yPx) + '" fill="none" stroke="var(--chart-cyan)" stroke-width="2.2" stroke-dasharray="6 4" />';
      html += '<path d="' + buildLinePath(ent.forecast_years.map(function (y, idx) { return { year: y, value: ent.v2_base[idx] }; }), xPx, yPx) + '" fill="none" stroke="var(--chart-blue)" stroke-width="2.9" />';
      if (STATE.showFlo) {
        var floPts = ent.flo_dec_2025.filter(function (p) { return p.year <= 2031; });
        if (floPts.length > 1) {
          html += '<path d="' + buildLinePath(floPts, xPx, yPx) + '" fill="none" stroke="var(--chart-amber)" stroke-width="2.4" stroke-dasharray="2 3" />';
          floPts.forEach(function (p) { html += '<circle cx="' + xPx(p.year).toFixed(1) + '" cy="' + yPx(p.value).toFixed(1) + '" r="3.4" fill="var(--chart-amber)" />'; });
        }
      }
      if (isDist && STATE.showClosure) {
        var cxC = xPx(2028), cyC = yPx(3953), lblYC = STATE.zeroAxis ? cyC + 30 : cyC + 20;
        html += '<line x1="' + cxC.toFixed(1) + '" y1="' + (cyC + 5).toFixed(1) + '" x2="' + cxC.toFixed(1) + '" y2="' + (lblYC - 12).toFixed(1) + '" stroke="var(--red)" stroke-width="1.2" stroke-dasharray="2 2" />';
        html += '<circle cx="' + cxC.toFixed(1) + '" cy="' + cyC.toFixed(1) + '" r="5" fill="var(--red)" stroke="var(--card-bg)" stroke-width="1.8" />';
        html += '<text x="' + cxC.toFixed(1) + '" y="' + lblYC.toFixed(1) + '" text-anchor="middle" fill="var(--red)" font-size="11.5" font-weight="700" style="' + halo + '">Closure Report: 3,953</text>';
      }

      var firstOde = ent.ode_2015_2025.find(function (p) { return p.value != null; });
      if (firstOde) {
        var sAnchor = firstOde.year === 2015 ? "start" : "end";
        var sTxtX = firstOde.year === 2015 ? xPx(firstOde.year) + 6 : xPx(firstOde.year) - 6;
        var sTxtY = firstOde.year === 2015 ? yPx(firstOde.value) - 8 : yPx(firstOde.value) + 4;
        html += '<circle cx="' + xPx(firstOde.year).toFixed(1) + '" cy="' + yPx(firstOde.value).toFixed(1) + '" r="3.5" fill="var(--ink)" />';
        html += '<text x="' + sTxtX.toFixed(1) + '" y="' + sTxtY.toFixed(1) + '" text-anchor="' + sAnchor + '" fill="var(--ink)" font-size="11" font-weight="700" style="' + halo + '">' + Math.round(firstOde.value).toLocaleString() + "</text>";
      }
      html += '<circle cx="' + xPx(2026).toFixed(1) + '" cy="' + yPx(ent.prelim_2026_27).toFixed(1) + '" r="4.5" fill="var(--ink)" stroke="var(--card-bg)" stroke-width="1.6" />';
      html += '<text x="' + (xPx(2026) - 6).toFixed(1) + '" y="' + (yPx(ent.prelim_2026_27) + 16).toFixed(1) + '" text-anchor="end" fill="var(--ink)" font-size="11" font-weight="700" style="' + halo + '">' + Math.round(ent.prelim_2026_27).toLocaleString() + "</text>";
      var end2031Val = ent.v2_base[ent.v2_base.length - 1];
      html += '<circle cx="' + xPx(2031).toFixed(1) + '" cy="' + yPx(end2031Val).toFixed(1) + '" r="4" fill="var(--chart-blue)" stroke="var(--card-bg)" stroke-width="1.3" />';
      html += '<text x="' + (xPx(2031) - 4).toFixed(1) + '" y="' + (yPx(end2031Val) - 10).toFixed(1) + '" text-anchor="end" fill="var(--chart-blue)" font-size="11" font-weight="700" style="' + halo + '">' + Math.round(end2031Val).toLocaleString() + "</text>";

      for (var ycol = 2015; ycol <= 2031; ycol++) {
        html += '<rect class="ev-hover-col" data-yr="' + ycol + '" x="' + (xPx(ycol) - plotW / 32).toFixed(1) + '" y="' + padT + '" width="' + (plotW / 16).toFixed(1) + '" height="' + plotH + '" fill="transparent" />';
      }

      var svg = document.getElementById("ev-traj-svg");
      svg.innerHTML = html;
      svg.querySelectorAll(".ev-hover-col").forEach(function (col) {
        col.addEventListener("mousemove", function (e) {
          var yr = parseInt(col.getAttribute("data-yr"), 10), sy = yr + "-" + String(yr + 1).slice(-2);
          var lines = ["<strong>" + esc(sy) + "</strong>"];
          var odeP = ent.ode_2015_2025.find(function (p) { return p.year === yr; });
          if (odeP && odeP.value != null) lines.push("State Audited Count: <strong>" + odeP.value.toFixed(0) + "</strong>");
          if (yr === 2026) lines.push("Nov. 2026 District Count: <strong>" + ent.prelim_2026_27.toFixed(0) + "</strong>");
          var fIdx = ent.forecast_years.indexOf(yr);
          if (fIdx >= 0) {
            lines.push("Our Forecast (w/ Homes): <strong>" + ent.v2_base[fIdx].toFixed(1) + "</strong> (80% likely range: " + ent.p10[fIdx].toFixed(0) + "&ndash;" + ent.p90[fIdx].toFixed(0) + ")");
            lines.push("Without New Homes: " + ent.v1_base[fIdx].toFixed(1));
          }
          var floP = ent.flo_dec_2025.find(function (p) { return p.year === yr; });
          if (floP) lines.push("FLO Analytics (Dec. 2025): " + floP.value.toFixed(0));
          if (isDist && yr === 2028) lines.push("Closure Report (Unpublished): <strong>3,953</strong>");
          showTip(e, lines.join("<br>"));
        });
        col.addEventListener("mouseleave", hideTip);
      });

      var trajKpis = document.getElementById("ev-traj-kpis");
      if (trajKpis) {
        var ode19 = ent.ode_2015_2025.find(function (p) { return p.year === 2019; });
        var flo28 = ent.flo_dec_2025.find(function (p) { return p.year === 2028; });
        var flo30 = ent.flo_dec_2025.find(function (p) { return p.year === 2030; });
        var v2_28 = ent.v2_base[2], v2_30 = ent.v2_base[4];
        var pctOfStart = firstOde ? ((ent.prelim_2026_27 / firstOde.value) * 100).toFixed(0) : "100";
        var pctChg26 = (((end2031Val - ent.prelim_2026_27) / Math.max(1, ent.prelim_2026_27)) * 100);
        var startLbl = firstOde ? (firstOde.year + "–" + String(firstOde.year + 1).slice(-2) + " Actual") : "Starting Count";
        var startSub = (ode19 && ode19.value != null && firstOde && firstOde.year < 2019)
          ? "2019–20 pre-COVID: " + Math.round(ode19.value).toLocaleString()
          : (ode25 && ode25.value != null ? "2025–26 audited: " + Math.round(ode25.value).toLocaleString() : "State audited count");
        var novSub = (firstOde && firstOde.year <= 2019)
          ? pctOfStart + "% of " + firstOde.year + "–" + String(firstOde.year + 1).slice(-2) + " level"
          : (firstOde ? ((ent.prelim_2026_27 - firstOde.value >= 0 ? "+" : "") + Math.round(ent.prelim_2026_27 - firstOde.value) + " since " + firstOde.year + " opening") : "Starting count");
        var c4Lbl = isDist ? "FLO vs. Closure ('29)" : "FLO Dec. 2025 ('30–31)";
        var c4Val = isDist
          ? "4,276 vs. 3,953"
          : ((flo30 ? Math.round(flo30.value).toLocaleString() : "—") + " vs. " + v2_30.toFixed(1));
        var c4Sub = isDist
          ? "FLO agrees; closure is -323"
          : ("FLO vs. Our forecast" + (flo35 ? " ('35: " + Math.round(flo35.value).toLocaleString() + ")" : ""));
        trajKpis.innerHTML =
          '<div class="card" style="padding:12px 14px;"><div class="text-muted" style="font-size:11px;font-weight:700;text-transform:uppercase;">' + esc(startLbl) + '</div><div class="kpi-val" style="font-size:1.3rem;">' + (firstOde ? Math.round(firstOde.value).toLocaleString() : "—") + '</div><div class="text-muted" style="font-size:11.5px;">' + esc(startSub) + "</div></div>" +
          '<div class="card" style="padding:12px 14px;"><div class="text-muted" style="font-size:11px;font-weight:700;text-transform:uppercase;">Nov. 2026 Start</div><div class="kpi-val" style="font-size:1.3rem;">' + Math.round(ent.prelim_2026_27).toLocaleString() + '</div><div class="text-muted" style="font-size:11.5px;">' + esc(novSub) + "</div></div>" +
          '<div class="card" style="padding:12px 14px;"><div class="text-muted" style="font-size:11px;font-weight:700;text-transform:uppercase;">Our 2031–32 Forecast</div><div class="kpi-val text-blue" style="font-size:1.3rem;">' + end2031Val.toFixed(1) + '</div><div class="text-muted" style="font-size:11.5px;">' + v2_28.toFixed(1) + " in 2028–29 (" + (pctChg26 >= 0 ? "+" : "") + pctChg26.toFixed(1) + "%)</div></div>" +
          '<div class="card" style="padding:12px 14px;"><div class="text-muted" style="font-size:11px;font-weight:700;text-transform:uppercase;">' + esc(c4Lbl) + '</div><div class="kpi-val" style="font-size:1.3rem;">' + esc(c4Val) + '</div><div class="text-muted" style="font-size:11.5px;">' + esc(c4Sub) + "</div></div>";
      }

      var dc = ent.decomposition;
      var comps = [
        { label: "Smaller Classes", val: dc.cohort_aging, color: "var(--chart-red)" },
        { label: "Birth Rate Shift", val: dc.birth_trend, color: "var(--chart-amber)" },
        { label: "Grade Retention", val: dc.baseline_gpr_migration, color: "var(--chart-cyan)" },
        { label: "New Home Growth", val: dc.incremental_housing_yield, color: "var(--chart-green)" }
      ];
      var maxAbs = Math.max(15, Math.max.apply(null, comps.map(function (c) { return Math.abs(c.val); })));
      var zX = 282, halfW = 116;
      var dHtml = '<line x1="' + zX + '" y1="10" x2="' + zX + '" y2="188" stroke="var(--border)" stroke-width="1.5" />';
      comps.forEach(function (c, idx) {
        var y = 20 + idx * 42, bw = (Math.abs(c.val) / maxAbs) * halfW, bx = c.val >= 0 ? zX : zX - bw;
        dHtml += '<text x="114" y="' + (y + 15) + '" text-anchor="end" fill="var(--ink)" font-size="11.5">' + esc(c.label) + "</text>";
        dHtml += '<rect x="' + bx.toFixed(1) + '" y="' + y + '" width="' + Math.max(2, bw).toFixed(1) + '" height="22" rx="3" fill="' + c.color + '" />';
        dHtml += '<text x="' + (c.val >= 0 ? zX + bw + 6 : zX - bw - 6).toFixed(1) + '" y="' + (y + 15) + '" text-anchor="' + (c.val >= 0 ? "start" : "end") + '" fill="var(--ink)" font-size="11.5" font-weight="700">' + (c.val >= 0 ? "+" : "") + c.val.toFixed(1) + "</text>";
      });
      document.getElementById("ev-decomp-svg").innerHTML = dHtml;
      document.getElementById("ev-decomp-cards").innerHTML =
        '<div class="card-subtle" style="padding:10px;"><div class="text-muted" style="font-size:11.5px;">Nov. 2026 Starting Count</div><strong class="tabular">' + dc.prelim_2026_27.toFixed(0) + "</strong></div>" +
        '<div class="card-subtle" style="padding:10px;"><div class="text-muted" style="font-size:11.5px;">2031–32 With New Homes</div><strong class="tabular">' + dc.v2_base_2031_32.toFixed(1) + "</strong></div>" +
        '<div class="card-subtle" style="padding:10px;"><div class="text-muted" style="font-size:11.5px;">5-Year Change (2026–2031)</div><strong class="tabular ' + (dc.net_change_v2 >= 0 ? "text-ok" : "text-warn") + '">' + (dc.net_change_v2 >= 0 ? "+" : "") + dc.net_change_v2.toFixed(1) + "</strong></div>" +
        '<div class="card-subtle" style="padding:10px;"><div class="text-muted" style="font-size:11.5px;">2031–32 Without Homes</div><strong class="tabular">' + dc.v1_base_2031_32.toFixed(1) + "</strong></div>";
    }

    function renderLongRange2036() {
      var lr = data.sim_globals.long_range_2036;
      var sc = lr.scenarios[STATE.lrPacing];
      var yrs = lr.years;
      var westSeries = sc["West-Side Total"].projected;
      var ttsdSeries = sc["West-Side Total"].ttsd_p54;
      var cap = STATE.lrKeepAr ? 2100 : 1600;
      var endVal = westSeries[westSeries.length - 1];
      var diff = cap - endVal;

      document.querySelectorAll("#fc-lr-pacing-btns button").forEach(function (b) { b.classList.toggle("active", b.getAttribute("data-lr") === STATE.lrPacing); });
      document.querySelectorAll("#fc-lr-closure-btns button").forEach(function (b) { b.classList.toggle("active", (b.getAttribute("data-keep") === "1") === STATE.lrKeepAr); });

      document.getElementById("fc-lr-kpis").innerHTML =
        '<div class="card-subtle" style="padding:10px;"><div class="text-muted" style="font-size:11.5px;">2036–37 West-Side Total (' + esc(STATE.lrPacing) + ')</div><strong class="tabular" style="font-size:1.25rem;">' + endVal.toFixed(1) + '</strong><div class="text-muted" style="font-size:11px;">vs. District Report (page 54): 1,361</div></div>' +
        '<div class="card-subtle" style="padding:10px;"><div class="text-muted" style="font-size:11.5px;">West-Side Building Space</div><strong class="tabular" style="font-size:1.25rem;">' + cap.toLocaleString() + '</strong><div class="text-muted" style="font-size:11px;">' + (STATE.lrKeepAr ? "4 schools (keep Alberta Rider)" : "3 schools (Alberta Rider closed)") + "</div></div>" +
        '<div class="card-subtle" style="padding:10px;"><div class="text-muted" style="font-size:11.5px;">2036–37 Open Seats / Deficit</div><strong class="tabular ' + (diff < 0 ? "text-err" : "text-ok") + '" style="font-size:1.25rem;">' + (diff >= 0 ? "+" : "") + diff.toFixed(1) + '</strong><div class="text-muted" style="font-size:11px;">' + (100 * endVal / cap).toFixed(1) + "% Full</div></div>" +
        '<div class="card-subtle" style="padding:10px;"><div class="text-muted" style="font-size:11.5px;">Homes Still Unbuilt After 2036</div><strong class="tabular" style="font-size:1.25rem;">' + Number(sc.unbuilt_concept_units_post_2036 || 0).toLocaleString() + '</strong><div class="text-muted" style="font-size:11px;">River Terrace 2.0 + Kingston Terrace</div></div>';

      var padL = 56, padR = 26, padT = 24, padB = 34, W = 720, H = 260, plotW = W - padL - padR, plotH = H - padT - padB;
      var yMin = 1200, yMax = 2250;
      var xPx = function (idx) { return padL + (idx / (yrs.length - 1)) * plotW; };
      var yPx = function (v) { return padT + plotH - ((v - yMin) / (yMax - yMin)) * plotH; };
      var lHtml = "";
      [1200, 1400, 1600, 1800, 2000, 2200].forEach(function (v) {
        var y = yPx(v).toFixed(1);
        lHtml += '<line x1="' + padL + '" y1="' + y + '" x2="' + (W - padR) + '" y2="' + y + '" stroke="var(--border-light)" />';
        lHtml += '<text x="' + (padL - 8) + '" y="' + (parseFloat(y) + 4) + '" text-anchor="end" fill="var(--muted)" font-size="11">' + v.toLocaleString() + "</text>";
      });
      yrs.forEach(function (yr, idx) { lHtml += '<text x="' + xPx(idx).toFixed(1) + '" y="' + (H - 10) + '" text-anchor="middle" fill="var(--muted)" font-size="11">' + esc(yr) + "</text>"; });
      lHtml += '<line x1="' + padL + '" y1="' + yPx(1600).toFixed(1) + '" x2="' + (W - padR) + '" y2="' + yPx(1600).toFixed(1) + '" stroke="var(--red)" stroke-width="1.8" stroke-dasharray="5 3" />';
      lHtml += '<text x="' + (padL + 6) + '" y="' + (yPx(1600) - 5).toFixed(1) + '" fill="var(--red)" font-size="11" font-weight="700">1,600 Seats (Alberta Rider Closed)</text>';
      lHtml += '<line x1="' + padL + '" y1="' + yPx(2100).toFixed(1) + '" x2="' + (W - padR) + '" y2="' + yPx(2100).toFixed(1) + '" stroke="var(--green)" stroke-width="1.8" stroke-dasharray="5 3" />';
      lHtml += '<text x="' + (padL + 6) + '" y="' + (yPx(2100) - 5).toFixed(1) + '" fill="var(--green)" font-size="11" font-weight="700">2,100 Seats (Alberta Rider Open)</text>';

      var pPath = westSeries.map(function (v, idx) { return (idx === 0 ? "M" : "L") + xPx(idx).toFixed(1) + "," + yPx(v).toFixed(1); }).join("");
      lHtml += '<path d="' + pPath + '" fill="none" stroke="var(--chart-blue)" stroke-width="3" />';
      westSeries.forEach(function (v, idx) { lHtml += '<circle cx="' + xPx(idx).toFixed(1) + '" cy="' + yPx(v).toFixed(1) + '" r="4" fill="var(--chart-blue)" />'; });
      var tPts = ttsdSeries.map(function (v, idx) { return v != null ? (idx === 0 ? "M" : "L") + xPx(idx).toFixed(1) + "," + yPx(v).toFixed(1) : ""; }).join("");
      if (tPts) lHtml += '<path d="' + tPts + '" fill="none" stroke="var(--chart-amber)" stroke-width="2" stroke-dasharray="3 3" />';
      document.getElementById("fc-lr-svg").innerHTML = lHtml;

      var schools = ["Alberta Rider", "Art Rutkin", "Deer Creek", "Mary Woodward", "West-Side Total"];
      document.getElementById("fc-lr-table").innerHTML =
        '<thead><tr><th>West-Side School</th><th class="num">2031–32</th><th class="num">2033–34</th><th class="num">2036–37</th><th class="num">Added From New Homes</th><th class="num">District Report (2036–37)</th></tr></thead><tbody>' +
        schools.map(function (s) {
          var row = sc[s];
          return "<tr><td><strong>" + esc(s) + '</strong></td><td class="num">' + row.projected[0].toFixed(1) + '</td><td class="num">' + row.projected[2].toFixed(1) + '</td><td class="num"><strong>' + row.projected[5].toFixed(1) + '</strong></td><td class="num">+' + row.housing_excess[5].toFixed(1) + '</td><td class="num">' + (row.ttsd_p54[5] != null ? row.ttsd_p54[5].toFixed(0) : "—") + "</td></tr>";
        }).join("") +
        "</tbody>";
    }

    function renderBacktestView() {
      var fa = data.forecast_audit;
      var bt = fa.backtest_head_to_head;
      var modelDisplay = {
        gpr_empirical_bayes: "Our Independent Model",
        psu_flo_published: "Portland State / FLO Reports (11 Past Runs)",
        flo_published_middle: "FLO Analytics (Dec. 2025 Middle)",
        gpr_ex_covid_5yr: "5-Year Ex-COVID Check",
        gpr_recent_3yr: "3-Year Recent Check",
        naive_district_gpr: "Unadjusted District Trend",
        naive_flat: "Same as Today (Flat)"
      };
      document.querySelectorAll("#fc-bt-mode-pills button").forEach(function (b) {
        b.classList.toggle("active", b.getAttribute("data-bm") === STATE.btMode);
      });

      var svg = document.getElementById("fc-bt-svg");
      var tbl = document.getElementById("fc-bt-table");
      var padL = 52, padR = 22, padT = 32, padB = 38, W = 540, H = 260;
      var plotW = W - padL - padR, plotH = H - padT - padB;
      var sHtml = "";

      if (STATE.btMode === "horizon") {
        var horizons = ["1", "2", "3", "4", "5"];
        var pairs = horizons.map(function (h) {
          var o = bt.by_horizon_district_all_years.find(function (r) { return r.horizon_h === h && r.model === "gpr_empirical_bayes"; });
          var p = bt.by_horizon_district_all_years.find(function (r) { return r.horizon_h === h && r.model === "psu_flo_published"; });
          return { h: h, ourMae: o.mae, psuMae: p.mae, ourWape: o.wape_pct, psuWape: p.wape_pct, n: o.n_obs };
        });
        var maxV = Math.max(1050, Math.ceil(Math.max.apply(null, pairs.map(function (x) { return x.psuMae; })) / 100) * 100);
        var yPx = function (v) { return padT + plotH - (v / maxV) * plotH; };
        for (var g = 0; g <= 4; g++) {
          var gv = (maxV * g) / 4, gy = yPx(gv).toFixed(1);
          sHtml += '<line x1="' + padL + '" y1="' + gy + '" x2="' + (W - padR) + '" y2="' + gy + '" stroke="var(--border-light)" />';
          sHtml += '<text x="' + (padL - 8) + '" y="' + (parseFloat(gy) + 4) + '" text-anchor="end" fill="var(--muted)" font-size="11">' + Math.round(gv) + "</text>";
        }
        var gw = plotW / 5, bw = Math.min(34, gw * 0.34);
        pairs.forEach(function (pr, idx) {
          var cx = padL + (idx + 0.5) * gw;
          var x1 = cx - bw - 3, x2 = cx + 3;
          var y1 = yPx(pr.ourMae), h1 = padT + plotH - y1;
          var y2 = yPx(pr.psuMae), h2 = padT + plotH - y2;
          sHtml += '<rect class="fc-bt-bar" data-tip="' + pr.h + '-Year Ahead · Our Model: ' + pr.ourMae.toFixed(1) + ' avg. miss (' + pr.ourWape.toFixed(1) + '% error)" x="' + x1.toFixed(1) + '" y="' + y1.toFixed(1) + '" width="' + bw.toFixed(1) + '" height="' + h1.toFixed(1) + '" rx="3" fill="var(--chart-blue)" />';
          sHtml += '<text x="' + (x1 + bw / 2).toFixed(1) + '" y="' + (y1 - 5).toFixed(1) + '" text-anchor="middle" fill="var(--chart-blue)" font-size="10.5" font-weight="700">' + Math.round(pr.ourMae) + "</text>";
          sHtml += '<rect class="fc-bt-bar" data-tip="' + pr.h + '-Year Ahead · Consultants: ' + pr.psuMae.toFixed(1) + ' avg. miss (' + pr.psuWape.toFixed(1) + '% error)" x="' + x2.toFixed(1) + '" y="' + y2.toFixed(1) + '" width="' + bw.toFixed(1) + '" height="' + h2.toFixed(1) + '" rx="3" fill="var(--chart-amber)" />';
          sHtml += '<text x="' + (x2 + bw / 2).toFixed(1) + '" y="' + (y2 - 5).toFixed(1) + '" text-anchor="middle" fill="var(--amber)" font-size="10.5" font-weight="700">' + Math.round(pr.psuMae) + "</text>";
          sHtml += '<text x="' + cx.toFixed(1) + '" y="' + (H - 14) + '" text-anchor="middle" fill="var(--ink)" font-size="11.5" font-weight="600">' + pr.h + "-Yr (" + pr.n + " tests)</text>";
        });
        sHtml += '<g transform="translate(' + padL + ', 8)" font-size="11.5"><rect x="0" y="0" width="12" height="10" rx="2" fill="var(--chart-blue)" /><text x="17" y="9" fill="var(--ink)" font-weight="600">Our Model Avg. Miss (Students)</text><rect x="215" y="0" width="12" height="10" rx="2" fill="var(--chart-amber)" /><text x="232" y="9" fill="var(--ink)" font-weight="600">Consultant Reports Avg. Miss</text></g>';

        tbl.innerHTML =
          '<thead><tr><th>Years Ahead</th><th>Forecast Method</th><th class="num">Tests</th><th class="num">Too High (+) / Low (-)</th><th class="num">Avg. Miss</th><th class="num">% Error</th></tr></thead><tbody>' +
          bt.by_horizon_district_all_years.map(function (r) {
            var isOurs = r.model === "gpr_empirical_bayes";
            var hLbl = r.horizon_h === "all_h" ? "All (1–5 Yrs)" : esc(r.horizon_h) + " Year" + (r.horizon_h === "1" ? "" : "s");
            return '<tr class="' + (isOurs ? "row-selected" : "") + '"><td><strong>' + hLbl + "</strong></td><td>" + esc(modelDisplay[r.model] || r.model_label) + '</td><td class="num">' + r.n_obs + '</td><td class="num">' + (r.signed_bias >= 0 ? "+" : "") + r.signed_bias.toFixed(1) + '</td><td class="num"><strong>' + r.mae.toFixed(1) + '</strong></td><td class="num">' + r.wape_pct.toFixed(2) + "%</td></tr>";
          }).join("") +
          "</tbody>";
      } else {
        var rows = STATE.btMode === "all_years" ? bt.all_years_all_h : (STATE.btMode === "ex_covid" ? bt.ex_covid_all_h : bt.live_2025_to_2026);
        var levels = STATE.btMode === "live" ? ["district_neighborhood", "school"] : ["district_neighborhood", "super_zone", "school"];
        var lvlNames = { district_neighborhood: "Whole District", super_zone: "School Zones", school: "All 11 Schools" };
        var barModels = STATE.btMode === "live"
          ? [
              { key: "gpr_empirical_bayes", label: "Our Model", col: "var(--chart-blue)" },
              { key: "flo_published_middle", label: "FLO Dec. '25", col: "var(--chart-amber)" },
              { key: "naive_flat", label: "Same as Today", col: "var(--muted)" }
            ]
          : [
              { key: "gpr_empirical_bayes", label: "Our Model", col: "var(--chart-blue)" },
              { key: "psu_flo_published", label: "Consultants", col: "var(--chart-amber)" },
              { key: "naive_flat", label: "Same as Today", col: "var(--muted)" }
            ];
        var maxWape = Math.max(12, Math.ceil(Math.max.apply(null, rows.map(function (r) { return r.wape_pct; }))));
        var yPxW = function (v) { return padT + plotH - (v / maxWape) * plotH; };
        for (var g2 = 0; g2 <= 4; g2++) {
          var gv2 = (maxWape * g2) / 4, gy2 = yPxW(gv2).toFixed(1);
          sHtml += '<line x1="' + padL + '" y1="' + gy2 + '" x2="' + (W - padR) + '" y2="' + gy2 + '" stroke="var(--border-light)" />';
          sHtml += '<text x="' + (padL - 8) + '" y="' + (parseFloat(gy2) + 4) + '" text-anchor="end" fill="var(--muted)" font-size="11">' + gv2.toFixed(0) + "%</text>";
        }
        var gw2 = plotW / levels.length, bw2 = Math.min(30, gw2 / 4.2);
        levels.forEach(function (lv, lIdx) {
          var cx = padL + (lIdx + 0.5) * gw2;
          barModels.forEach(function (bm, mIdx) {
            var r = rows.find(function (x) { return x.level === lv && x.model === bm.key; });
            if (!r) return;
            var x = cx + (mIdx - 1) * (bw2 + 4) - bw2 / 2;
            var y = yPxW(r.wape_pct), bh = padT + plotH - y;
            sHtml += '<rect class="fc-bt-bar" data-tip="' + esc(lvlNames[lv]) + " · " + esc(bm.label) + ": " + r.wape_pct.toFixed(2) + "% error (avg. miss " + r.mae.toFixed(1) + ' students)" x="' + x.toFixed(1) + '" y="' + y.toFixed(1) + '" width="' + bw2.toFixed(1) + '" height="' + bh.toFixed(1) + '" rx="3" fill="' + bm.col + '" />';
            sHtml += '<text x="' + (x + bw2 / 2).toFixed(1) + '" y="' + (y - 5).toFixed(1) + '" text-anchor="middle" fill="var(--ink)" font-size="10" font-weight="700">' + r.wape_pct.toFixed(1) + "%</text>";
          });
          sHtml += '<text x="' + cx.toFixed(1) + '" y="' + (H - 14) + '" text-anchor="middle" fill="var(--ink)" font-size="11.5" font-weight="600">' + esc(lvlNames[lv]) + "</text>";
        });
        sHtml += '<g transform="translate(' + padL + ', 8)" font-size="11.5">';
        barModels.forEach(function (bm, i) {
          var ox = i * 130;
          sHtml += '<rect x="' + ox + '" y="0" width="12" height="10" rx="2" fill="' + bm.col + '" /><text x="' + (ox + 16) + '" y="9" fill="var(--ink)" font-weight="600">' + esc(bm.label) + "</text>";
        });
        sHtml += "</g>";

        tbl.innerHTML =
          '<thead><tr><th>Area</th><th>Forecast Method</th><th class="num">Tests</th><th class="num">Too High (+) / Low (-)</th><th class="num">Avg. Miss</th><th class="num">Spread Error</th><th class="num">% Error</th></tr></thead><tbody>' +
          rows.map(function (r) {
            var isOurs = r.model === "gpr_empirical_bayes";
            return '<tr class="' + (isOurs ? "row-selected" : "") + '"><td>' + esc(lvlNames[r.level] || r.level) + "</td><td><strong>" + esc(modelDisplay[r.model] || r.model_label) + '</strong></td><td class="num">' + r.n_obs + '</td><td class="num">' + (r.signed_bias >= 0 ? "+" : "") + r.signed_bias.toFixed(1) + '</td><td class="num">' + r.mae.toFixed(1) + '</td><td class="num">' + r.rmse.toFixed(1) + '</td><td class="num"><strong>' + r.wape_pct.toFixed(2) + "%</strong></td></tr>";
          }).join("") +
          "</tbody>";
      }

      svg.innerHTML = sHtml;
      svg.querySelectorAll(".fc-bt-bar").forEach(function (el) {
        el.addEventListener("mousemove", function (e) { showTip(e, esc(el.getAttribute("data-tip"))); });
        el.addEventListener("mouseleave", hideTip);
      });
    }

    function renderForecastAudit() {
      var fa = data.forecast_audit;
      if (!fa) return;
      var sm = fa.backtest_head_to_head.summary;

      document.getElementById("fc-method-steps").innerHTML = fa.methodology_steps.map(function (st) {
        return (
          '<article class="card">' +
          '  <span class="badge badge-info">Step ' + esc(st.step) + "</span>" +
          '  <h3 style="margin-top:8px;">' + esc(st.title) + "</h3>" +
          '  <p style="font-size:13px;margin:0;">' + esc(st.summary) + "</p>" +
          '  <div class="tech-detail">' + esc(st.tech) + "</div>" +
          "</article>"
        );
      }).join("");

      document.getElementById("fc-method-matrix").innerHTML =
        "<thead><tr><th>What We Compared</th><th>Our Independent Forecast</th><th>FLO Analytics (Dec. 2025 Report)</th><th>District Closure Report (Unpublished Nov. 2026)</th></tr></thead><tbody>" +
        fa.method_comparison_matrix.map(function (row) {
          return "<tr><td><strong>" + esc(row.dimension) + "</strong></td><td>" + esc(row.ours) + "</td><td>" + esc(row.flo) + "</td><td>" + esc(row.ttsd_unpub) + "</td></tr>";
        }).join("") +
        "</tbody>";

      document.getElementById("fc-bt-kpis").innerHTML = [
        { lbl: "PAST CONSULTANT REPORTS GUESSED HIGH", val: sm.n_district_matched_obs + " / " + sm.n_district_matched_obs, sub: sm.n_vintages + " historical reports (2015–25); average miss +" + sm.psu_district_all_mae.toFixed(1) + " students", cls: "text-err" },
        { lbl: "LOWER DISTRICT ERROR (ALL YEARS)", val: "-" + sm.mae_reduction_district_all_pct.toFixed(1) + "% Error", sub: "Our avg. miss: " + sm.our_district_all_mae.toFixed(1) + " vs. " + sm.psu_district_all_mae.toFixed(1) + " (without 2020: -" + sm.mae_reduction_ex_covid_pct.toFixed(1) + "%)", cls: "text-ok" },
        { lbl: "5-YEAR FORECAST ACCURACY", val: "-" + sm.mae_reduction_h5_pct.toFixed(1) + "% Error", sub: "Five years out: " + sm.our_h5_mae.toFixed(1) + " vs. " + sm.psu_h5_mae.toFixed(1) + " avg. miss (overshoot cut -" + sm.bias_reduction_district_all_pct.toFixed(1) + "%)", cls: "text-ok" },
        { lbl: "SCHOOL & FALL 2026 ACCURACY", val: "-" + sm.mae_reduction_school_pct.toFixed(1) + "% School", sub: "School miss: " + sm.our_school_mae.toFixed(1) + " vs. " + sm.psu_school_mae.toFixed(1) + "; Fall 2026 miss: +" + sm.live_2026_our_bias.toFixed(1) + " vs. +" + sm.live_2026_flo_bias.toFixed(1), cls: "text-blue" }
      ].map(function (c) {
        return '<div class="card"><div class="text-muted" style="font-size:11.5px;font-weight:700;">' + esc(c.lbl) + '</div><div class="kpi-val ' + c.cls + '">' + esc(c.val) + '</div><div class="text-muted" style="font-size:12.5px;">' + esc(c.sub) + "</div></div>";
      }).join("");

      document.querySelectorAll("#fc-bt-mode-pills button").forEach(function (b) {
        b.addEventListener("click", function () {
          STATE.btMode = b.getAttribute("data-bm");
          renderBacktestView();
        });
      });

      var fTbl = document.getElementById("fc-flo-school-table");
      fTbl.innerHTML =
        '<thead><tr><th>School or District Total</th><th class="num">Nov. 2026 Count</th><th class="num">FLO 2026 (Miss)</th><th class="num">Our 2028–29</th><th class="num">FLO 2028–29</th><th class="num">Our 2030–31</th><th class="num">FLO 2030–31</th><th class="num">2030 Difference</th><th class="num">No New Homes \'31–32</th><th class="num">Our 2031–32</th><th class="num">FLO End (\'31 or \'35)</th></tr></thead><tbody>' +
        fa.school_vs_flo_table.map(function (r) {
          var entKey = r.is_district ? "District Neighborhood K-5" : r.name;
          var floMiss = r.flo_2026_miss != null ? ((r.flo_2026_miss >= 0 ? "+" : "") + r.flo_2026_miss.toFixed(0)) : "—";
          var diff30 = r.diff_2030 != null ? ((r.diff_2030 >= 0 ? "+" : "") + r.diff_2030.toFixed(1)) : "—";
          var floEnd = r.flo_2031 != null ? (r.flo_2031.toFixed(0) + " ('31)") : (r.flo_2035 != null ? (r.flo_2035.toFixed(0) + " ('35)") : "—");
          return (
            '<tr class="clickable-row' + (r.is_district ? " row-selected" : "") + '" data-ent="' + esc(entKey) + '">' +
            "<td><strong>" + esc(r.name) + "</strong></td>" +
            '<td class="num">' + (r.prelim_2026 != null ? r.prelim_2026.toLocaleString() : "—") + "</td>" +
            '<td class="num">' + (r.flo_2026 != null ? r.flo_2026.toLocaleString() : "—") + ' <span class="text-muted">(' + esc(floMiss) + ")</span></td>" +
            '<td class="num">' + r.our_v2_2028.toFixed(1) + "</td>" +
            '<td class="num">' + (r.flo_2028 != null ? r.flo_2028.toLocaleString() : "—") + "</td>" +
            '<td class="num"><strong>' + r.our_v2_2030.toFixed(1) + "</strong></td>" +
            '<td class="num">' + (r.flo_2030 != null ? r.flo_2030.toLocaleString() : "—") + "</td>" +
            '<td class="num tabular">' + esc(diff30) + "</td>" +
            '<td class="num text-muted">' + r.our_v1_2031.toFixed(1) + "</td>" +
            '<td class="num"><strong>' + r.our_v2_2031.toFixed(1) + "</strong></td>" +
            '<td class="num">' + esc(floEnd) + "</td>" +
            "</tr>"
          );
        }).join("") +
        "</tbody>";

      fTbl.querySelectorAll("tbody tr").forEach(function (tr) {
        tr.addEventListener("click", function () {
          var k = tr.getAttribute("data-ent");
          if (data.forecast_entities[k]) {
            STATE.entity = k;
            document.getElementById("ev-entity-select").value = k;
            renderForecast();
            var target = document.getElementById("interactive-forecast");
            if (target) target.scrollIntoView({ behavior: "smooth", block: "start" });
            else window.scrollTo({ top: 120, behavior: "smooth" });
          }
        });
      });

      renderBacktestView();
    }

    var sel = document.getElementById("ev-entity-select");
    sel.innerHTML = Object.keys(data.forecast_entities).map(function (k) {
      return '<option value="' + esc(k) + '">' + esc(data.forecast_entities[k].label) + "</option>";
    }).join("");
    sel.value = STATE.entity;
    sel.addEventListener("change", function () { STATE.entity = sel.value; renderForecast(); });
    document.querySelectorAll("#ev-axis-pills button").forEach(function (b) {
      b.addEventListener("click", function () { STATE.zeroAxis = b.getAttribute("data-axis") === "zero"; renderForecast(); });
    });
    [["ev-chk-pi", "showPi"], ["ev-chk-v1", "showV1"], ["ev-chk-flo", "showFlo"], ["ev-chk-closure", "showClosure"], ["ev-chk-vint", "showVintages"]].forEach(function (pair) {
      var el = document.getElementById(pair[0]);
      if (el) el.addEventListener("change", function (e) { STATE[pair[1]] = e.target.checked; renderForecast(); });
    });
    document.querySelectorAll("#fc-lr-pacing-btns button").forEach(function (b) {
      b.addEventListener("click", function () { STATE.lrPacing = b.getAttribute("data-lr"); renderLongRange2036(); });
    });
    document.querySelectorAll("#fc-lr-closure-btns button").forEach(function (b) {
      b.addEventListener("click", function () { STATE.lrKeepAr = b.getAttribute("data-keep") === "1"; renderLongRange2036(); });
    });

    renderForecast();
    renderForecastAudit();
    renderLongRange2036();
  }

  /* ================= PAGE 5: FACT-CHECK & QUESTIONS ================= */
  function initFactCheckPage() {
    var data = window.TTSD_DATA;
    var STATE = { tab: "fc-tab-report", rVerdict: "all", rCategory: "all", rQuery: "", mStakeholder: "all", mVerdict: "all", mQuery: "", sCategory: "all", sQuery: "" };
    var vc = data.meta.verdict_counts;

    document.getElementById("fc-summary-cards").innerHTML = [
      { label: "Closure Report Claims", val: String(data.claims.length), sub: (vc.verified || 3) + " exact · " + (vc.verified_with_caveat || 12) + " caveated", cls: "text-blue" },
      { label: "Confirmed Discrepancy", val: String(vc.discrepancy || 1), sub: "Closure p.5 OHA birth chart (~300/yr gap)", cls: "text-err" },
      { label: "Unverifiable Publicly", val: String(vc.unverifiable_publicly || 4), sub: "Split-grade counts, $2.5M swing, tracts", cls: "text-muted" },
      { label: "Board Questions & Meetings", val: "8 + 9", sub: "8 technical requests · 9 meeting claims", cls: "text-ok" }
    ].map(function (c) {
      return '<div class="card"><div class="text-muted" style="font-size:11.5px;font-weight:700;text-transform:uppercase;">' + esc(c.label) + '</div><div class="kpi-val ' + c.cls + '">' + esc(c.val) + '</div><div class="text-muted" style="font-size:12.5px;">' + esc(c.sub) + "</div></div>";
    }).join("");

    function renderReportClaims() {
      var pdfBase = data.meta.closure_report_pdf_url || "";
      var pills = [
        { id: "all", lbl: "All (" + data.claims.length + ")" },
        { id: "discrepancy", lbl: "Discrepancy (" + vc.discrepancy + ")" },
        { id: "unverifiable_publicly", lbl: "Unverifiable (" + vc.unverifiable_publicly + ")" },
        { id: "verified_with_caveat", lbl: "Caveated (" + vc.verified_with_caveat + ")" },
        { id: "verified", lbl: "Verified (" + vc.verified + ")" }
      ];
      var pWrap = document.getElementById("fc-r-verdict-pills");
      pWrap.innerHTML = pills.map(function (p) { return '<button type="button" class="pill-btn' + (STATE.rVerdict === p.id ? " active" : "") + '" data-v="' + p.id + '">' + esc(p.lbl) + "</button>"; }).join("");
      pWrap.querySelectorAll("button").forEach(function (b) { b.addEventListener("click", function () { STATE.rVerdict = b.getAttribute("data-v"); renderReportClaims(); }); });

      var q = STATE.rQuery.trim().toLowerCase();
      var filtered = data.claims.filter(function (c) {
        if (STATE.rVerdict !== "all" && c.verdict !== STATE.rVerdict) return false;
        if (STATE.rCategory !== "all" && c.category !== STATE.rCategory) return false;
        if (q && [c.claim_id, c.claim_summary, c.explanation, c.caveats.join(" ")].join(" ").toLowerCase().indexOf(q) === -1) return false;
        return true;
      });
      var list = document.getElementById("fc-report-list");
      list.innerHTML = filtered.length ? filtered.map(function (c) {
        var cavs = c.caveats.length ? '<ul style="padding-left:18px;margin:6px 0 0;font-size:13px;">' + c.caveats.map(function (x) { return "<li>" + esc(x) + "</li>"; }).join("") + "</ul>" : " <span>No discrepancies flagged.</span>";
        return (
          '<article class="card">' +
          '  <div style="display:flex;justify-content:space-between;align-items:center;gap:8px;flex-wrap:wrap;margin-bottom:6px;">' +
          '    <div style="display:flex;gap:6px;align-items:center;flex-wrap:wrap;">' +
          '      <span class="' + verdictBadgeClass(c.verdict) + '">' + esc(verdictLabel(c.verdict)) + "</span>" +
          '      <a class="ext-badge" href="' + esc(pdfBase + "#page=" + c.pdf_page) + '" target="_blank" rel="noopener noreferrer">TTSD Report p. ' + esc(c.pdf_page) + " &#8599;</a>" +
          '      <span class="text-muted" style="font-size:12px;">' + esc(c.category.replace(/_/g, " ")) + "</span>" +
          "    </div>" +
          '    <span class="text-muted" style="font-size:11.5px;font-family:var(--font-mono);">' + esc(c.claim_id) + "</span>" +
          "  </div>" +
          '  <h3 style="font-size:1rem;">' + esc(c.claim_summary) + "</h3>" +
          '  <p style="font-size:13.5px;margin-bottom:6px;">' + esc(c.explanation) + "</p>" +
          '  <div class="tech-detail"><strong>Audit Caveats &amp; Datasets (' + esc(c.datasets_checked.join(", ")) + "):</strong>" + cavs + "</div>" +
          "</article>"
        );
      }).join("") : '<div class="card text-muted">No Closure Report claims match this filter.</div>';
    }

    function renderTechQuestions() {
      var wrap = document.getElementById("fc-questions-grid");
      wrap.innerHTML = data.technical_questions.map(function (q) {
        return (
          '<article class="card">' +
          '  <div style="display:flex;justify-content:space-between;align-items:center;gap:8px;margin-bottom:6px;">' +
          '    <span class="badge badge-info">Question ' + esc(q.num) + "</span>" +
          '    <button type="button" class="btn btn-sm fc-copy-q no-print" data-qnum="' + esc(q.num) + '">Copy</button>' +
          "  </div>" +
          '  <h3>' + esc(q.title) + "</h3>" +
          '  <p style="font-size:13.5px;margin-bottom:8px;">' + esc(q.question) + "</p>" +
          '  <div style="display:flex;justify-content:space-between;align-items:center;gap:8px;flex-wrap:wrap;font-size:12px;">' +
          '    <span class="text-muted">Ref: ' + esc(q.citation) + "</span>" +
          (q.external_url ? '<a href="' + esc(q.external_url) + '" target="_blank" rel="noopener noreferrer" style="font-weight:700;">' + esc(q.external_label) + "</a>" : "") +
          "  </div>" +
          "</article>"
        );
      }).join("");
      wrap.querySelectorAll(".fc-copy-q").forEach(function (btn) {
        btn.addEventListener("click", function () {
          var q = data.technical_questions.find(function (x) { return x.num === btn.getAttribute("data-qnum"); });
          if (q) copyText(q.num + ". " + q.title + "\n" + q.question + " (" + q.citation + ")", btn);
        });
      });
      document.getElementById("fc-copy-all-q").addEventListener("click", function (e) {
        copyText(data.technical_questions.map(function (q) { return q.num + ". " + q.title + "\n" + q.question + "\n[Source: " + q.citation + "]"; }).join("\n\n"), e.currentTarget);
      });
    }

    function renderMeetings() {
      document.getElementById("fc-events-grid").innerHTML = data.meeting_events.map(function (ev) {
        var ext = ev.source_kind === "external" || ev.url.indexOf("http") === 0;
        return '<article class="card"><div style="display:flex;justify-content:space-between;gap:6px;margin-bottom:6px;flex-wrap:wrap;"><span class="badge badge-info">' + esc(ev.date) + "</span>" + (ext ? '<span class="ext-badge">Official &#8599;</span>' : '<span class="int-badge">Our Audit</span>') + '</div><h3 style="font-size:0.98rem;">' + esc(ev.title) + '</h3><p style="font-size:12.5px;margin-bottom:8px;">' + esc(ev.summary) + '</p><a href="' + esc(ev.url) + '"' + (ext ? ' target="_blank" rel="noopener noreferrer"' : "") + ' style="font-size:12px;font-weight:700;">' + esc(ev.source_label) + (ext ? " &#8599;" : " &rarr;") + "</a></article>";
      }).join("");

      var sWrap = document.getElementById("fc-m-stakeholder-pills");
      sWrap.innerHTML = ["all", "Community", "TTSD", "Tigard Council"].map(function (s) {
        return '<button type="button" class="pill-btn' + (STATE.mStakeholder === s ? " active" : "") + '" data-stk="' + esc(s) + '">' + (s === "all" ? "All Speakers" : esc(s)) + "</button>";
      }).join("");
      sWrap.querySelectorAll("button").forEach(function (b) { b.addEventListener("click", function () { STATE.mStakeholder = b.getAttribute("data-stk"); renderMeetings(); }); });

      var vWrap = document.getElementById("fc-m-verdict-pills");
      if (vWrap) {
        var mVerds = [
          { id: "all", lbl: "All Verdicts" },
          { id: "verified", lbl: "Verified" },
          { id: "partially_true", lbl: "Partially True" },
          { id: "caveated", lbl: "Caveated" },
          { id: "unverifiable", lbl: "Unverifiable" }
        ];
        vWrap.innerHTML = mVerds.map(function (v) {
          return '<button type="button" class="pill-btn' + (STATE.mVerdict === v.id ? " active" : "") + '" data-mv="' + esc(v.id) + '">' + esc(v.lbl) + "</button>";
        }).join("");
        vWrap.querySelectorAll("button").forEach(function (b) { b.addEventListener("click", function () { STATE.mVerdict = b.getAttribute("data-mv"); renderMeetings(); }); });
      }

      var q = STATE.mQuery.trim().toLowerCase();
      var filtered = data.meeting_claims.filter(function (c) {
        if (STATE.mStakeholder !== "all" && c.stakeholder !== STATE.mStakeholder) return false;
        if (STATE.mVerdict !== "all" && c.verdict_group !== STATE.mVerdict) return false;
        if (q && [c.claim_quote, c.plain_english_summary, c.stakeholder, c.meeting_ref, c.verified_facts.join(" ")].join(" ").toLowerCase().indexOf(q) === -1) return false;
        return true;
      });
      document.getElementById("fc-meetings-list").innerHTML = filtered.length ? filtered.map(function (c) {
        var badgeCls = c.verdict_group === "verified" ? "badge badge-ok" : (c.verdict_group === "unverifiable" ? "badge badge-neutral" : "badge badge-warn");
        return (
          '<article class="card">' +
          '  <div style="display:flex;gap:6px;align-items:center;flex-wrap:wrap;margin-bottom:6px;"><span class="' + badgeCls + '">' + esc(c.verdict_label) + '</span><span class="badge badge-info">' + esc(c.stakeholder) + '</span><span class="text-muted" style="font-size:12px;">' + esc(c.meeting_ref) + "</span></div>" +
          '  <div class="pull-quote">&ldquo;' + esc(c.claim_quote) + "&rdquo;</div>" +
          '  <p style="font-weight:600;margin-bottom:8px;">' + esc(c.plain_english_summary) + "</p>" +
          '  <ul style="padding-left:18px;font-size:13.5px;margin:0 0 8px;">' + c.verified_facts.map(function (f) { return "<li>" + esc(f) + "</li>"; }).join("") + "</ul>" +
          '  <div class="tech-detail">' + esc(c.technical_detail) + "</div>" +
          '  <div style="display:flex;gap:8px;flex-wrap:wrap;margin-top:8px;">' + c.sources.map(function (src) {
            var ext = src.kind === "external" || src.url.indexOf("http") === 0;
            return '<a class="btn btn-sm" href="' + esc(src.url) + '"' + (ext ? ' target="_blank" rel="noopener noreferrer"' : "") + ">" + esc(src.label) + (ext ? " &#8599;" : " &rarr;") + "</a>";
          }).join("") + "</div>" +
          "</article>"
        );
      }).join("") : '<div class="card text-muted">No meeting claims match your current filter.</div>';
    }

    function renderSources() {
      var cats = ["all", "District Reports", "Legal & Property", "City & Elections", "Audit Reports"];
      var wrap = document.getElementById("fc-s-cat-pills");
      wrap.innerHTML = cats.map(function (c) { return '<button type="button" class="pill-btn' + (STATE.sCategory === c ? " active" : "") + '" data-sc="' + esc(c) + '">' + (c === "all" ? "All Categories" : esc(c)) + "</button>"; }).join("");
      wrap.querySelectorAll("button").forEach(function (b) { b.addEventListener("click", function () { STATE.sCategory = b.getAttribute("data-sc"); renderSources(); }); });

      var q = STATE.sQuery.trim().toLowerCase();
      var rows = data.source_directory.filter(function (s) {
        if (STATE.sCategory !== "all" && s.category !== STATE.sCategory) return false;
        if (q && (s.title + " " + s.ref + " " + s.category).toLowerCase().indexOf(q) === -1) return false;
        return true;
      });
      document.getElementById("fc-sources-table").innerHTML =
        "<thead><tr><th>Type</th><th>Category</th><th>Record / Document</th><th>Details</th><th>Open</th></tr></thead><tbody>" +
        rows.map(function (s) {
          var ext = s.kind === "external" || s.url.indexOf("http") === 0;
          return "<tr><td>" + (ext ? '<span class="ext-badge">Official &#8599;</span>' : '<span class="int-badge">Audit</span>') + '</td><td><span class="badge badge-info">' + esc(s.category) + "</span></td><td><strong>" + esc(s.title) + '</strong></td><td class="text-muted">' + esc(s.ref) + '</td><td><a href="' + esc(s.url) + '"' + (ext ? ' target="_blank" rel="noopener noreferrer"' : "") + ">" + (ext ? "Open &#8599;" : "Read &rarr;") + "</a></td></tr>";
        }).join("") + "</tbody>";
    }

    var catSel = document.getElementById("fc-r-category");
    var cats = Array.from(new Set(data.claims.map(function (c) { return c.category; })));
    catSel.innerHTML = '<option value="all">All Categories</option>' + cats.map(function (c) { return '<option value="' + esc(c) + '">' + esc(c.replace(/_/g, " ")) + "</option>"; }).join("");
    catSel.addEventListener("change", function () { STATE.rCategory = catSel.value; renderReportClaims(); });
    document.getElementById("fc-r-search").addEventListener("input", function (e) { STATE.rQuery = e.target.value; renderReportClaims(); });
    document.getElementById("fc-m-search").addEventListener("input", function (e) { STATE.mQuery = e.target.value; renderMeetings(); });
    document.getElementById("fc-s-search").addEventListener("input", function (e) { STATE.sQuery = e.target.value; renderSources(); });

    document.querySelectorAll("#fc-tabs button").forEach(function (btn) {
      btn.addEventListener("click", function () {
        STATE.tab = btn.getAttribute("data-tab");
        document.querySelectorAll("#fc-tabs button").forEach(function (b) { b.classList.toggle("active", b === btn); });
        document.querySelectorAll(".tab-panel").forEach(function (p) { p.classList.toggle("hidden", p.id !== STATE.tab); });
      });
    });

    renderReportClaims();
    renderTechQuestions();
    renderMeetings();
    renderSources();
  }

  /* ================= PAGE 6: ACTION TOOLKIT & 12-SLIDE DECK ================= */
  function initActionPage() {
    var data = window.TTSD_DATA;
    var STATE = { scriptKey: "three_min", remainingSec: 180, totalSec: 180, timerId: null, qaQuery: "", allExpanded: false, slideIdx: 0 };

    var qGrid = document.getElementById("act-questions-grid");
    qGrid.innerHTML = data.technical_questions.map(function (q) {
      return (
        '<article class="card">' +
        '  <div style="display:flex;justify-content:space-between;align-items:center;gap:8px;margin-bottom:6px;"><span class="badge badge-info">Question ' + esc(q.num) + '</span><button type="button" class="btn btn-sm act-copy-q no-print" data-qnum="' + esc(q.num) + '">Copy</button></div>' +
        '  <h3>' + esc(q.title) + '</h3><p style="font-size:13.5px;margin-bottom:8px;">' + esc(q.question) + "</p>" +
        '  <div style="display:flex;justify-content:space-between;gap:8px;flex-wrap:wrap;font-size:12px;"><span class="text-muted">Ref: ' + esc(q.citation) + "</span>" +
        (q.external_url ? '<a href="' + esc(q.external_url) + '" target="_blank" rel="noopener noreferrer" style="font-weight:700;">' + esc(q.external_label) + "</a>" : "") + "</div></article>"
      );
    }).join("");
    qGrid.querySelectorAll(".act-copy-q").forEach(function (b) {
      b.addEventListener("click", function () {
        var q = data.technical_questions.find(function (x) { return x.num === b.getAttribute("data-qnum"); });
        if (q) copyText(q.num + ". " + q.title + "\n" + q.question + " (" + q.citation + ")", b);
      });
    });
    document.getElementById("act-copy-all-q").addEventListener("click", function (e) {
      copyText(data.technical_questions.map(function (q) { return q.num + ". " + q.title + "\n" + q.question + "\n[Source: " + q.citation + "]"; }).join("\n\n"), e.currentTarget);
    });

    function renderScript() {
      var sc = data.scripts[STATE.scriptKey];
      document.querySelectorAll("[data-script]").forEach(function (b) { b.classList.toggle("active", b.getAttribute("data-script") === STATE.scriptKey); });
      document.getElementById("act-script-title").textContent = sc.title + " (" + sc.word_count + " words)";
      document.getElementById("act-script-note").textContent = sc.delivery_note;
      document.getElementById("act-script-body").innerHTML = sc.paragraphs.map(function (p) { return "<p>" + esc(p) + "</p>"; }).join("");
    }
    function updateTimer() {
      var m = Math.floor(STATE.remainingSec / 60), s = STATE.remainingSec % 60;
      var dig = document.getElementById("act-timer-digits"), bar = document.getElementById("act-timer-bar"), st = document.getElementById("act-timer-status");
      dig.textContent = String(m).padStart(2, "0") + ":" + String(s).padStart(2, "0");
      bar.style.width = (STATE.totalSec > 0 ? (100 * STATE.remainingSec / STATE.totalSec) : 0).toFixed(1) + "%";
      if (STATE.remainingSec === 0) { dig.className = "timer-digits text-err"; bar.style.background = "var(--red)"; st.textContent = "Time Up"; }
      else if (STATE.remainingSec <= 20) { dig.className = "timer-digits text-warn"; bar.style.background = "var(--amber)"; st.textContent = "Wrap Up (<20s)"; }
      else { dig.className = "timer-digits text-blue"; bar.style.background = "var(--blue)"; st.textContent = STATE.timerId ? "Running" : "Ready"; }
    }
    function stopTimer() { if (STATE.timerId) { clearInterval(STATE.timerId); STATE.timerId = null; } updateTimer(); }
    function resetTimer() { stopTimer(); var sc = data.scripts[STATE.scriptKey]; STATE.totalSec = sc.duration_sec; STATE.remainingSec = sc.duration_sec; updateTimer(); }

    document.querySelectorAll("[data-script]").forEach(function (b) {
      b.addEventListener("click", function () { STATE.scriptKey = b.getAttribute("data-script"); renderScript(); resetTimer(); });
    });
    document.getElementById("act-copy-script").addEventListener("click", function (e) { copyText(data.scripts[STATE.scriptKey].paragraphs.join("\n\n"), e.currentTarget); });
    document.getElementById("act-timer-start").addEventListener("click", function () {
      if (STATE.timerId) return;
      if (STATE.remainingSec <= 0) resetTimer();
      STATE.timerId = setInterval(function () { if (STATE.remainingSec > 0) { STATE.remainingSec -= 1; updateTimer(); } else stopTimer(); }, 1000);
      updateTimer();
    });
    document.getElementById("act-timer-pause").addEventListener("click", stopTimer);
    document.getElementById("act-timer-reset").addEventListener("click", resetTimer);
    renderScript(); resetTimer();

    function renderQa() {
      var q = STATE.qaQuery.trim().toLowerCase();
      var filtered = data.scripts.qa_rebuttals.filter(function (item) {
        return !q || (item.num + " " + item.question + " " + item.answer).toLowerCase().indexOf(q) !== -1;
      });
      var list = document.getElementById("act-qa-list");
      list.innerHTML = filtered.length ? filtered.map(function (item, idx) {
        var open = STATE.allExpanded || idx < 2;
        return (
          '<div class="accordion-item">' +
          '  <button type="button" class="accordion-trigger" aria-expanded="' + (open ? "true" : "false") + '">' +
          '    <span><span class="badge badge-info" style="margin-right:8px;">' + esc(item.num) + "</span>" + esc(item.question) + "</span>" +
          '    <span class="text-muted" style="font-size:18px;line-height:1;">' + (open ? "&minus;" : "+") + "</span>" +
          "  </button>" +
          '  <div class="accordion-body' + (open ? "" : " hidden") + '"><p style="margin:0;">' + esc(item.answer) + "</p></div>" +
          "</div>"
        );
      }).join("") : '<div class="card text-muted">No Q&amp;A items match your search.</div>';
      list.querySelectorAll(".accordion-trigger").forEach(function (trig) {
        trig.addEventListener("click", function () {
          var isHidden = trig.nextElementSibling.classList.toggle("hidden");
          trig.setAttribute("aria-expanded", isHidden ? "false" : "true");
          trig.lastElementChild.innerHTML = isHidden ? "+" : "&minus;";
        });
      });
    }
    document.getElementById("act-qa-search").addEventListener("input", function (e) { STATE.qaQuery = e.target.value; renderQa(); });
    document.getElementById("act-qa-toggle-all").addEventListener("click", function (e) {
      STATE.allExpanded = !STATE.allExpanded;
      e.currentTarget.textContent = STATE.allExpanded ? "Collapse All" : "Expand All";
      renderQa();
    });
    renderQa();

    function renderSlides() {
      var slides = data.slides_12 || [];
      if (!slides.length) return;
      var s = slides[STATE.slideIdx];
      document.getElementById("act-slide-pills").innerHTML = slides.map(function (sl, idx) {
        return '<button type="button" class="pill-btn' + (idx === STATE.slideIdx ? " active" : "") + '" data-sl="' + idx + '">Slide ' + sl.num + "</button>";
      }).join("");
      document.querySelectorAll("#act-slide-pills button").forEach(function (b) {
        b.addEventListener("click", function () { STATE.slideIdx = parseInt(b.getAttribute("data-sl"), 10); renderSlides(); });
      });

      var figHtml = s.figures.length ? s.figures.map(function (fname) {
        var fObj = data.figures.find(function (x) { return x.filename === fname; });
        var title = fObj ? fObj.title : fname;
        var cap = fObj ? fObj.takeaway : "";
        return '<figure class="figure-box"><img src="figures/' + esc(fname) + '" alt="' + esc(title) + '" data-fig-zoom="1" data-fig-ms="Slide ' + s.num + '" data-fig-title="' + esc(title) + '" data-fig-caption="' + esc(cap) + '" /><figcaption class="figure-caption">Click chart to enlarge</figcaption></figure>';
      }).join("") : "";

      document.getElementById("act-slide-card").innerHTML =
        '<div class="split-layout">' +
        '  <div>' +
        '    <span class="badge badge-info">Slide ' + s.num + " of " + slides.length + "</span>" +
        '    <h3 style="margin-top:8px;font-size:1.2rem;">' + esc(s.title) + "</h3>" +
        '    <div class="text-muted" style="font-size:12.5px;margin-bottom:10px;">Visual: ' + esc(s.visual_desc) + "</div>" +
        '    <ul style="padding-left:18px;font-size:14px;margin-bottom:12px;">' + s.takeaways.map(function (t) { return '<li style="margin-bottom:5px;">' + esc(t) + "</li>"; }).join("") + "</ul>" +
        '    <div class="pull-quote" style="font-size:0.95rem;"><strong>Speaker Notes:</strong> ' + esc(s.speaker_notes) + "</div>" +
        "  </div>" +
        '  <div style="display:flex;flex-direction:column;gap:12px;">' + figHtml + "</div>" +
        "</div>";
    }
    document.getElementById("act-slide-prev").addEventListener("click", function () {
      var n = (data.slides_12 || []).length;
      if (n) { STATE.slideIdx = (STATE.slideIdx - 1 + n) % n; renderSlides(); }
    });
    document.getElementById("act-slide-next").addEventListener("click", function () {
      var n = (data.slides_12 || []).length;
      if (n) { STATE.slideIdx = (STATE.slideIdx + 1) % n; renderSlides(); }
    });
    renderSlides();
  }

  /* ================= PAGE 7: REPORTS, 15 FIGURES, DATA PACK & 103 MANIFEST ================= */
  function initReportsPage() {
    var data = window.TTSD_DATA;
    var STATE = { figFilter: "All", glossaryQuery: "", manCat: "all", manQuery: "" };

    document.getElementById("ev-reports-grid").innerHTML = data.reports_catalog.map(function (r) {
      return (
        '<article class="card card-interactive">' +
        '  <span class="badge badge-info">' + esc(r.tag) + '</span><h3 style="margin-top:8px;">' + esc(r.title) + "</h3>" +
        '  <p style="font-size:13px;margin-bottom:12px;">' + esc(r.summary) + "</p>" +
        '  <div style="display:flex;gap:12px;align-items:center;flex-wrap:wrap;">' +
        '    <a href="' + esc(r.path) + '" style="font-size:12.5px;font-weight:700;">Read HTML Report &rarr;</a>' +
        '    <a href="' + esc(r.raw_path) + '" download style="font-size:12px;color:var(--muted);">Raw .md</a>' +
        "  </div>" +
        "</article>"
      );
    }).join("") +
      '<article class="card card-featured card-interactive"><span class="badge badge-ok">1-File Offline</span><h3 style="margin-top:8px;">Standalone Single-File Workbench</h3><p style="font-size:13px;margin-bottom:12px;">Self-contained 5-tab interactive HTML workbench for email sharing or offline board review.</p><div style="display:flex;gap:12px;"><a href="workbench.html" style="font-size:12.5px;font-weight:700;">Open Workbench &rarr;</a><a href="workbench.html" download style="font-size:12px;color:var(--muted);">Download HTML</a></div></article>';

    function renderFigures() {
      var filters = ["All", "Enrollment & Forecast Audit", "Housing & Neighborhoods", "Policy Options & Costs", "Boundaries & Transportation"];
      var pWrap = document.getElementById("ev-fig-pills");
      pWrap.innerHTML = filters.map(function (f) {
        return '<button type="button" class="pill-btn' + (STATE.figFilter === f ? " active" : "") + '" data-ff="' + esc(f) + '">' + esc(f === "All" ? "All (" + data.figures.length + ")" : f) + "</button>";
      }).join("");
      pWrap.querySelectorAll("button").forEach(function (b) { b.addEventListener("click", function () { STATE.figFilter = b.getAttribute("data-ff"); renderFigures(); }); });

      var figs = data.figures.filter(function (f) { return STATE.figFilter === "All" || f.topic === STATE.figFilter; });
      document.getElementById("ev-fig-grid").innerHTML = figs.map(function (f) {
        return (
          '<figure class="figure-box">' +
          '  <div style="display:flex;justify-content:space-between;align-items:center;margin-bottom:8px;"><span class="badge badge-info">' + esc(f.topic) + '</span><a href="' + esc(f.src) + '" download style="font-size:12px;font-weight:700;">PNG</a></div>' +
          '  <img src="' + esc(f.src) + '" alt="' + esc(f.title) + '" data-fig-zoom="1" data-fig-ms="' + esc(f.topic) + '" data-fig-title="' + esc(f.title) + '" data-fig-caption="' + esc(f.takeaway) + '" />' +
          '  <figcaption class="figure-caption"><strong style="color:var(--ink);">' + esc(f.title) + "</strong><br>" + esc(f.takeaway) + "</figcaption>" +
          "</figure>"
        );
      }).join("");
    }

    document.getElementById("ev-datapack-table").innerHTML =
      '<thead><tr><th>Dataset File</th><th>Category</th><th>Format / Size</th><th>Description</th><th>Download</th></tr></thead><tbody>' +
      data.data_pack.map(function (d) {
        return "<tr><td><code>" + esc(d.filename) + '</code></td><td><span class="badge badge-info">' + esc(d.category) + '</span></td><td class="tabular">' + esc(d.format) + " · " + d.size_kb.toFixed(1) + " KB (" + esc(d.row_info) + ")</td><td>" + esc(d.description) + '</td><td><a class="btn btn-sm" href="' + esc(d.href) + '" download>Download</a></td></tr>';
      }).join("") +
      "</tbody>";

    function renderGlossary() {
      var q = STATE.glossaryQuery.trim().toLowerCase();
      var filtered = data.glossary.filter(function (t) { return !q || (t.term + " " + t.short + " " + t.plain_english + " " + t.ttsd_example).toLowerCase().indexOf(q) !== -1; });
      document.getElementById("ev-glossary-grid").innerHTML = filtered.map(function (t) {
        return '<article class="card"><span class="badge badge-info">' + esc(t.short) + '</span><h3 style="margin-top:8px;">' + esc(t.term) + '</h3><p style="font-size:13px;margin-bottom:8px;">' + esc(t.plain_english) + '</p><div class="card-subtle" style="padding:8px 10px;font-size:12.5px;background:var(--surface-blue);"><strong>In TTSD:</strong> ' + esc(t.ttsd_example) + "</div>" + (t.external_url ? '<div style="margin-top:8px;"><a href="' + esc(t.external_url) + '" target="_blank" rel="noopener noreferrer" style="font-size:12px;font-weight:700;">' + esc(t.external_label) + "</a></div>" : "") + "</article>";
      }).join("");
    }

    function renderManifest() {
      var ms = data.manifest_summary;
      document.getElementById("ev-manifest-badge").textContent = ms.total_verified + " / " + ms.total_files + " SHA-256 Verified";
      var catWrap = document.getElementById("ev-manifest-cat-pills");
      catWrap.innerHTML = '<button type="button" class="pill-btn' + (STATE.manCat === "all" ? " active" : "") + '" data-mc="all">All (' + ms.total_files + ")</button>" +
        ms.agencies.map(function (a) {
          return '<button type="button" class="pill-btn' + (STATE.manCat === a.category ? " active" : "") + '" data-mc="' + esc(a.category) + '">' + esc(a.category.toUpperCase()) + " (" + a.file_count + ")</button>";
        }).join("");
      catWrap.querySelectorAll("button").forEach(function (b) { b.addEventListener("click", function () { STATE.manCat = b.getAttribute("data-mc"); renderManifest(); }); });

      var q = STATE.manQuery.trim().toLowerCase();
      var files = ms.files.filter(function (f) {
        if (STATE.manCat !== "all" && f.category !== STATE.manCat) return false;
        if (q && (f.id + " " + f.publisher + " " + f.notes + " " + f.local_path).toLowerCase().indexOf(q) === -1) return false;
        return true;
      });
      document.getElementById("ev-manifest-table").innerHTML =
        '<thead><tr><th>File ID</th><th>Category</th><th>Publisher</th><th class="num">Size</th><th>SHA-256</th><th>Source</th></tr></thead><tbody>' +
        files.map(function (f) {
          return "<tr><td><strong>" + esc(f.id) + '</strong><div class="text-muted" style="font-size:11.5px;">' + esc(f.notes) + '</div></td><td><span class="badge badge-info">' + esc(f.category) + "</span></td><td>" + esc(f.publisher) + '</td><td class="num">' + (f.bytes / 1024).toFixed(1) + ' KB</td><td style="font-family:var(--font-mono);font-size:11.5px;">' + esc(f.sha256_short) + '</td><td><a href="' + esc(f.url) + '" target="_blank" rel="noopener noreferrer">Official &#8599;</a></td></tr>';
        }).join("") +
        "</tbody>";
    }

    document.getElementById("ev-glossary-search").addEventListener("input", function (e) { STATE.glossaryQuery = e.target.value; renderGlossary(); });
    document.getElementById("ev-manifest-search").addEventListener("input", function (e) { STATE.manQuery = e.target.value; renderManifest(); });
    renderFigures();
    renderGlossary();
    renderManifest();
  }

  function boot() {
    var savedTheme = "light";
    var savedMode = "brief";
    try {
      savedTheme = localStorage.getItem("ttsd_theme") || "light";
      savedMode = localStorage.getItem("ttsd_reading_mode") || "brief";
    } catch (e) {}
    renderHeaderFooter();
    ensureOverlays();
    setTheme(savedTheme);
    setMode(savedMode);
    initGlobalDelegation();

    var page = document.body.getAttribute("data-page");
    if (page === "index" || page === "overview_old") initIndexPage();
    else if (page === "options") initOptionsPage();
    else if (page === "map") initMapPage();
    else if (page === "forecast") initForecastPage();
    else if (page === "factcheck") initFactCheckPage();
    else if (page === "action") initActionPage();
    else if (page === "reports") initReportsPage();
  }

  if (document.readyState === "loading") document.addEventListener("DOMContentLoaded", boot);
  else boot();
})();
