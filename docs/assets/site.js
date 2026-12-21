/* TTSD K-5 Audit Website Controller (Zero CDN / Offline Safe) */
(function () {
  var NAV_PAGES = [
    { href: "index.html", label: "Overview" },
    { href: "forecast.html", label: "Forecast" },
    { href: "map.html", label: "Maps & Walk Zones" },
    { href: "options.html", label: "Scenario Lab" },
    { href: "factcheck.html", label: "Fact-Check" },
    { href: "action.html", label: "FAQ" },
    { href: "reports.html", label: "Evidence & Data" }
  ];

  var OPTION_META = {
    Status_Quo_Baseline: {
      name: "Do Nothing",
      family: "Baseline",
      shortDesc: "Keep all 11 schools and current 2026–27 boundaries unchanged.",
      summary: "Keep all 11 schools and today’s boundary lines unchanged through 2031–32."
    },
    Option_0_TTSD_Proposed_B2: {
      name: "Option 0 - District Proposal",
      family: "District Closure",
      shortDesc: "Close Alberta Rider in 2028–29 (34% Art Rutkin / 66% Deer Creek), convert Metzger & Bridgeport into Dual-Language-only hubs, and move 8 zones.",
      summary: "Close Alberta Rider in 2028–29 (shifting kids 34% to Art Rutkin and 66% to Deer Creek), convert Metzger & Bridgeport into Dual-Language-only hubs, move 8 boundary zones districtwide, keep Kingston Terrace at Deer Creek, and host Durham & Bridgeport construction."
    },
    Option_1_North_of_Beef_Bend: {
      name: "Option 1 - Recommendation",
      family: "Keep All 11 Open",
      shortDesc: "Keep all 11 schools open without Dual-Language-only hubs. Move homes north of Beef Bend Rd to Alberta Rider and Tualatin homes east of 99W to Tualatin ES; keep SW 130th Ter and all 1,577 Kingston Terrace homes in Deer Creek.",
      summary: "Keep all 11 schools open without Dual-Language-only conversions. Move 49 streets strictly north of SW Beef Bend Rd (618 homes) to Alberta Rider and 41 Tualatin streets east of Hwy 99W (458 homes, 0 lost walk zones) to Tualatin ES—keeping Deer Creek ES, SW 130th Ter, and all 1,577 Kingston Terrace homes in Deer Creek."
    },
    Option_1_Keep_AR_West_Redraw: {
      name: "Option 1 (KT Growth Test)",
      family: "Keep All 11 Open",
      shortDesc: "Earlier conceptual growth test routing 75% of Kingston Terrace new homes to AR.",
      summary: "Earlier conceptual test routing 75% of Kingston Terrace growth to Alberta Rider."
    },
    Option_1b_West_Redraw_Plus_TWI: {
      name: "Option 1b - Keep AR + Dual-Language Hubs",
      family: "Other Stress Tests",
      shortDesc: "Keep all 11 schools open, but also convert Metzger & Bridgeport into Dual-Language-only hubs (-$11.74M busing; 53.5% walking).",
      summary: "Stress test keeping all 11 schools open while also adopting TTSD’s Metzger and Bridgeport Dual-Language-only magnet conversions—cutting district walk zones to 53.5% and adding 15.44 extra bus routes."
    },
    Option_2_Mothball_Swing_Reopen: {
      name: "Option 2 - 2-Yr Construction Swing",
      family: "Temporary Swing",
      shortDesc: "Host Durham (2028–29) and Bridgeport (2029–30) construction at Alberta Rider to save $2.5M in portables, keep the building, and reopen it in 2030–31.",
      summary: "Use Alberta Rider temporarily for Durham (2028–29) and Bridgeport (2029–30) construction to save $2.5M in portables, keep the building, and reopen Alberta Rider in 2030–31."
    },
    Option_3a_With_B2_Cascade: {
      name: "Option 3a - 50/50 Split + Portables + East",
      family: "50/50 Split Tests",
      shortDesc: "Close Alberta Rider, split students 50/50 between Art Rutkin and Deer Creek with Deer Creek’s 75 portable seats kept, plus east-side changes.",
      summary: "Close Alberta Rider in 2028–29, split its students 50/50 between Art Rutkin and Deer Creek while keeping Deer Creek’s 75 portable seats, and keep all east-side boundary changes."
    },
    Option_3b_Direct_West_No_Cascade: {
      name: "Option 3b - 50/50 Split + Portables Only",
      family: "50/50 Split Tests",
      shortDesc: "Close Alberta Rider, split students 50/50 between Art Rutkin and Deer Creek with Deer Creek’s 75 portable seats kept, and skip east-side changes.",
      summary: "Close Alberta Rider in 2028–29, split its students 50/50 between Art Rutkin and Deer Creek while keeping Deer Creek’s 75 portable seats, with no east-side boundary changes."
    },
    Option_4_Alt_Closure_Mary_Woodward: {
      name: "Option 4 - Close 1979 Woodward",
      family: "Alt. Closure Test",
      shortDesc: "Close older Mary Woodward instead (50% AR / 30% C.F. Tigard / 20% Art Rutkin); fails because it strands $25M promised in the May 2025 voter bond.",
      summary: "Close 1979 Mary Woodward in 2028–29 (splitting students 50% to Alberta Rider, 30% to C.F. Tigard, 20% to Art Rutkin); fails because it strands $25M promised in the May 2025 voter bond."
    },
    Option_5A_Trigger_West_Redraw: {
      name: "Option 5A - Pause & Verify",
      family: "Wait & Verify",
      shortDesc: "Hold today’s lines until TTSD releases its 3,953 model and 2026–28 home builds are verified, then apply Option 1 boundaries if growth hits >=60%.",
      summary: "Pause through 2028–29 until TTSD releases its unpublished model and real homebuilding is verified; then apply Option 1’s North of Beef Bend and Tualatin East of 99W boundaries instead of closing."
    },
    Option_5B_Trigger_Closure: {
      name: "Option 5B - Pause & Close If Stalled",
      family: "Wait & Verify",
      shortDesc: "Hold today’s lines through 2028–29; carry out TTSD’s delayed closure in 2030–31 only if Kingston Terrace building stalls below 40%.",
      summary: "Pause through 2028–29; carry out delayed closure with districtwide boundary shifts in 2030–31 only if Kingston Terrace construction stalls below 40%."
    }
  };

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
      verified: "Exact Match",
      verified_with_caveat: "Needs Context",
      discrepancy: "Data Mismatch",
      unverifiable_publicly: "Not Released Publicly"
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

  function mountQaAccordion(items, listId, searchId, toggleId) {
    var list = document.getElementById(listId);
    var searchEl = document.getElementById(searchId);
    var toggleEl = document.getElementById(toggleId);
    if (!list) return;
    var qaQuery = "";
    var allExpanded = false;
    function render() {
      var q = qaQuery.trim().toLowerCase();
      var filtered = (items || []).filter(function (item) {
        return !q || (item.num + " " + item.question + " " + item.answer).toLowerCase().indexOf(q) !== -1;
      });
      list.innerHTML = filtered.length ? filtered.map(function (item, idx) {
        var open = allExpanded || idx < 2;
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
    if (searchEl) searchEl.addEventListener("input", function (e) { qaQuery = e.target.value; render(); });
    if (toggleEl) toggleEl.addEventListener("click", function (e) {
      allExpanded = !allExpanded;
      e.currentTarget.textContent = allExpanded ? "Collapse All" : "Expand All";
      render();
    });
    render();
  }

  function currentFileName() {
    var parts = (window.location.pathname || "").replace(/\/+$/, "").split("/");
    var name = parts[parts.length - 1] || "index.html";
    return name.indexOf(".") === -1 ? name + ".html" : name;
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
        '  <nav class="nav-links" id="nav-links" aria-label="Primary navigation">' +
        NAV_PAGES.map(function (p) {
          return '<a class="nav-link' + (active === p.href ? " active" : "") + '" href="' + p.href + '">' + esc(p.label) + "</a>";
        }).join("") +
        "  </nav>" +
        '  <div class="nav-actions">' +
        '    <button type="button" class="btn-es" id="open-es-btn">Español</button>' +
        '    <button type="button" class="mobile-menu-btn" id="mobile-menu-btn" aria-expanded="false">Menu</button>' +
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

      var esBtn = document.getElementById("open-es-btn");
      if (esBtn) esBtn.addEventListener("click", openSpanishDrawer);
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
        '    <a href="index.html">Overview</a>' +
        '    <a href="forecast.html">Forecast</a>' +
        '    <a href="map.html">Maps &amp; Walk Zones</a>' +
        '    <a href="options.html">Scenario Lab</a>' +
        '    <a href="factcheck.html">Fact-Check</a>' +
        '    <a href="action.html">FAQ</a>' +
        '    <a href="reports.html">Evidence &amp; Data</a>' +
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

  function renderFacilityComparisonTable() {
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

    var homeMapSvg = document.getElementById("home-mini-map-svg");
    var SHIFT_ZONE_NUM = { 1: 1, 2: 2, 3: 3, 4: 4, 6: 5, 7: 6, 8: 7, 9: 8 };
    var MINI_LABEL_OFF = {
      "Metzger": [0, -10],
      "Mary Woodward": [0, -10],
      "Charles F. Tigard": [0, -10],
      "Alberta Rider": [0, -13],
      "Art Rutkin": [0, 14],
      "James Templeton": [0, -10],
      "Durham": [8, 14],
      "Deer Creek": [0, 14],
      "Tualatin": [-8, -10],
      "Bridgeport": [-4, -11],
      "Edward Byrom": [6, 14]
    };

    function bindHomeTip(node, html) {
      node.addEventListener("mousemove", function (e) { showTip(e, html); });
      node.addEventListener("mouseleave", hideTip);
    }

    function renderHomeMiniMap(layer) {
      if (!homeMapSvg) return;
      var homeMapLayer = layer || "option0";
      document.querySelectorAll("#home-map-pills button").forEach(function (b) {
        b.classList.toggle("active", b.getAttribute("data-layer") === homeMapLayer);
      });

      var subEl = document.getElementById("home-map-sub");
      var legEl = document.getElementById("home-map-legend");
      var nbMeta = data.option1_nb_meta || {};
      var opt1Obj = data.options.find(function (o) { return o.option_id === "Option_1_North_of_Beef_Bend"; });
      var opt1Util = opt1Obj && opt1Obj.variants && opt1Obj.variants.v2_Base ? opt1Obj.variants.v2_Base.schools_util_pct : null;
      var opt1Bounds = data.option1_nb_boundaries || [];
      var walkR = (data.map_meta && data.map_meta.walk_circle_svg_r) || 51.8;

      if (subEl) {
        if (homeMapLayer === "option0") {
          subEl.textContent = "Closes Alberta Rider; redraws 8 neighborhood zones (1–8) and cuts 785 walk-zone seats.";
        } else if (homeMapLayer === "option1") {
          subEl.textContent = "Keeps all 11 schools open; shifts Area A (Beef Bend N) to Alberta Rider & Area B (E of 99W) to Tualatin.";
        } else {
          subEl.textContent = "Today's 11 neighborhood zones shaded by how full each school is in 2026–27.";
        }
      }

      var svgParts = ['<rect x="0" y="0" width="760" height="520" fill="var(--map-bg)"/>'];

      if (homeMapLayer === "option1") {
        data.schools.forEach(function (s) {
          svgParts.push('<path d="' + s.map.svg_path + '" fill="var(--surface)" stroke="var(--muted)" stroke-opacity="0.55" stroke-width="1" stroke-dasharray="3,2"/>');
        });
        opt1Bounds.forEach(function (b, idx) {
          var u1 = opt1Util && opt1Util[b.name] != null ? Number(opt1Util[b.name]) : 0;
          var fill1 = u1 ? "color-mix(in srgb, " + utilColor(u1) + " 24%, var(--card-bg))" : "var(--card-bg)";
          svgParts.push('<path class="hmap-poly" data-kind="opt1" data-idx="' + idx + '" d="' + b.svg_path + '" fill="' + fill1 + '" stroke="#137333" stroke-width="1.8" style="cursor:pointer;"/>');
        });
        if (nbMeta.moved_a_svg_path) {
          svgParts.push('<path class="hmap-poly" data-kind="area" data-area="A" d="' + nbMeta.moved_a_svg_path + '" fill="#1a73e8" fill-opacity="0.45" stroke="#1a73e8" stroke-width="2" style="cursor:pointer;"/>');
        }
        if (nbMeta.moved_b_svg_path) {
          svgParts.push('<path class="hmap-poly" data-kind="area" data-area="B" d="' + nbMeta.moved_b_svg_path + '" fill="#0f766e" fill-opacity="0.45" stroke="#0f766e" stroke-width="2" style="cursor:pointer;"/>');
        }
      } else {
        data.schools.forEach(function (s, idx) {
          var isClosedAR = homeMapLayer === "option0" && s.name === "Alberta Rider";
          var uNow = Number(s.metrics.util_2026_27_pct || 0);
          var fill = isClosedAR
            ? "color-mix(in srgb, var(--chart-red) 14%, var(--card-bg))"
            : (homeMapLayer === "current"
              ? "color-mix(in srgb, " + utilColor(uNow) + " 30%, var(--card-bg))"
              : "var(--card-bg)");
          var stroke = isClosedAR ? "#d93025" : "var(--ink)";
          svgParts.push('<path class="hmap-poly" data-kind="school" data-idx="' + idx + '" d="' + s.map.svg_path + '" fill="' + fill + '" stroke="' + stroke + '" stroke-opacity="0.45" stroke-width="1.2" style="cursor:pointer;"/>');
        });
      }

      if (homeMapLayer === "option0") {
        data.shifts.forEach(function (sh, idx) {
          var zNum = SHIFT_ZONE_NUM[sh.shift_num] || (idx + 1);
          svgParts.push('<path class="hmap-poly" data-kind="shift" data-idx="' + idx + '" d="' + sh.svg_path + '" fill="' + sh.color + '" fill-opacity="0.72" stroke="#ffffff" stroke-width="1.3" style="cursor:pointer;"/>');
          svgParts.push('<circle class="hmap-poly" data-kind="shift" data-idx="' + idx + '" cx="' + sh.label_x + '" cy="' + sh.label_y + '" r="9.5" fill="#0f172a" stroke="#ffffff" stroke-width="1.5" style="cursor:pointer;"/>');
          svgParts.push('<text x="' + sh.label_x + '" y="' + (sh.label_y + 3.5) + '" text-anchor="middle" font-size="10" font-weight="800" fill="#ffffff" pointer-events="none">' + zNum + "</text>");
        });
      } else if (homeMapLayer === "option1") {
        if (nbMeta.bx_a != null && nbMeta.moved_a_svg_path) {
          svgParts.push('<circle class="hmap-poly" data-kind="area" data-area="A" cx="' + nbMeta.bx_a + '" cy="' + nbMeta.by_a + '" r="10.5" fill="#1a73e8" stroke="#ffffff" stroke-width="1.5" style="cursor:pointer;"/>');
          svgParts.push('<text x="' + nbMeta.bx_a + '" y="' + (nbMeta.by_a + 3.5) + '" text-anchor="middle" font-size="10" font-weight="800" fill="#ffffff" pointer-events="none">A</text>');
        }
        if (nbMeta.bx_b != null && nbMeta.moved_b_svg_path) {
          svgParts.push('<circle class="hmap-poly" data-kind="area" data-area="B" cx="' + nbMeta.bx_b + '" cy="' + nbMeta.by_b + '" r="10.5" fill="#0f766e" stroke="#ffffff" stroke-width="1.5" style="cursor:pointer;"/>');
          svgParts.push('<text x="' + nbMeta.bx_b + '" y="' + (nbMeta.by_b + 3.5) + '" text-anchor="middle" font-size="10" font-weight="800" fill="#ffffff" pointer-events="none">B</text>');
        }
      }

      data.schools.forEach(function (s) {
        var isClosedAR = homeMapLayer === "option0" && s.name === "Alberta Rider";
        svgParts.push('<circle cx="' + s.map.pin_x + '" cy="' + s.map.pin_y + '" r="' + walkR + '" fill="none" stroke="' + (isClosedAR ? "#d93025" : "var(--ink)") + '" stroke-opacity="' + (isClosedAR ? "0.65" : "0.26") + '" stroke-width="' + (isClosedAR ? "1.5" : "1") + '" stroke-dasharray="3,3" pointer-events="none"/>');
      });

      data.schools.forEach(function (s, idx) {
        var isClosedAR = homeMapLayer === "option0" && s.name === "Alberta Rider";
        var dotColor = isClosedAR ? "#d93025" : (homeMapLayer === "option1" ? "#137333" : "#1a73e8");
        var off = MINI_LABEL_OFF[s.name] || [0, 14];
        var lx = s.map.pin_x + off[0];
        var ly = s.map.pin_y + off[1];
        svgParts.push('<circle class="hmap-poly" data-kind="school" data-idx="' + idx + '" cx="' + s.map.pin_x + '" cy="' + s.map.pin_y + '" r="' + (isClosedAR ? "5.5" : "4.5") + '" fill="' + dotColor + '" stroke="#ffffff" stroke-width="1.5" style="cursor:pointer;"/>');
        svgParts.push('<text x="' + lx + '" y="' + ly + '" text-anchor="middle" font-size="10" font-weight="700" fill="' + (isClosedAR ? "#c5221f" : "var(--ink)") + '" style="paint-order:stroke;stroke:var(--map-label-halo);stroke-width:3px;stroke-linejoin:round;" pointer-events="none">' + esc(s.short_name || s.name) + (isClosedAR ? " (Closed)" : "") + "</text>");
      });

      homeMapSvg.innerHTML = svgParts.join("");

      homeMapSvg.querySelectorAll(".hmap-poly").forEach(function (el) {
        var kind = el.getAttribute("data-kind");
        if (kind === "shift") {
          var sh = data.shifts[Number(el.getAttribute("data-idx"))];
          var zNum = SHIFT_ZONE_NUM[sh.shift_num] || sh.shift_num;
          bindHomeTip(el, "<strong>Zone " + zNum + ": " + esc(sh.sending_school) + " &rarr; " + esc(sh.receiving_school) + "</strong><br>" + sh.n_res_parcels.toLocaleString() + " homes &middot; Avg trip: " + sh.mean_current_road_mi.toFixed(2) + " &rarr; " + sh.mean_option0_road_mi.toFixed(2) + " mi");
        } else if (kind === "area") {
          var isA = el.getAttribute("data-area") === "A";
          if (isA) {
            bindHomeTip(el, "<strong>Area A: North of Beef Bend &rarr; Alberta Rider</strong><br>" + (nbMeta.streets_a || 49) + " streets &middot; " + (nbMeta.homes_a || 618) + " homes (" + (nbMeta.walk_homes_a || 320) + " within 1 mi)");
          } else {
            bindHomeTip(el, "<strong>Area B: Tualatin E. of 99W &rarr; Tualatin</strong><br>" + (nbMeta.streets_b || 41) + " streets &middot; " + (nbMeta.homes_b || 458) + " homes (0 walk zones lost)");
          }
        } else if (kind === "opt1") {
          var b = opt1Bounds[Number(el.getAttribute("data-idx"))];
          var u1 = opt1Util && opt1Util[b.name] != null ? Number(opt1Util[b.name]).toFixed(1) + "% projected (2028–31)" : "";
          bindHomeTip(el, "<strong>" + esc(b.name) + " (Option 1)</strong><br>" + (u1 ? u1 + "<br>" : "") + esc(b.redraw_notes || ""));
        } else if (kind === "school") {
          var s = data.schools[Number(el.getAttribute("data-idx"))];
          var closedTxt = (homeMapLayer === "option0" && s.name === "Alberta Rider") ? "<br><span style=\"color:#d93025;font-weight:700;\">Closed in Option 0 (red dashed 1-mi walk zone lost)</span>" : "";
          bindHomeTip(el, "<strong>" + esc(s.name) + "</strong><br>Today (2026–27): " + s.prelim_2026_27 + " of " + s.capacities.closure + " seats (" + Number(s.metrics.util_2026_27_pct).toFixed(1) + "% full)" + closedTxt);
        }
      });

      if (legEl) {
        if (homeMapLayer === "option0") {
          legEl.innerHTML = '<span><i style="display:inline-block;width:10px;height:10px;border-radius:2px;background:#e37400;margin-right:4px;vertical-align:-1px;"></i>Zones 1–8 = Moved neighborhoods</span><span><i style="display:inline-block;width:10px;height:10px;border-radius:50%;border:1.5px dashed #d93025;margin-right:4px;vertical-align:-1px;"></i>Red dashed ring = Lost 1-mi walk zone</span>';
        } else if (homeMapLayer === "option1") {
          legEl.innerHTML = '<span><i style="display:inline-block;width:10px;height:10px;border-radius:2px;background:#1a73e8;margin-right:4px;vertical-align:-1px;"></i>Area A (Beef Bend N &rarr; AR)</span><span><i style="display:inline-block;width:10px;height:10px;border-radius:2px;background:#0f766e;margin-right:4px;vertical-align:-1px;"></i>Area B (Tualatin E of 99W &rarr; Tualatin)</span><span><i style="display:inline-block;width:12px;height:0;border-top:2px solid #137333;margin-right:4px;vertical-align:3px;"></i>Option 1 lines</span>';
        } else {
          legEl.innerHTML = '<span><i style="display:inline-block;width:10px;height:10px;border-radius:50%;border:1.5px dashed var(--ink);opacity:0.5;margin-right:4px;vertical-align:-1px;"></i>1-mi walk ring</span><span>Darker shading = fuller campus in 2026–27 (hover any zone)</span>';
        }
      }
    }

    function renderHomeBusChart() {
      var busSvg = document.getElementById("home-bus-svg");
      if (!busSvg) return;
      var SHORT_NAME = {
        "Status_Quo_Baseline": "Do Nothing (Today)",
        "Option_1_North_of_Beef_Bend": "Option 1 · Keep All 11",
        "Option_5A_Trigger_West_Redraw": "Option 5A · Trigger Pause",
        "Option_2_Mothball_Swing_Reopen": "Option 2 · 2-Yr Swing",
        "Option_0_TTSD_Proposed_B2": "Option 0 · District Plan"
      };
      var core = getCoreOptions(data).slice().sort(function (a, b) {
        var ga = Number((a.v4_transport && a.v4_transport.total_10yr_transport_gross_usd) || 0);
        var gb = Number((b.v4_transport && b.v4_transport.total_10yr_transport_gross_usd) || 0);
        if (ga !== gb) return ga - gb;
        return a.option_id === "Option_1_North_of_Beef_Bend" ? -1 : 1;
      });
      var maxGross = Math.max.apply(null, core.map(function (o) { return Number((o.v4_transport && o.v4_transport.total_10yr_transport_gross_usd) || 0); })) || 1;
      var barX = 158, maxBarW = 228;
      var parts = [
        '<text x="4" y="16" font-size="10" font-weight="700" fill="var(--muted)">SCENARIO</text>',
        '<text x="158" y="16" font-size="10" font-weight="700" fill="var(--muted)">10-YR TAXPAYER BUS COST</text>',
        '<text x="394" y="16" font-size="10" font-weight="700" fill="var(--muted)">COST</text>',
        '<text x="536" y="16" text-anchor="end" font-size="10" font-weight="700" fill="var(--muted)">1-MI WALK</text>',
        '<line x1="0" y1="24" x2="540" y2="24" stroke="var(--border-light)" stroke-width="1"/>'
      ];

      core.forEach(function (opt, idx) {
        var tr = opt.v4_transport || {};
        var gross = Number(tr.total_10yr_transport_gross_usd || 0);
        var perm = Number(tr.perm_total_routes_base || 0);
        var swingYrs = Number(tr.swing_total_route_years_base || 0);
        var walkPct = Number(tr.walk_zone_pct_base || 0);
        var rowY = 32 + idx * 46;
        var barW = gross > 0 ? Math.max(8, Math.round((gross / maxGross) * maxBarW)) : 0;
        var barColor = gross === 0 ? "#137333" : (gross < 2000000 ? "#137333" : (opt.option_id === "Option_0_TTSD_Proposed_B2" ? "#d93025" : "#e37400"));
        var walkColor = walkPct >= 64 ? "#137333" : (walkPct >= 52 ? "#b06000" : "#c5221f");
        var routeSub = opt.option_id === "Option_5A_Trigger_West_Redraw"
          ? "0 in 2028 · +0.9 after trigger"
          : (perm === 0
            ? "0 extra routes"
            : (swingYrs > 0 ? "+" + perm.toFixed(1) + " perm + " + swingYrs + " shuttle" : "+" + perm.toFixed(1) + " extra route"));
        var lbl = SHORT_NAME[opt.option_id] || ((OPTION_META[opt.option_id] && OPTION_META[opt.option_id].name) || opt.option_id);

        parts.push('<g class="home-bus-row" data-idx="' + idx + '" style="cursor:pointer;">');
        parts.push('<rect x="0" y="' + rowY + '" width="540" height="42" rx="6" fill="transparent"/>');
        parts.push('<text x="4" y="' + (rowY + 15) + '" font-size="11.5" font-weight="700" fill="var(--ink)">' + esc(lbl) + "</text>");
        parts.push('<text x="4" y="' + (rowY + 29) + '" font-size="10" fill="var(--muted)">' + esc(routeSub) + "</text>");
        parts.push('<rect x="' + barX + '" y="' + (rowY + 8) + '" width="' + maxBarW + '" height="20" rx="4" fill="var(--surface)" stroke="var(--border-light)"/>');
        if (barW > 0) {
          parts.push('<rect x="' + barX + '" y="' + (rowY + 8) + '" width="' + barW + '" height="20" rx="4" fill="' + barColor + '"/>');
        }
        parts.push('<text x="394" y="' + (rowY + 22) + '" font-size="12" font-weight="800" fill="' + (gross > 2000000 ? barColor : "var(--ink)") + '">' + (gross === 0 ? "$0" : fmtUsdM(gross)) + "</text>");
        parts.push('<text x="536" y="' + (rowY + 22) + '" text-anchor="end" font-size="11.5" font-weight="700" fill="' + walkColor + '">' + walkPct.toFixed(1) + "%</text>");
        parts.push("</g>");
      });

      parts.push('<line x1="' + barX + '" y1="264" x2="' + (barX + maxBarW) + '" y2="264" stroke="var(--border)" stroke-width="1"/>');
      parts.push('<text x="' + barX + '" y="276" font-size="9.5" fill="var(--muted)">$0</text>');
      parts.push('<text x="' + (barX + Math.round(maxBarW * 0.5)) + '" y="276" text-anchor="middle" font-size="9.5" fill="var(--muted)">' + fmtUsdM(maxGross * 0.5) + "</text>");
      parts.push('<text x="' + (barX + maxBarW) + '" y="276" text-anchor="end" font-size="9.5" fill="var(--muted)">' + fmtUsdM(maxGross) + "</text>");

      busSvg.innerHTML = parts.join("");

      busSvg.querySelectorAll(".home-bus-row").forEach(function (rowEl) {
        var opt = core[Number(rowEl.getAttribute("data-idx"))];
        var tr = opt.v4_transport || {};
        var gross = Number(tr.total_10yr_transport_gross_usd || 0);
        var local = Number(tr.total_10yr_transport_local_usd || 0);
        var state = Math.max(0, gross - local);
        var tip = "<strong>" + esc((OPTION_META[opt.option_id] && OPTION_META[opt.option_id].name) || opt.option_id) + "</strong><br>" +
          "10-Yr Taxpayer Total: <strong>" + (gross === 0 ? "$0" : fmtUsdM(gross)) + "</strong>" +
          (gross > 0 ? " (" + fmtUsdM(local) + " local TTSD + " + fmtUsdM(state) + " state SSF)" : "") + "<br>" +
          "Routes: +" + Number(tr.perm_total_routes_base || 0).toFixed(1) + " permanent" +
          (tr.swing_total_route_years_base ? " + " + tr.swing_total_route_years_base + " shuttle route-yrs" : "") + "<br>" +
          "1-Mile Walk Access: <strong>" + Number(tr.walk_zone_pct_base || 0).toFixed(1) + "%</strong> &middot; Avg trip: " + Number(tr.mean_road_miles_base || 0).toFixed(2) + " mi";
        bindHomeTip(rowEl, tip);
      });
    }

    document.querySelectorAll("#home-map-pills button").forEach(function (btn) {
      btn.addEventListener("click", function () {
        renderHomeMiniMap(btn.getAttribute("data-layer"));
      });
    });
    renderHomeMiniMap("option0");
    renderHomeBusChart();
  }

  var CORE_OPTION_IDS = [
    "Status_Quo_Baseline",
    "Option_0_TTSD_Proposed_B2",
    "Option_1_North_of_Beef_Bend",
    "Option_2_Mothball_Swing_Reopen",
    "Option_5A_Trigger_West_Redraw"
  ];

  function getVisibleOptions(data) {
    return (data.options || []).filter(function (o) {
      return o.option_id !== "Option_1_Keep_AR_West_Redraw";
    });
  }

  function getCoreOptions(data) {
    var byId = {};
    getVisibleOptions(data).forEach(function (o) { byId[o.option_id] = o; });
    return CORE_OPTION_IDS.map(function (id) { return byId[id]; }).filter(Boolean);
  }

  function getStressTestOptions(data) {
    return getVisibleOptions(data).filter(function (o) {
      return CORE_OPTION_IDS.indexOf(o.option_id) === -1;
    });
  }

  /* ================= PAGE 1: INDEX ================= */
  function initIndexPage() {
    var data = window.TTSD_DATA;
    renderFacilityComparisonTable();

    var tTbl = document.getElementById("home-transport-table");
    if (tTbl && data.options) {
      var pick = [
        "Status_Quo_Baseline",
        "Option_0_TTSD_Proposed_B2",
        "Option_1_North_of_Beef_Bend",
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

    var allOptTbl = document.getElementById("home-all-options-table");
    if (allOptTbl && data.options) {
      allOptTbl.innerHTML =
        '<thead><tr><th style="min-width:255px;">Scenario (Click to Test)</th><th class="num">Kids<br>Moving</th><th class="num">Alberta<br>Rider</th><th class="num">Deer<br>Creek</th><th class="num">Tualatin</th><th class="num">Art<br>Rutkin</th><th class="num">Can Walk<br>&le;1 Mi</th><th class="num">+Bus<br>Routes</th><th class="num">10-Yr<br>Local Net</th><th class="num">10-Yr<br>Total Tax</th></tr></thead><tbody>' +
        getCoreOptions(data).map(function (opt) {
          var meta = OPTION_META[opt.option_id] || { name: opt.short_label, family: opt.option_group };
          var u = opt.variants.v2_Base.schools_util_pct;
          var vt = opt.v4_transport;
          var netLoc = vt.net_10yr_after_transport_local_usd;
          var netGrs = vt.net_10yr_after_transport_gross_usd;
          return (
            "<tr>" +
            '<td><a href="options.html?opt=' + esc(opt.option_id) + '"><strong>' + esc(meta.name) + '</strong></a><div class="text-muted" style="font-size:12.5px;margin-top:2px;line-height:1.35;">' + esc(meta.shortDesc || meta.summary || opt.description) + "</div></td>" +
            '<td class="num">' + opt.reassigned_2028_29.toFixed(0) + "</td>" +
            '<td class="num">' + (opt.sim.ar_closes ? '<span class="text-muted">Closed</span>' : u["Alberta Rider"].toFixed(1) + "%") + "</td>" +
            '<td class="num"><span class="' + utilBadgeClass(u["Deer Creek"]) + '">' + u["Deer Creek"].toFixed(1) + "%</span></td>" +
            '<td class="num"><span class="' + utilBadgeClass(u["Tualatin"]) + '">' + u["Tualatin"].toFixed(1) + "%</span></td>" +
            '<td class="num"><span class="' + utilBadgeClass(u["Art Rutkin"]) + '">' + u["Art Rutkin"].toFixed(1) + "%</span></td>" +
            '<td class="num">' + vt.walk_zone_pct_base.toFixed(1) + "%</td>" +
            '<td class="num">' + (vt.perm_total_routes_base > 0 ? "+" : "") + vt.perm_total_routes_base.toFixed(1) + (vt.swing_total_route_years_base > 0 ? " (+swing)" : "") + "</td>" +
            '<td class="num"><strong class="' + (netLoc < 0 ? "text-err" : (netLoc > 0 ? "text-ok" : "")) + '">' + fmtUsdM(netLoc) + "</strong></td>" +
            '<td class="num"><strong class="' + (netGrs < 0 ? "text-err" : (netGrs > 0 ? "text-ok" : "")) + '">' + fmtUsdM(netGrs) + "</strong></td>" +
            "</tr>"
          );
        }).join("") +
        "</tbody>";
    }

    var homeMapSvg = document.getElementById("home-mini-map-svg");
    var SHIFT_ZONE_NUM = { 1: 1, 2: 2, 3: 3, 4: 4, 6: 5, 7: 6, 8: 7, 9: 8 };
    var MINI_LABEL_OFF = {
      "Metzger": [0, -10],
      "Mary Woodward": [0, -10],
      "Charles F. Tigard": [0, -10],
      "Alberta Rider": [0, -13],
      "Art Rutkin": [0, 14],
      "James Templeton": [0, -10],
      "Durham": [8, 14],
      "Deer Creek": [0, 14],
      "Tualatin": [-8, -10],
      "Bridgeport": [-4, -11],
      "Edward Byrom": [6, 14]
    };

    function bindHomeTip(node, html) {
      node.addEventListener("mousemove", function (e) { showTip(e, html); });
      node.addEventListener("mouseleave", hideTip);
    }

    function renderHomeMiniMap(layer) {
      if (!homeMapSvg) return;
      var homeMapLayer = layer || "option0";
      document.querySelectorAll("#home-map-pills button").forEach(function (b) {
        b.classList.toggle("active", b.getAttribute("data-layer") === homeMapLayer);
      });

      var subEl = document.getElementById("home-map-sub");
      var legEl = document.getElementById("home-map-legend");
      var nbMeta = data.option1_nb_meta || {};
      var opt1Obj = data.options.find(function (o) { return o.option_id === "Option_1_North_of_Beef_Bend"; });
      var opt1Util = opt1Obj && opt1Obj.variants && opt1Obj.variants.v2_Base ? opt1Obj.variants.v2_Base.schools_util_pct : null;
      var opt1Bounds = data.option1_nb_boundaries || [];
      var walkR = (data.map_meta && data.map_meta.walk_circle_svg_r) || 51.8;

      if (subEl) {
        if (homeMapLayer === "option0") {
          subEl.textContent = "Closes Alberta Rider; redraws 8 neighborhood zones (1–8) and cuts 785 walk-zone seats.";
        } else if (homeMapLayer === "option1") {
          subEl.textContent = "Keeps all 11 schools open; shifts Area A (Beef Bend N) to Alberta Rider & Area B (E of 99W) to Tualatin.";
        } else {
          subEl.textContent = "Today's 11 neighborhood zones shaded by how full each school is in 2026–27.";
        }
      }

      var svgParts = ['<rect x="0" y="0" width="760" height="520" fill="var(--map-bg)"/>'];

      if (homeMapLayer === "option1") {
        data.schools.forEach(function (s) {
          svgParts.push('<path d="' + s.map.svg_path + '" fill="var(--surface)" stroke="var(--muted)" stroke-opacity="0.55" stroke-width="1" stroke-dasharray="3,2"/>');
        });
        opt1Bounds.forEach(function (b, idx) {
          var u1 = opt1Util && opt1Util[b.name] != null ? Number(opt1Util[b.name]) : 0;
          var fill1 = u1 ? "color-mix(in srgb, " + utilColor(u1) + " 24%, var(--card-bg))" : "var(--card-bg)";
          svgParts.push('<path class="hmap-poly" data-kind="opt1" data-idx="' + idx + '" d="' + b.svg_path + '" fill="' + fill1 + '" stroke="#137333" stroke-width="1.8" style="cursor:pointer;"/>');
        });
        if (nbMeta.moved_a_svg_path) {
          svgParts.push('<path class="hmap-poly" data-kind="area" data-area="A" d="' + nbMeta.moved_a_svg_path + '" fill="#1a73e8" fill-opacity="0.45" stroke="#1a73e8" stroke-width="2" style="cursor:pointer;"/>');
        }
        if (nbMeta.moved_b_svg_path) {
          svgParts.push('<path class="hmap-poly" data-kind="area" data-area="B" d="' + nbMeta.moved_b_svg_path + '" fill="#0f766e" fill-opacity="0.45" stroke="#0f766e" stroke-width="2" style="cursor:pointer;"/>');
        }
      } else {
        data.schools.forEach(function (s, idx) {
          var isClosedAR = homeMapLayer === "option0" && s.name === "Alberta Rider";
          var uNow = Number(s.metrics.util_2026_27_pct || 0);
          var fill = isClosedAR
            ? "color-mix(in srgb, var(--chart-red) 14%, var(--card-bg))"
            : (homeMapLayer === "current"
              ? "color-mix(in srgb, " + utilColor(uNow) + " 30%, var(--card-bg))"
              : "var(--card-bg)");
          var stroke = isClosedAR ? "#d93025" : "var(--ink)";
          svgParts.push('<path class="hmap-poly" data-kind="school" data-idx="' + idx + '" d="' + s.map.svg_path + '" fill="' + fill + '" stroke="' + stroke + '" stroke-opacity="0.45" stroke-width="1.2" style="cursor:pointer;"/>');
        });
      }

      if (homeMapLayer === "option0") {
        data.shifts.forEach(function (sh, idx) {
          var zNum = SHIFT_ZONE_NUM[sh.shift_num] || (idx + 1);
          svgParts.push('<path class="hmap-poly" data-kind="shift" data-idx="' + idx + '" d="' + sh.svg_path + '" fill="' + sh.color + '" fill-opacity="0.72" stroke="#ffffff" stroke-width="1.3" style="cursor:pointer;"/>');
          svgParts.push('<circle class="hmap-poly" data-kind="shift" data-idx="' + idx + '" cx="' + sh.label_x + '" cy="' + sh.label_y + '" r="9.5" fill="#0f172a" stroke="#ffffff" stroke-width="1.5" style="cursor:pointer;"/>');
          svgParts.push('<text x="' + sh.label_x + '" y="' + (sh.label_y + 3.5) + '" text-anchor="middle" font-size="10" font-weight="800" fill="#ffffff" pointer-events="none">' + zNum + "</text>");
        });
      } else if (homeMapLayer === "option1") {
        if (nbMeta.bx_a != null && nbMeta.moved_a_svg_path) {
          svgParts.push('<circle class="hmap-poly" data-kind="area" data-area="A" cx="' + nbMeta.bx_a + '" cy="' + nbMeta.by_a + '" r="10.5" fill="#1a73e8" stroke="#ffffff" stroke-width="1.5" style="cursor:pointer;"/>');
          svgParts.push('<text x="' + nbMeta.bx_a + '" y="' + (nbMeta.by_a + 3.5) + '" text-anchor="middle" font-size="10" font-weight="800" fill="#ffffff" pointer-events="none">A</text>');
        }
        if (nbMeta.bx_b != null && nbMeta.moved_b_svg_path) {
          svgParts.push('<circle class="hmap-poly" data-kind="area" data-area="B" cx="' + nbMeta.bx_b + '" cy="' + nbMeta.by_b + '" r="10.5" fill="#0f766e" stroke="#ffffff" stroke-width="1.5" style="cursor:pointer;"/>');
          svgParts.push('<text x="' + nbMeta.bx_b + '" y="' + (nbMeta.by_b + 3.5) + '" text-anchor="middle" font-size="10" font-weight="800" fill="#ffffff" pointer-events="none">B</text>');
        }
      }

      data.schools.forEach(function (s) {
        var isClosedAR = homeMapLayer === "option0" && s.name === "Alberta Rider";
        svgParts.push('<circle cx="' + s.map.pin_x + '" cy="' + s.map.pin_y + '" r="' + walkR + '" fill="none" stroke="' + (isClosedAR ? "#d93025" : "var(--ink)") + '" stroke-opacity="' + (isClosedAR ? "0.65" : "0.26") + '" stroke-width="' + (isClosedAR ? "1.5" : "1") + '" stroke-dasharray="3,3" pointer-events="none"/>');
      });

      data.schools.forEach(function (s, idx) {
        var isClosedAR = homeMapLayer === "option0" && s.name === "Alberta Rider";
        var dotColor = isClosedAR ? "#d93025" : (homeMapLayer === "option1" ? "#137333" : "#1a73e8");
        var off = MINI_LABEL_OFF[s.name] || [0, 14];
        var lx = s.map.pin_x + off[0];
        var ly = s.map.pin_y + off[1];
        svgParts.push('<circle class="hmap-poly" data-kind="school" data-idx="' + idx + '" cx="' + s.map.pin_x + '" cy="' + s.map.pin_y + '" r="' + (isClosedAR ? "5.5" : "4.5") + '" fill="' + dotColor + '" stroke="#ffffff" stroke-width="1.5" style="cursor:pointer;"/>');
        svgParts.push('<text x="' + lx + '" y="' + ly + '" text-anchor="middle" font-size="10" font-weight="700" fill="' + (isClosedAR ? "#c5221f" : "var(--ink)") + '" style="paint-order:stroke;stroke:var(--map-label-halo);stroke-width:3px;stroke-linejoin:round;" pointer-events="none">' + esc(s.short_name || s.name) + (isClosedAR ? " (Closed)" : "") + "</text>");
      });

      homeMapSvg.innerHTML = svgParts.join("");

      homeMapSvg.querySelectorAll(".hmap-poly").forEach(function (el) {
        var kind = el.getAttribute("data-kind");
        if (kind === "shift") {
          var sh = data.shifts[Number(el.getAttribute("data-idx"))];
          var zNum = SHIFT_ZONE_NUM[sh.shift_num] || sh.shift_num;
          bindHomeTip(el, "<strong>Zone " + zNum + ": " + esc(sh.sending_school) + " &rarr; " + esc(sh.receiving_school) + "</strong><br>" + sh.n_res_parcels.toLocaleString() + " homes &middot; Avg trip: " + sh.mean_current_road_mi.toFixed(2) + " &rarr; " + sh.mean_option0_road_mi.toFixed(2) + " mi");
        } else if (kind === "area") {
          var isA = el.getAttribute("data-area") === "A";
          if (isA) {
            bindHomeTip(el, "<strong>Area A: North of Beef Bend &rarr; Alberta Rider</strong><br>" + (nbMeta.streets_a || 49) + " streets &middot; " + (nbMeta.homes_a || 618) + " homes (" + (nbMeta.walk_homes_a || 320) + " within 1 mi)");
          } else {
            bindHomeTip(el, "<strong>Area B: Tualatin E. of 99W &rarr; Tualatin</strong><br>" + (nbMeta.streets_b || 41) + " streets &middot; " + (nbMeta.homes_b || 458) + " homes (0 walk zones lost)");
          }
        } else if (kind === "opt1") {
          var b = opt1Bounds[Number(el.getAttribute("data-idx"))];
          var u1 = opt1Util && opt1Util[b.name] != null ? Number(opt1Util[b.name]).toFixed(1) + "% projected (2028–31)" : "";
          bindHomeTip(el, "<strong>" + esc(b.name) + " (Option 1)</strong><br>" + (u1 ? u1 + "<br>" : "") + esc(b.redraw_notes || ""));
        } else if (kind === "school") {
          var s = data.schools[Number(el.getAttribute("data-idx"))];
          var closedTxt = (homeMapLayer === "option0" && s.name === "Alberta Rider") ? "<br><span style=\"color:#d93025;font-weight:700;\">Closed in Option 0 (red dashed 1-mi walk zone lost)</span>" : "";
          bindHomeTip(el, "<strong>" + esc(s.name) + "</strong><br>Today (2026–27): " + s.prelim_2026_27 + " of " + s.capacities.closure + " seats (" + Number(s.metrics.util_2026_27_pct).toFixed(1) + "% full)" + closedTxt);
        }
      });

      if (legEl) {
        if (homeMapLayer === "option0") {
          legEl.innerHTML = '<span><i style="display:inline-block;width:10px;height:10px;border-radius:2px;background:#e37400;margin-right:4px;vertical-align:-1px;"></i>Zones 1–8 = Moved neighborhoods</span><span><i style="display:inline-block;width:10px;height:10px;border-radius:50%;border:1.5px dashed #d93025;margin-right:4px;vertical-align:-1px;"></i>Red dashed ring = Lost 1-mi walk zone</span>';
        } else if (homeMapLayer === "option1") {
          legEl.innerHTML = '<span><i style="display:inline-block;width:10px;height:10px;border-radius:2px;background:#1a73e8;margin-right:4px;vertical-align:-1px;"></i>Area A (Beef Bend N &rarr; AR)</span><span><i style="display:inline-block;width:10px;height:10px;border-radius:2px;background:#0f766e;margin-right:4px;vertical-align:-1px;"></i>Area B (Tualatin E of 99W &rarr; Tualatin)</span><span><i style="display:inline-block;width:12px;height:0;border-top:2px solid #137333;margin-right:4px;vertical-align:3px;"></i>Option 1 lines</span>';
        } else {
          legEl.innerHTML = '<span><i style="display:inline-block;width:10px;height:10px;border-radius:50%;border:1.5px dashed var(--ink);opacity:0.5;margin-right:4px;vertical-align:-1px;"></i>1-mi walk ring</span><span>Darker shading = fuller campus in 2026–27 (hover any zone)</span>';
        }
      }
    }

    function renderHomeBusChart() {
      var busSvg = document.getElementById("home-bus-svg");
      if (!busSvg) return;
      var SHORT_NAME = {
        "Status_Quo_Baseline": "Do Nothing (Today)",
        "Option_1_North_of_Beef_Bend": "Option 1 · Keep All 11",
        "Option_5A_Trigger_West_Redraw": "Option 5A · Trigger Pause",
        "Option_2_Mothball_Swing_Reopen": "Option 2 · 2-Yr Swing",
        "Option_0_TTSD_Proposed_B2": "Option 0 · District Plan"
      };
      var core = getCoreOptions(data).slice().sort(function (a, b) {
        var ga = Number((a.v4_transport && a.v4_transport.total_10yr_transport_gross_usd) || 0);
        var gb = Number((b.v4_transport && b.v4_transport.total_10yr_transport_gross_usd) || 0);
        if (ga !== gb) return ga - gb;
        return a.option_id === "Option_1_North_of_Beef_Bend" ? -1 : 1;
      });
      var maxGross = Math.max.apply(null, core.map(function (o) { return Number((o.v4_transport && o.v4_transport.total_10yr_transport_gross_usd) || 0); })) || 1;
      var barX = 158, maxBarW = 228;
      var parts = [
        '<text x="4" y="16" font-size="10" font-weight="700" fill="var(--muted)">SCENARIO</text>',
        '<text x="158" y="16" font-size="10" font-weight="700" fill="var(--muted)">10-YR TAXPAYER BUS COST</text>',
        '<text x="394" y="16" font-size="10" font-weight="700" fill="var(--muted)">COST</text>',
        '<text x="536" y="16" text-anchor="end" font-size="10" font-weight="700" fill="var(--muted)">1-MI WALK</text>',
        '<line x1="0" y1="24" x2="540" y2="24" stroke="var(--border-light)" stroke-width="1"/>'
      ];

      core.forEach(function (opt, idx) {
        var tr = opt.v4_transport || {};
        var gross = Number(tr.total_10yr_transport_gross_usd || 0);
        var perm = Number(tr.perm_total_routes_base || 0);
        var swingYrs = Number(tr.swing_total_route_years_base || 0);
        var walkPct = Number(tr.walk_zone_pct_base || 0);
        var rowY = 32 + idx * 46;
        var barW = gross > 0 ? Math.max(8, Math.round((gross / maxGross) * maxBarW)) : 0;
        var barColor = gross === 0 ? "#137333" : (gross < 2000000 ? "#137333" : (opt.option_id === "Option_0_TTSD_Proposed_B2" ? "#d93025" : "#e37400"));
        var walkColor = walkPct >= 64 ? "#137333" : (walkPct >= 52 ? "#b06000" : "#c5221f");
        var routeSub = opt.option_id === "Option_5A_Trigger_West_Redraw"
          ? "0 in 2028 · +0.9 after trigger"
          : (perm === 0
            ? "0 extra routes"
            : (swingYrs > 0 ? "+" + perm.toFixed(1) + " perm + " + swingYrs + " shuttle" : "+" + perm.toFixed(1) + " extra route"));
        var lbl = SHORT_NAME[opt.option_id] || ((OPTION_META[opt.option_id] && OPTION_META[opt.option_id].name) || opt.option_id);

        parts.push('<g class="home-bus-row" data-idx="' + idx + '" style="cursor:pointer;">');
        parts.push('<rect x="0" y="' + rowY + '" width="540" height="42" rx="6" fill="transparent"/>');
        parts.push('<text x="4" y="' + (rowY + 15) + '" font-size="11.5" font-weight="700" fill="var(--ink)">' + esc(lbl) + "</text>");
        parts.push('<text x="4" y="' + (rowY + 29) + '" font-size="10" fill="var(--muted)">' + esc(routeSub) + "</text>");
        parts.push('<rect x="' + barX + '" y="' + (rowY + 8) + '" width="' + maxBarW + '" height="20" rx="4" fill="var(--surface)" stroke="var(--border-light)"/>');
        if (barW > 0) {
          parts.push('<rect x="' + barX + '" y="' + (rowY + 8) + '" width="' + barW + '" height="20" rx="4" fill="' + barColor + '"/>');
        }
        parts.push('<text x="394" y="' + (rowY + 22) + '" font-size="12" font-weight="800" fill="' + (gross > 2000000 ? barColor : "var(--ink)") + '">' + (gross === 0 ? "$0" : fmtUsdM(gross)) + "</text>");
        parts.push('<text x="536" y="' + (rowY + 22) + '" text-anchor="end" font-size="11.5" font-weight="700" fill="' + walkColor + '">' + walkPct.toFixed(1) + "%</text>");
        parts.push("</g>");
      });

      parts.push('<line x1="' + barX + '" y1="264" x2="' + (barX + maxBarW) + '" y2="264" stroke="var(--border)" stroke-width="1"/>');
      parts.push('<text x="' + barX + '" y="276" font-size="9.5" fill="var(--muted)">$0</text>');
      parts.push('<text x="' + (barX + Math.round(maxBarW * 0.5)) + '" y="276" text-anchor="middle" font-size="9.5" fill="var(--muted)">' + fmtUsdM(maxGross * 0.5) + "</text>");
      parts.push('<text x="' + (barX + maxBarW) + '" y="276" text-anchor="end" font-size="9.5" fill="var(--muted)">' + fmtUsdM(maxGross) + "</text>");

      busSvg.innerHTML = parts.join("");

      busSvg.querySelectorAll(".home-bus-row").forEach(function (rowEl) {
        var opt = core[Number(rowEl.getAttribute("data-idx"))];
        var tr = opt.v4_transport || {};
        var gross = Number(tr.total_10yr_transport_gross_usd || 0);
        var local = Number(tr.total_10yr_transport_local_usd || 0);
        var state = Math.max(0, gross - local);
        var tip = "<strong>" + esc((OPTION_META[opt.option_id] && OPTION_META[opt.option_id].name) || opt.option_id) + "</strong><br>" +
          "10-Yr Taxpayer Total: <strong>" + (gross === 0 ? "$0" : fmtUsdM(gross)) + "</strong>" +
          (gross > 0 ? " (" + fmtUsdM(local) + " local TTSD + " + fmtUsdM(state) + " state SSF)" : "") + "<br>" +
          "Routes: +" + Number(tr.perm_total_routes_base || 0).toFixed(1) + " permanent" +
          (tr.swing_total_route_years_base ? " + " + tr.swing_total_route_years_base + " shuttle route-yrs" : "") + "<br>" +
          "1-Mile Walk Access: <strong>" + Number(tr.walk_zone_pct_base || 0).toFixed(1) + "%</strong> &middot; Avg trip: " + Number(tr.mean_road_miles_base || 0).toFixed(2) + " mi";
        bindHomeTip(rowEl, tip);
      });
    }

    document.querySelectorAll("#home-map-pills button").forEach(function (btn) {
      btn.addEventListener("click", function () {
        renderHomeMiniMap(btn.getAttribute("data-layer"));
      });
    });
    renderHomeMiniMap("option0");
    renderHomeBusChart();
  }

  /* ================= PAGE 2: OPTIONS & COST SIMULATOR ================= */
  function initOptionsPage() {
    var data = window.TTSD_DATA;
    var PRESETS = CORE_OPTION_IDS.slice();
    var TABLE_SCENS = [
      { id: "v2_Base", label: "Expected Growth (Base)" },
      { id: "v2_Conservative", label: "Slower Homes" },
      { id: "v2_Aggressive", label: "Faster Homes" },
      { id: "v1_Base", label: "No New Homes" },
      { id: "2036-37 Base", label: "2036–37 West Side" }
    ];
    var TRANS_BASES = [
      { id: "local", label: "Net Local 30% (State Grant Pays 70%)" },
      { id: "gross", label: "Full Taxpayer Cost (100%)" },
      { id: "exclude", label: "Ignore Bus Costs (Headline)" }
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
    document.getElementById("try-slow-kt").addEventListener("click", function () {
      applyPreset("Option_0_TTSD_Proposed_B2", 75, "closure");
      showToast("Loaded District Plan with 25% slower Kingston Terrace building");
    });
    document.getElementById("try-lrfp").addEventListener("click", function () {
      applyPreset("Option_0_TTSD_Proposed_B2", 100, "lrfp_main");
      showToast("Loaded District Plan vs. 2024 classroom counts (6,425 seats)");
    });
    document.getElementById("sim-reset-btn").addEventListener("click", function () {
      STATE.lrPacing = "Base";
      applyPreset("Option_0_TTSD_Proposed_B2", 100, "closure", "local");
    });

    var coreOpts = getCoreOptions(data);
    var stressOpts = getStressTestOptions(data);
    var sel = document.getElementById("sim-opt-select");
    sel.innerHTML =
      '<optgroup label="5 Main Scenarios (Overview)">' +
      coreOpts.map(function (o) {
        var lbl = (OPTION_META[o.option_id] && OPTION_META[o.option_id].name) || o.option_label;
        return '<option value="' + esc(o.option_id) + '">' + esc(lbl) + "</option>";
      }).join("") +
      '</optgroup><optgroup label="5 Other Tested Scenarios">' +
      stressOpts.map(function (o) {
        var lbl = (OPTION_META[o.option_id] && OPTION_META[o.option_id].name) || o.option_label;
        return '<option value="' + esc(o.option_id) + '">' + esc(lbl) + "</option>";
      }).join("") +
      "</optgroup>";
    sel.value = STATE.optionId;
    sel.addEventListener("change", function () {
      STATE.optionId = sel.value;
      syncSplit();
      render();
    });

    var presetWrap = document.getElementById("sim-preset-pills");
    presetWrap.innerHTML = PRESETS.map(function (id) {
      var o = data.options.find(function (x) { return x.option_id === id; });
      var lbl = (OPTION_META[id] && OPTION_META[id].name) || o.short_label;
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
      { id: "closure", lbl: "Closure Rule (5,850)" },
      { id: "lrfp_main", lbl: "2024 Rooms (6,425)" },
      { id: "lrfp_portables", lbl: "With Portables (6,825)" }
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

    document.getElementById("sim-lr-btns").innerHTML = [
      { id: "Low", lbl: "Slower Pace" },
      { id: "Base", lbl: "Expected Pace" },
      { id: "High", lbl: "Faster Pace" }
    ].map(function (p) {
      return '<button type="button" class="pill-btn" data-lr="' + p.id + '">' + esc(p.lbl) + "</button>";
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

      var basisTitle = STATE.transBasis === "exclude" ? "Ignoring Buses" : (STATE.transBasis === "gross" ? "100% Full Tax Cost" : "30% Local Share");
      var vBadge = ge100 > 0 || west36Util >= 100 ? "badge badge-err" : (ge95 > 0 || west36Util >= 95 ? "badge badge-warn" : "badge badge-ok");
      var vText = ge100 > 0 ? "Overcrowded (" + ge100 + " school >=100%)" : (ge95 > 0 ? "Tight Capacity (" + ge95 + " school >=95%)" : "Balanced (0 tight schools)");

      var activeTitle = (OPTION_META[opt.option_id] && OPTION_META[opt.option_id].name) || opt.option_label;
      var banner = document.getElementById("sim-verdict-banner");
      banner.className = "card " + (ge100 > 0 ? "card-danger" : (ge95 > 0 ? "" : "card-featured"));
      banner.innerHTML =
        '<div style="display:flex;justify-content:space-between;align-items:center;gap:10px;flex-wrap:wrap;margin-bottom:6px;">' +
        '  <strong style="font-size:15.5px;">' + esc(activeTitle) + "</strong>" +
        '  <span class="' + vBadge + '">' + esc(vText) + "</span>" +
        "</div>" +
        '<p style="margin:0;font-size:14px;">' + esc((OPTION_META[opt.option_id] && OPTION_META[opt.option_id].summary) || opt.description) + " Deer Creek sits at " + dcRow.util.toFixed(1) + "%, Art Rutkin at " + artRow.util.toFixed(1) + "%" +
        (arRow.closed ? " (Alberta Rider closes)" : ", Alberta Rider at " + arRow.util.toFixed(1) + "%") +
        ". <strong>" + vt.walk_zone_pct_base.toFixed(1) + "% of kids can walk &le;1 mi</strong> (+" + vt.perm_total_routes_base.toFixed(2) + " permanent bus routes). Net 10-Yr (" + esc(basisTitle) + "): <strong>" + fmtUsdM(netAfterTrans) + "</strong>.</p>" +
        '<div class="tech-detail">Kids moving (2028–29): ' + opt.reassigned_2028_29.toFixed(0) + " · 2036–37 West Side (" + esc(STATE.lrPacing) + "): " + west36Util.toFixed(1) + "% (" + (west36Headroom >= 0 ? "+" : "") + west36Headroom.toFixed(0) + " seats) · Net incl. $50M Replacement School Risk: " + fmtUsdM(netInclRepl) + ".</div>";

      var distUtil = totalCap > 0 ? (100.0 * totalHc / totalCap) : 0;
      document.getElementById("sim-dist-badge").innerHTML =
        totalHc.toFixed(1) + " / " + totalCap.toLocaleString() + " (" + distUtil.toFixed(1) + '%) · <span class="' + (ge100 > 0 ? "text-err" : (ge95 > 0 ? "text-warn" : "text-ok")) + '">Tight (&ge;95%): ' + ge95 + " | Over (100%+): " + ge100 + "</span>";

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
          bHtml += '<text x="' + (padL + 8) + '" y="' + (y + bh * 0.72).toFixed(1) + '" fill="var(--muted)" font-size="11.5" font-style="italic">Closed / Temporary Swing Only</text>';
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
          showTip(e, "<strong>" + esc(el.getAttribute("data-name")) + "</strong><br>" + el.getAttribute("data-hc") + " of " + el.getAttribute("data-cap") + " seats (<strong>" + el.getAttribute("data-util") + "% full</strong>)");
        });
        el.addEventListener("mouseleave", hideTip);
      });

      var dBus = vt.delta_bus_students_vs_sq;
      document.getElementById("sim-walk-card").innerHTML =
        '<div style="display:flex;justify-content:space-between;align-items:center;margin-bottom:8px;"><h3>Walk Zones &amp; Extra Bus Routes</h3><span class="badge ' + (vt.walk_zone_pct_base < 55 ? "badge-err" : "badge-ok") + '">' + vt.walk_zone_pct_base.toFixed(1) + "% Can Walk</span></div>" +
        '<div class="grid-2" style="gap:8px;font-size:12.5px;">' +
        '  <div class="card-subtle" style="padding:9px;"><div class="text-muted">Avg Trip to School</div><strong class="tabular" style="font-size:1.1rem;">' + vt.mean_road_miles_base.toFixed(2) + ' mi</strong><div class="text-muted" style="font-size:11px;">Walk range ' + vt.walk_zone_pct_high_circ.toFixed(1) + "%–" + vt.walk_zone_pct_low_circ.toFixed(1) + "%</div></div>" +
        '  <div class="card-subtle" style="padding:9px;"><div class="text-muted">Added Bus Riders</div><strong class="tabular ' + (dBus > 100 ? "text-err" : "") + '" style="font-size:1.1rem;">' + (dBus >= 0 ? "+" : "") + dBus.toFixed(1) + '</strong><div class="text-muted" style="font-size:11px;">Total ' + vt.bus_eligible_students_base.toFixed(0) + " riders</div></div>" +
        '  <div class="card-subtle" style="padding:9px;"><div class="text-muted">New Perm. Bus Routes</div><strong class="tabular" style="font-size:1.1rem;">+' + vt.perm_total_routes_base.toFixed(2) + '</strong><div class="text-muted" style="font-size:11px;">' + vt.perm_corridor_delta_routes_base.toFixed(2) + " zone + " + vt.perm_twi_hub_shuttle_routes_base.toFixed(2) + " Dual-Lang</div></div>" +
        '  <div class="card-subtle" style="padding:9px;"><div class="text-muted">Temp. Construction Buses</div><strong class="tabular" style="font-size:1.1rem;">' + (vt.swing_total_route_years_base > 0 ? vt.swing_total_route_years_base + " bus-yrs" : "None") + '</strong><div class="text-muted" style="font-size:11px;">' + (vt.swing_years > 0 ? "2-yr shuttles (Durham " + vt.swing_durham_routes_base + " + BP " + vt.swing_bridgeport_routes_base + ")" : "Zero construction shuttles") + "</div></div>" +
        "</div>";

      document.getElementById("sim-finance-card").innerHTML =
        '<div style="display:flex;justify-content:space-between;align-items:center;margin-bottom:8px;"><h3>10-Year Money Bottom Line (2027–2036)</h3><span class="badge badge-info">' + esc(basisTitle) + "</span></div>" +
        '<div style="display:flex;flex-direction:column;gap:5px;font-size:12.5px;">' +
        '  <div style="display:flex;justify-content:space-between;"><span>True Site &amp; Building Savings (' + fin.closure_operating_years + ' yrs):</span><strong class="tabular">' + fmtUsdM(fin.true_10yr_site_facility_savings) + "</strong></div>" +
        '  <div style="display:flex;justify-content:space-between;"><span>Portables Avoided During Construction:</span><strong class="tabular">' + fmtUsdM(fin.swing_site_portable_bond_avoidance) + "</strong></div>" +
        (fin.reopening_transition_friction_cost > 0 ? '  <div style="display:flex;justify-content:space-between;" class="text-warn"><span>2030 Reopening Cost:</span><strong class="tabular">-' + fmtUsdM(fin.reopening_transition_friction_cost).replace("+$", "$") + "</strong></div>" : "") +
        (fin.bond_2025_stranded_exposure > 0 ? '  <div style="display:flex;justify-content:space-between;" class="text-err"><span>Lost 2025 Bond Spend (Woodward):</span><strong class="tabular">-' + fmtUsdM(fin.bond_2025_stranded_exposure).replace("+$", "$") + "</strong></div>" : "") +
        '  <div style="display:flex;justify-content:space-between;" class="' + (dcRiskTriggered ? "text-err" : "text-muted") + '"><span>Deer Creek Portable Risk (' + dcRow.util.toFixed(1) + '% full):</span><strong class="tabular">' + (dcRiskTriggered ? "-$1.15M" : "$0.00M") + "</strong></div>" +
        '  <div style="display:flex;justify-content:space-between;" class="' + (permTransUsd > 0 ? "text-err" : "text-muted") + '"><span>Permanent New Bus Routes (' + vt.active_operating_years + ' yrs):</span><strong class="tabular">-' + fmtUsdM(permTransUsd).replace("+$", "$") + "</strong></div>" +
        '  <div style="display:flex;justify-content:space-between;" class="' + (swingTransUsd > 0 ? "text-err" : "text-muted") + '"><span>Temp. Construction Shuttles (' + (vt.swing_years > 0 ? "2 yrs" : "0 yrs") + '):</span><strong class="tabular">-' + fmtUsdM(swingTransUsd).replace("+$", "$") + "</strong></div>" +
        '  <div style="border-top:1px solid var(--border);padding-top:6px;display:flex;justify-content:space-between;font-weight:700;font-size:13.5px;"><span>Net 10-Yr Result (' + esc(basisTitle) + '):</span><span class="tabular ' + (netAfterTrans < 0 ? "text-err" : (netAfterTrans > 0 ? "text-ok" : "")) + '">' + fmtUsdM(netAfterTrans) + "</span></div>" +
        '  <div style="display:flex;justify-content:space-between;font-size:12px;"><span>$50M+ Building Kept? (Incl. Repl. Risk):</span><strong class="tabular ' + (fin.replacement_school_capital_risk_if_disposed > 0 ? "text-err" : "text-ok") + '">' + (fin.replacement_school_capital_risk_if_disposed > 0 ? "At Risk (" + fmtUsdM(netInclRepl) + ")" : "Kept (+$50M)") + "</strong></div>" +
        "</div>";

      var meanClass = totalSections > 0 ? (totalHc / totalSections) : 0;
      var lrNameMap = { Low: "Slower", Base: "Expected", High: "Faster" };
      document.getElementById("sim-split-card").innerHTML =
        '<div style="display:flex;justify-content:space-between;align-items:center;margin-bottom:8px;"><h3>Classrooms &amp; 2036–37 Seat Outlook</h3><span class="badge ' + (totalSmall === 0 ? "badge-ok" : "badge-warn") + '">' + totalSmall + " small grades (&lt;38)</span></div>" +
        '<div class="grid-2" style="gap:8px;font-size:12.5px;">' +
        '  <div class="card-subtle" style="padding:9px;"><div class="text-muted">Homerooms &amp; Class Size</div><strong class="tabular" style="font-size:1.1rem;">' + totalSections + " (" + meanClass.toFixed(1) + " avg)</strong></div>" +
        '  <div class="card-subtle" style="padding:9px;"><div class="text-muted">Schools Over Room Cap</div><strong class="tabular ' + (overRooms > 1 ? "text-warn" : "") + '" style="font-size:1.1rem;">' + overRooms + ' of 11</strong></div>' +
        '  <div class="card-subtle" style="padding:9px;"><div class="text-muted">2036–37 West (' + esc(lrNameMap[STATE.lrPacing] || STATE.lrPacing) + ')</div><strong class="tabular" style="font-size:1.1rem;">' + west36Sim.toFixed(0) + " (" + west36Util.toFixed(1) + "%)</strong></div>" +
        '  <div class="card-subtle" style="padding:9px;"><div class="text-muted">2036–37 West Headroom</div><strong class="tabular ' + (west36Headroom < 0 ? "text-err" : "text-ok") + '" style="font-size:1.1rem;">' + (west36Headroom >= 0 ? "+" : "") + west36Headroom.toFixed(0) + " / " + westCap + " seats</strong></div>" +
        "</div>";

      renderScorecard();
    }

    function renderScorecard() {
      var scen = STATE.tableScenario;
      var is2036 = scen === "2036-37 Base";
      document.querySelectorAll("#sim-table-scen-btns button").forEach(function (b) { b.classList.toggle("active", b.getAttribute("data-scen") === scen); });
      var tbLabel = STATE.transBasis === "exclude" ? "10-Yr Net (No Bus)" : (STATE.transBasis === "gross" ? "10-Yr Net (100% Tax)" : "10-Yr Net (30% Local)");
      var head =
        '<thead><tr><th>Policy Choice</th><th class="num">Kids Moving</th><th class="num">Alberta Rider</th><th class="num">Art Rutkin</th><th class="num">Deer Creek</th><th class="num">Tualatin</th><th class="num">Woodward</th><th class="num">Walk &le;1 Mi</th><th class="num">+Bus Routes</th><th class="num">Tight / Over</th><th class="num">' + esc(tbLabel) + "</th></tr></thead>";
      function rowHtml(opt) {
        var vt = opt.v4_transport;
        var u = is2036 ? opt.outlook_2036_base.west_utils : opt.variants[scen].schools_util_pct;
        var ge = is2036 ? (opt.outlook_2036_base.west_ge_95 + " / " + opt.outlook_2036_base.west_ge_100) : (opt.variants[scen].schools_ge_95 + " / " + opt.variants[scen].schools_ge_100);
        var netVal = STATE.transBasis === "exclude" ? opt.finance_10yr.net_10yr_true_savings_ex_replacement : (STATE.transBasis === "gross" ? vt.net_10yr_after_transport_gross_usd : vt.net_10yr_after_transport_local_usd);
        var metaObj = OPTION_META[opt.option_id] || {};
        var shortLbl = metaObj.name || opt.short_label;
        var descTxt = metaObj.shortDesc || opt.option_label;
        var tuaCell = (u && u.Tualatin != null) ? '<span class="' + utilBadgeClass(u.Tualatin) + '">' + u.Tualatin.toFixed(1) + "%</span>" : '<span class="text-muted">&mdash;</span>';
        return (
          '<tr class="clickable-row ' + (opt.option_id === STATE.optionId ? "row-selected" : "") + '" data-opt-id="' + esc(opt.option_id) + '">' +
          "<td><strong>" + esc(shortLbl) + '</strong><div class="text-muted" style="font-size:12px;margin-top:2px;line-height:1.35;">' + esc(descTxt) + "</div></td>" +
          '<td class="num">' + opt.reassigned_2028_29.toFixed(0) + "</td>" +
          '<td class="num">' + (opt.sim.ar_closes ? '<span class="text-muted">Closed</span>' : u["Alberta Rider"].toFixed(1) + "%") + "</td>" +
          '<td class="num"><span class="' + utilBadgeClass(u["Art Rutkin"]) + '">' + u["Art Rutkin"].toFixed(1) + "%</span></td>" +
          '<td class="num"><span class="' + utilBadgeClass(u["Deer Creek"]) + '">' + u["Deer Creek"].toFixed(1) + "%</span></td>" +
          '<td class="num">' + tuaCell + "</td>" +
          '<td class="num">' + (opt.sim.mw_closes ? '<span class="text-muted">Closed</span>' : u["Mary Woodward"].toFixed(1) + "%") + "</td>" +
          '<td class="num">' + vt.walk_zone_pct_base.toFixed(1) + "%</td>" +
          '<td class="num">' + vt.perm_total_routes_base.toFixed(1) + "</td>" +
          '<td class="num">' + ge + "</td>" +
          '<td class="num"><strong class="' + (netVal < 0 ? "text-err" : (netVal > 0 ? "text-ok" : "")) + '">' + fmtUsdM(netVal) + "</strong></td>" +
          "</tr>"
        );
      }
      var tbl = document.getElementById("sim-scorecard-table");
      tbl.innerHTML = head + "<tbody>" + coreOpts.map(rowHtml).join("") + "</tbody>";
      var otherTbl = document.getElementById("sim-other-table");
      if (otherTbl) otherTbl.innerHTML = head + "<tbody>" + stressOpts.map(rowHtml).join("") + "</tbody>";
      [tbl, otherTbl].forEach(function (tEl) {
        if (!tEl) return;
        tEl.querySelectorAll("tbody tr[data-opt-id]").forEach(function (tr) {
          tr.addEventListener("click", function () {
            STATE.optionId = tr.getAttribute("data-opt-id");
            document.getElementById("sim-opt-select").value = STATE.optionId;
            syncSplit();
            render();
            var labEl = document.getElementById("live-lab");
            if (labEl && labEl.scrollIntoView) labEl.scrollIntoView({ behavior: "smooth", block: "start" });
          });
        });
      });
    }

    render();
  }

  /* ================= PAGE 3: MAP & LIVE STREET LOOKUP ================= */
  function initMapPage() {
    var data = window.TTSD_DATA;
    var METRICS = [
      { key: "util_2026_27_pct", label: "How Full Schools Are Today (%)", fmt: function (v) { return v.toFixed(1) + "%"; }, tone: "risk" },
      { key: "incremental_k5_2027_31", label: "Extra Kids From New Homes (by 2031)", fmt: function (v) { return (v >= 0 ? "+" : "") + Math.round(v).toLocaleString(); }, tone: "risk" },
      { key: "acs_65_plus_pct", label: "Households Age 65 or Older (%)", fmt: function (v) { return v.toFixed(1) + "%"; }, tone: "warn" },
      { key: "acs_kids_lt18_pct", label: "Households With Kids Under 18 (%)", fmt: function (v) { return v.toFixed(1) + "%"; }, tone: "good" },
      { key: "sfr_1990_2009_pct", label: "Homes Built in 1990–2009 (%)", fmt: function (v) { return v.toFixed(1) + "%"; }, tone: "warn" },
      { key: "sfr_resale_5yr_pct", label: "Homes Sold in Last 5 Years (%)", fmt: function (v) { return v.toFixed(1) + "%"; }, tone: "blue" },
      { key: "sale_price_2022_25", label: "Typical Home Sale Price (2022–25)", fmt: function (v) { return "$" + Math.round(v / 1000) + "k"; }, tone: "blue" }
    ];
    var STATE = {
      layer: "option0",
      metric: "util_2026_27_pct",
      selectedSchool: "Alberta Rider",
      selectedShift: 4,
      selectedOpt1Area: "A",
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

      var opt1Obj = data.options.find(function (o) { return o.option_id === "Option_1_North_of_Beef_Bend"; }) || data.options.find(function (o) { return o.option_id === "Option_1_Keep_AR_West_Redraw"; });
      var opt2Obj = data.options.find(function (o) { return o.option_id === "Option_2_Mothball_Swing_Reopen"; });
      var opt5aObj = data.options.find(function (o) { return o.option_id === "Option_5A_Trigger_West_Redraw"; });
      var opt1Util = opt1Obj && opt1Obj.variants && opt1Obj.variants.v2_Base ? opt1Obj.variants.v2_Base.schools_util_pct : null;
      var opt2Util = opt2Obj && opt2Obj.variants && opt2Obj.variants.v2_Base ? opt2Obj.variants.v2_Base.schools_util_pct : null;
      var isOpt1Map = STATE.layer === "option1" || STATE.layer === "option5a";
      var OPT2_SHIFTS = [1, 2, 7, 8, 9];
      var nbMeta = data.option1_nb_meta || { bx_a: 300.2, by_a: 250.4, bx_b: 403.5, by_b: 309.5, streets_a: 49, homes_a: 618, streets_b: 41, homes_b: 458, walk_homes_a: 320, mean_mi_a_ar: 1.02, moved_a_svg_path: "", moved_b_svg_path: "" };
      var OPT1_AREAS = {
        A: {
          key: "A",
          title: "Area A: North of Beef Bend → Alberta Rider",
          from: "Deer Creek",
          to: "Alberta Rider",
          streets: nbMeta.streets_a,
          homes: nbMeta.homes_a,
          bx: nbMeta.bx_a,
          by: nbMeta.by_a,
          color: "#1a73e8",
          where: "All neighborhoods strictly north of SW Beef Bend Rd (leaving Deer Creek ES, SW 130th Ter, and all 1,577 Kingston Terrace homes in Deer Creek).",
          sample: "SW Peachtree Dr, SW Colyer Way, SW Willow Top Ln, SW Barrington Ter"
        },
        B: {
          key: "B",
          title: "Area B: Tualatin East of Hwy 99W → Tualatin ES",
          from: "Deer Creek",
          to: "Tualatin",
          streets: nbMeta.streets_b,
          homes: nbMeta.homes_b,
          bx: nbMeta.bx_b,
          by: nbMeta.by_b,
          color: "#0f766e",
          where: "The Tualatin city-limits neighborhood east of Hwy 99W (already routed to Tualatin ES in TTSD’s proposal)—lifts under-capacity Tualatin ES (55.8% → 75.5%) with zero walk zones lost.",
          sample: "SW 111th Ave, SW 110th Ave, SW Kiowa St, SW Hazelbrook Rd, SW Pueblo St"
        }
      };

      var SHIFT_UI = {
        1: { idx: 1, shortLbl: "Metzger → C.F. Tigard" },
        2: { idx: 2, shortLbl: "C.F. Tigard → Woodward" },
        3: { idx: 3, shortLbl: "AR → Art Rutkin" },
        4: { idx: 4, shortLbl: "AR → Deer Creek" },
        6: { idx: 5, shortLbl: "Deer Creek → Tualatin" },
        7: { idx: 6, shortLbl: "Bridgeport → Tualatin" },
        8: { idx: 7, shortLbl: "Bridgeport → Byrom" },
        9: { idx: 8, shortLbl: "Tualatin → Byrom" }
      };

      var viewTitle = document.getElementById("map-view-title");
      var viewDesc = document.getElementById("map-view-desc");
      if (viewTitle && viewDesc) {
        if (STATE.layer === "option0") {
          viewTitle.textContent = "Option 0 - District Proposal: 8 Moved Neighborhoods";
          viewDesc.textContent = "Colored areas (1–8) show neighborhoods moved in 2028–29. Solid dots = schools; dashed circles = 1-mile walk zones. Click any colored zone or badge to inspect.";
        } else if (STATE.layer === "option1") {
          viewTitle.textContent = "Option 1 - Recommendation: North of Beef Bend + Tualatin East of 99W";
          viewDesc.textContent = "Dashed gray = today’s borders. Solid green = Option 1 borders. Area A (blue) moves homes north of Beef Bend to AR; Area B (teal) moves Tualatin homes east of Hwy 99W to Tualatin ES.";
        } else if (STATE.layer === "option2") {
          viewTitle.textContent = "Option 2 - 2-Yr Construction Swing: Reopen AR (2030–31) + East Hubs";
          viewDesc.textContent = "In 2028–30 AR hosts Durham & Bridgeport construction. Starting 2030–31, AR reopens while East-Side Dual-Language shifts (Metzger, C.F. Tigard, Bridgeport & Tualatin) stay active.";
        } else if (STATE.layer === "option5a") {
          viewTitle.textContent = "Option 5A - Pause & Verify: Hold Today → Trigger Option 1 in 2029–30";
          viewDesc.textContent = "Holds Do Nothing lines in 2028–29 while verifying the 3,953 model & 2026–28 home builds, then applies the exact Option 1 borders (Area A + Area B green lines) shown here.";
        } else {
          viewTitle.textContent = "Do Nothing (2026–27 Lines): " + mDef.label;
          viewDesc.textContent = "Today’s 11 attendance boundaries unchanged (0 moved neighborhoods). Darker shading shows " + mDef.label.toLowerCase() + " (from " + mDef.fmt(minV) + " to " + mDef.fmt(maxV) + "). Click any school to inspect details.";
        }
      }

      var svg = document.getElementById("map-svg");
      var html = '<rect x="0" y="0" width="760" height="520" fill="var(--map-bg)" />';

      if (isOpt1Map) {
        var nbBnds = data.option1_nb_boundaries || data.option1_boundaries;
        var curDc = data.schools.find(function (x) { return x.name === "Deer Creek"; });
        var curAr = data.schools.find(function (x) { return x.name === "Alberta Rider"; });
        var curTu = data.schools.find(function (x) { return x.name === "Tualatin"; });
        nbBnds.forEach(function (b) {
          var isSel = b.name === STATE.selectedSchool;
          html += '<path class="map-zone" data-school="' + esc(b.name) + '" d="' + esc(b.svg_path) + '" fill="var(--surface)" fill-rule="evenodd" stroke="' + (isSel ? "var(--ink)" : "#94a3b8") + '" stroke-width="' + (isSel ? "3" : "1.1") + '" style="cursor:pointer;" />';
        });
        if (nbMeta.moved_a_svg_path) {
          html += '<path class="map-opt1-area" data-area="A" d="' + esc(nbMeta.moved_a_svg_path) + '" fill="#1a73e8" fill-opacity="' + (STATE.selectedOpt1Area === "A" ? "0.50" : "0.32") + '" fill-rule="evenodd" stroke="#1a73e8" stroke-width="1.8" style="cursor:pointer;" />';
        }
        if (nbMeta.moved_b_svg_path) {
          html += '<path class="map-opt1-area" data-area="B" d="' + esc(nbMeta.moved_b_svg_path) + '" fill="#0f766e" fill-opacity="' + (STATE.selectedOpt1Area === "B" ? "0.50" : "0.32") + '" fill-rule="evenodd" stroke="#0f766e" stroke-width="1.8" style="cursor:pointer;" />';
        }
        [curAr, curDc, curTu].forEach(function (cs) {
          if (cs) html += '<path d="' + esc(cs.map.svg_path) + '" fill="none" stroke="#64748b" stroke-width="1.7" stroke-dasharray="5 3" style="pointer-events:none;" />';
        });
        nbBnds.forEach(function (b) {
          if (b.boundary_modified) {
            html += '<path d="' + esc(b.svg_path) + '" fill="none" stroke="#137333" stroke-width="2.6" style="pointer-events:none;" />';
          }
        });
      } else {
        data.schools.forEach(function (s) {
          var isSel = s.name === STATE.selectedSchool;
          var fill = STATE.layer === "current" ? fillColor(Number(s.metrics[mDef.key] || 0), minV, maxV, mDef.tone) : "var(--surface)";
          html += '<path class="map-zone" data-school="' + esc(s.name) + '" d="' + esc(s.map.svg_path) + '" fill="' + fill + '" fill-rule="evenodd" stroke="' + (isSel ? "var(--ink)" : "#64748b") + '" stroke-width="' + (isSel ? "3" : "1.2") + '" style="cursor:pointer;" />';
        });
      }

      if (STATE.layer === "option0" || STATE.layer === "option2") {
        data.shifts.forEach(function (sh) {
          if (STATE.layer === "option2" && OPT2_SHIFTS.indexOf(sh.shift_num) === -1) return;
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

      if (STATE.layer === "option0" || STATE.layer === "option2") {
        var SH_OFF = { 1: { dx: 24, dy: -16 }, 2: { dx: 18, dy: 6 }, 4: { dx: 24, dy: 24 }, 7: { dx: -22, dy: -18 } };
        data.shifts.forEach(function (sh) {
          if (STATE.layer === "option2" && OPT2_SHIFTS.indexOf(sh.shift_num) === -1) return;
          var so = SH_OFF[sh.shift_num] || { dx: 0, dy: 0 };
          var bx = sh.label_x + so.dx, by = sh.label_y + so.dy;
          var sui = SHIFT_UI[sh.shift_num] || { idx: sh.shift_num };
          html += '<g class="map-shift-poly" data-shift="' + sh.shift_num + '" style="cursor:pointer;"><circle cx="' + bx + '" cy="' + by + '" r="8.5" fill="' + esc(sh.color) + '" stroke="#ffffff" stroke-width="1.5" />' +
            '<text x="' + bx + '" y="' + (by + 3.2) + '" text-anchor="middle" fill="#ffffff" font-size="9.5" font-weight="800">' + sui.idx + "</text></g>";
        });
      } else if (isOpt1Map) {
        ["A", "B"].forEach(function (ak) {
          var ar = OPT1_AREAS[ak], isSelA = STATE.selectedOpt1Area === ak;
          html += '<g class="map-opt1-area" data-area="' + ak + '" style="cursor:pointer;"><circle cx="' + ar.bx + '" cy="' + ar.by + '" r="' + (isSelA ? "10" : "8.5") + '" fill="' + ar.color + '" stroke="#ffffff" stroke-width="1.8" />' +
            '<text x="' + ar.bx + '" y="' + (ar.by + 3.5) + '" text-anchor="middle" fill="#ffffff" font-size="10" font-weight="800">' + ak + "</text></g>";
        });
      }

      var OFF = { "Alberta Rider": { dx: 2, dy: -12 }, "Deer Creek": { dx: -14, dy: 8 }, "Bridgeport": { dx: 12, dy: 8 }, "Metzger": { dx: -14, dy: 12 }, "Mary Woodward": { dx: -16, dy: -6 } };
      data.schools.forEach(function (s) {
        var off = OFF[s.name] || { dx: 0, dy: 0 };
        var lx = s.map.label_x + off.dx, ly = s.map.label_y + off.dy;
        var isSel = s.name === STATE.selectedSchool;
        var subTxt = STATE.layer === "current"
          ? mDef.fmt(Number(s.metrics[mDef.key] || 0))
          : (isOpt1Map && opt1Util && opt1Util[s.name] != null
              ? (opt1Util[s.name].toFixed(1) + "% ('31)")
              : (STATE.layer === "option2" && opt2Util && opt2Util[s.name] != null
                  ? (s.name === "Alberta Rider" ? ("Reopens " + opt2Util[s.name].toFixed(1) + "%") : ((s.name === "Metzger" || s.name === "Bridgeport") ? ("Dual-Lang " + opt2Util[s.name].toFixed(1) + "%") : (opt2Util[s.name].toFixed(1) + "% ('31)")))
                  : (STATE.layer === "option0" && (s.name === "Alberta Rider" || s.name === "Metzger" || s.name === "Bridgeport")
                      ? (s.name === "Alberta Rider" ? "Closes (Plan)" : "Dual-Lang Only")
                      : (s.metrics.util_2026_27_pct + "% full"))));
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

      var legTitle = STATE.layer === "current"
        ? mDef.label
        : (STATE.layer === "option0"
            ? "Option 0 - District Proposal (Zones 1–8)"
            : (STATE.layer === "option2"
                ? "Option 2 - 2-Yr Swing + Reopen AR"
                : (STATE.layer === "option5a" ? "Option 5A - Pause → Option 1" : "Option 1 - Recommendation")));
      var legSub = STATE.layer === "current"
        ? ("Low " + mDef.fmt(minV) + " · High " + mDef.fmt(maxV))
        : (isOpt1Map
            ? "Dashed gray = Old · Solid green = New line"
            : (STATE.layer === "option2"
                ? "AR hosts construction '28–'30, then reopens"
                : (STATE.showWalkCircles ? "Dots = Schools · Dashed circles = 1-mile walk" : "Dots = Schools · Colored zones 1–8 = Moved")));
      var legSub2 = isOpt1Map
        ? "Blue A = N of Beef Bend → AR · Teal B = E of 99W → Tualatin"
        : (STATE.layer === "option2" ? "Colored zones = East Dual-Language hub shifts" : "Click any school dot or colored zone 1–8 to inspect");
      html += '<g transform="translate(14, 444)"><rect x="0" y="0" width="292" height="62" rx="8" fill="var(--card-bg)" stroke="var(--border)" />' +
        '<text x="11" y="21" fill="var(--ink)" font-size="11" font-weight="700">' + esc(legTitle) + "</text>" +
        '<text x="11" y="38" fill="var(--muted)" font-size="10.5">' + esc(legSub) + "</text>" +
        '<text x="11" y="53" fill="var(--muted)" font-size="10">' + esc(legSub2) + "</text></g>";

      svg.innerHTML = html;
      svg.querySelectorAll(".map-zone").forEach(function (el) {
        var sName = el.getAttribute("data-school");
        var s = data.schools.find(function (x) { return x.name === sName; });
        el.addEventListener("click", function () { STATE.selectedSchool = sName; renderMap(); });
        el.addEventListener("mousemove", function (e) {
          var extra = "";
          if (isOpt1Map && opt1Util && opt1Util[s.name] != null) extra = "<br>" + (STATE.layer === "option5a" ? "Option 5A" : "Option 1") + " in 2031–32: <strong>" + opt1Util[s.name].toFixed(1) + "% full</strong>";
          else if (STATE.layer === "option2" && opt2Util && opt2Util[s.name] != null) extra = "<br>Option 2 in 2031–32: <strong>" + opt2Util[s.name].toFixed(1) + "% full</strong>";
          else extra = "<br>" + esc(mDef.label) + ": " + esc(mDef.fmt(Number(s.metrics[mDef.key] || 0)));
          showTip(e, "<strong>" + esc(s.name) + " Elementary</strong><br>Today: " + s.prelim_2026_27 + " of " + s.capacities.closure + " seats (" + s.metrics.util_2026_27_pct + "% full)" + extra);
        });
        el.addEventListener("mouseleave", hideTip);
      });
      svg.querySelectorAll(".map-shift-poly").forEach(function (el) {
        var snum = parseInt(el.getAttribute("data-shift"), 10);
        var sh = data.shifts.find(function (x) { return x.shift_num === snum; });
        el.addEventListener("click", function (e) { e.stopPropagation(); STATE.selectedShift = snum; renderMap(); });
        el.addEventListener("mousemove", function (e) {
          var sui = SHIFT_UI[sh.shift_num] || { idx: sh.shift_num };
          showTip(e, "<strong>Zone " + sui.idx + ": " + esc(sh.sending_school) + " &rarr; " + esc(sh.receiving_school) + "</strong><br>" + sh.n_res_parcels.toLocaleString() + " homes · Trip: " + sh.mean_current_road_mi.toFixed(2) + " &rarr; " + sh.mean_option0_road_mi.toFixed(2) + " mi");
        });
        el.addEventListener("mouseleave", hideTip);
      });
      svg.querySelectorAll(".map-opt1-area").forEach(function (el) {
        var ak = el.getAttribute("data-area"), ar = OPT1_AREAS[ak];
        el.addEventListener("click", function (e) { e.stopPropagation(); STATE.selectedOpt1Area = ak; renderMap(); });
        el.addEventListener("mousemove", function (e) {
          showTip(e, "<strong>" + esc(ar.title) + "</strong><br>" + ar.streets + " streets · " + ar.homes + " homes<br>Click to inspect");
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
      var o1Wz = (data.options.find(function (o) { return o.option_id === "Option_1_North_of_Beef_Bend"; }) || data.options.find(function (o) { return o.option_id === "Option_1_Keep_AR_West_Redraw"; })).v4_transport.schools_walkzone[s.name];
      var o2Wz = data.options.find(function (o) { return o.option_id === "Option_2_Mothball_Swing_Reopen"; }).v4_transport.schools_walkzone[s.name];

      var activeWz = STATE.layer === "option0" ? o0Wz : (STATE.layer === "option2" ? o2Wz : (STATE.layer === "current" ? sqWz : o1Wz));
      var viewShort = STATE.layer === "current" ? "Do Nothing" : (STATE.layer === "option0" ? "Option 0" : (STATE.layer === "option2" ? "Option 2" : (STATE.layer === "option5a" ? "Option 5A" : "Option 1")));

      var statusNote = "";
      if (STATE.layer === "option2") {
        if (s.name === "Alberta Rider") {
          statusNote = "Option 2 hosts Durham (2028–29) and Bridgeport (2029–30) construction here for 2 years, then reopens Alberta Rider in 2030–31 at 77.6% full.";
        } else if (o2Wz.status === "twi_only_districtwide") {
          statusNote = "Option 2 keeps TTSD’s East-Side Dual-Language-only hub switch at " + s.name + "—cutting walkability from " + sqWz.walk_pct.toFixed(1) + "% to " + o2Wz.walk_pct.toFixed(1) + "%.";
        } else {
          statusNote = "Under Option 2, 1-mile walk access sits at " + o2Wz.walk_pct.toFixed(1) + "% in 2031–32 once Alberta Rider reopens (vs. " + sqWz.walk_pct.toFixed(1) + "% today).";
        }
      } else if (STATE.layer === "current") {
        statusNote = "Under Do Nothing (2026–27 lines), " + sqWz.walk_pct.toFixed(1) + "% of students live within 1 mile today (" + sqWz.mean_mi.toFixed(2) + " mi avg trip). Nearby home builds add +" + Math.round(m.incremental_k5_2027_31).toLocaleString() + " students by 2031–32.";
      } else if (o0Wz.status === "closed") {
        statusNote = "Option 0 closes this " + cap.year_built + " building—shifting its " + sqWz.walk_pct.toFixed(1) + "% walkable zone onto longer trips. " + (STATE.layer === "option5a" ? "Option 5A holds 2028–29 and keeps it open at " : "Option 1 keeps it open with ") + o1Wz.walk_pct.toFixed(1) + "% walking.";
      } else if (o0Wz.status === "twi_only_districtwide") {
        statusNote = "Option 0 turns " + s.name + " into a Dual-Language-only campus, cutting walkability from " + sqWz.walk_pct.toFixed(1) + "% to " + o0Wz.walk_pct.toFixed(1) + "%. Option 1 / 5A keeps neighborhood walk access intact (" + o1Wz.walk_pct.toFixed(1) + "%).";
      } else if (s.name === "Deer Creek") {
        statusNote = "Currently " + m.util_2026_27_pct + "% full, with nearby subdivisions adding +" + Math.round(m.incremental_k5_2027_31).toLocaleString() + " students by 2031–32. Option 1 & Option 5A keep Deer Creek at 56.6% in 2031–32 (76.3% in 2036–37) vs. 102.7% under Option 0.";
      } else if (o0Wz.walk_pct < sqWz.walk_pct - 5) {
        statusNote = "Option 0 cuts 1-mile walk access here from " + sqWz.walk_pct.toFixed(1) + "% to " + o0Wz.walk_pct.toFixed(1) + "% (avg trip " + sqWz.mean_mi.toFixed(2) + " &rarr; " + o0Wz.mean_mi.toFixed(2) + " mi). Option 1 / 5A holds it at " + o1Wz.walk_pct.toFixed(1) + "%.";
      } else {
        statusNote = "Walkable share sits at " + sqWz.walk_pct.toFixed(1) + "% today vs. " + o0Wz.walk_pct.toFixed(1) + "% under Option 0 and " + o1Wz.walk_pct.toFixed(1) + "% in Option 1 / 5A.";
      }

      var newHomeNote = Number(m.incremental_k5_2027_31) >= 1
        ? (Math.round(m.v2_base_2031_32).toLocaleString() + " students (+" + Math.round(m.incremental_k5_2027_31).toLocaleString() + " new homes)")
        : (Math.round(m.v2_base_2031_32).toLocaleString() + " students (steady)");

      var walkBoxVal = STATE.layer === "current"
        ? (sqWz.walk_pct.toFixed(1) + "% (" + sqWz.mean_mi.toFixed(2) + " mi)")
        : (sqWz.walk_pct.toFixed(1) + "% &rarr; " + (activeWz.status === "closed" ? "Closed" : activeWz.walk_pct.toFixed(1) + "%"));

      document.getElementById("map-school-profile").innerHTML =
        '<div style="display:flex;justify-content:space-between;align-items:flex-start;gap:10px;margin-bottom:8px;">' +
        '  <div><h3 style="margin:0;font-size:1.12rem;">Selected School: ' + esc(s.name) + '</h3><div class="text-muted" style="font-size:12px;">Built ' + cap.year_built + " · " + (s.west_side ? "West Side" : "Central / East") + "</div></div>" +
        '  <span class="' + utilBadgeClass(m.util_2026_27_pct) + '">' + m.util_2026_27_pct + "% Full Today</span>" +
        "</div>" +
        '<p style="font-size:13px;margin:0 0 10px;color:var(--ink-2);">' + statusNote + "</p>" +
        '<div class="grid-2" style="gap:8px;font-size:12.5px;">' +
        '  <div class="card-subtle" style="padding:9px;"><div class="text-muted">Students vs. Room Today</div><strong class="tabular">' + s.prelim_2026_27.toLocaleString() + " / " + cap.closure.toLocaleString() + " seats</strong></div>" +
        '  <div class="card-subtle" style="padding:9px;"><div class="text-muted">2031–32 Projection</div><strong class="tabular">' + newHomeNote + "</strong></div>" +
        '  <div class="card-subtle" style="padding:9px;"><div class="text-muted">Walk &le;1 Mi (Today &rarr; ' + esc(viewShort) + ')</div><strong class="tabular">' + walkBoxVal + "</strong></div>" +
        '  <div class="card-subtle" style="padding:9px;"><div class="text-muted">Age 65+ / Kids &lt;18</div><strong class="tabular">' + m.acs_65_plus_pct + "% / " + m.acs_kids_lt18_pct + "%</strong></div>" +
        "</div>";
    }

    function renderShiftCard() {
      if (STATE.layer === "current") {
        var sqRec = data.options.find(function (o) { return o.option_id === "Status_Quo_Baseline"; });
        var sqUt = sqRec ? sqRec.variants.v2_Base.schools_util_pct : { "Alberta Rider": 51.1, "Deer Creek": 93.3, Tualatin: 55.8, Bridgeport: 99.7 };
        document.getElementById("map-shift-card").innerHTML =
          '<div style="display:flex;justify-content:space-between;align-items:center;gap:8px;flex-wrap:wrap;margin-bottom:6px;">' +
          '  <h3 style="margin:0;font-size:1.05rem;">Do Nothing: Current 2026–27 Lines Unchanged</h3>' +
          '  <span class="badge badge-neutral">0 families move</span>' +
          "</div>" +
          '<div class="grid-2" style="gap:8px;font-size:12.5px;margin-bottom:10px;">' +
          '  <div class="card-subtle" style="padding:8px;"><div class="text-muted">2028–29 Moves</div><strong class="tabular">0 students (0 streets)</strong></div>' +
          '  <div class="card-subtle" style="padding:8px;"><div class="text-muted">Walk &le;1 Mi / Busing</div><strong class="tabular">66.1% walk · +0.0 routes</strong></div>' +
          '  <div class="card-subtle" style="padding:8px;"><div class="text-muted">2031–32 Balance</div><strong class="tabular">AR ' + sqUt["Alberta Rider"].toFixed(1) + "% · DC " + sqUt["Deer Creek"].toFixed(1) + "% · Tua " + sqUt.Tualatin.toFixed(1) + "%</strong></div>" +
          '  <div class="card-subtle" style="padding:8px;"><div class="text-muted">10-Yr Net Impact</div><strong class="tabular">$0.00M (baseline)</strong></div>' +
          "</div>" +
          '<p style="font-size:12.5px;margin:0;color:var(--ink-2);"><strong>Tradeoff:</strong> Leaves every family at today’s school, but lets Alberta Rider slip to <strong>51.1%</strong> while new homes push Deer Creek to <strong>93.3%</strong> in 2031–32 (and <strong>113.3%</strong> by 2036–37). Use the metric selector above to inspect neighborhood demographics.</p>';
        return;
      }

      if (STATE.layer === "option1" || STATE.layer === "option5a") {
        var nbMetaC = data.option1_nb_meta || { streets_a: 49, homes_a: 618, walk_homes_a: 320, mean_mi_a_ar: 1.02, mean_mi_a_dc: 0.76, streets_b: 41, homes_b: 458, walk_homes_b: 0, mean_mi_b_tu: 1.91, mean_mi_b_dc: 1.79 };
        var is5a = STATE.layer === "option5a";
        var opt1Rec = data.options.find(function (o) { return o.option_id === (is5a ? "Option_5A_Trigger_West_Redraw" : "Option_1_North_of_Beef_Bend"); });
        var o1Ut = opt1Rec ? opt1Rec.variants.v2_Base.schools_util_pct : { "Alberta Rider": 66.0, "Deer Creek": 56.6, Tualatin: 75.5 };
        var o1Ut36 = opt1Rec ? opt1Rec.outlook_2036_base.west_utils : { "Alberta Rider": 67.2, "Deer Creek": 76.3 };
        var INFO = {
          A: {
            title: "Area A: North of Beef Bend → Alberta Rider",
            badge: "~75 kids move",
            stat1Lbl: "Homes in Area A",
            stat1Val: nbMetaC.streets_a + " streets · " + nbMetaC.homes_a.toLocaleString() + " homes",
            stat2Lbl: "Walk <=1 Mi to AR",
            stat2Val: nbMetaC.walk_homes_a.toLocaleString() + " homes (" + nbMetaC.mean_mi_a_ar.toFixed(2) + " mi avg)",
            why: "Follows SW Beef Bend Rd cleanly so nobody crosses it south-to-north. SW 130th Ter (0.15 mi), Deer Creek ES, and all 1,577 Kingston Terrace homes stay in Deer Creek.",
            sample: "SW Peachtree Dr, SW Colyer Way, SW Willow Top Ln, SW Barrington Ter"
          },
          B: {
            title: "Area B: Tualatin East of Hwy 99W → Tualatin ES",
            badge: "~118 K–5 (77 K–3)",
            stat1Lbl: "Homes in Area B",
            stat1Val: nbMetaC.streets_b + " streets · " + nbMetaC.homes_b.toLocaleString() + " homes",
            stat2Lbl: "Walk-Zone Impact",
            stat2Val: "0 walk zones lost (" + nbMetaC.mean_mi_b_dc.toFixed(2) + " → " + nbMetaC.mean_mi_b_tu.toFixed(2) + " mi)",
            why: "Uses the same Tualatin city-limits boundary east of Hwy 99W already drawn in TTSD’s proposal—lifting half-full Tualatin ES (55.8% → 75.5%) with zero walk zones lost (moving middle school from Twality to Hazelbrook while keeping Tualatin HS).",
            sample: "SW 111th Ave, SW 110th Ave, SW Kiowa St, SW Hazelbrook Rd, SW Pueblo St"
          }
        };
        var curA = INFO[STATE.selectedOpt1Area] || INFO.A;
        document.getElementById("map-shift-card").innerHTML =
          '<div style="display:flex;justify-content:space-between;align-items:center;gap:8px;flex-wrap:wrap;margin-bottom:6px;">' +
          '  <h3 style="margin:0;font-size:1.05rem;">' + esc(curA.title) + "</h3>" +
          '  <span class="badge badge-ok">' + (is5a ? "0 in 2028–29 · ~192 when triggered" : "~192 students total (A + B)") + "</span>" +
          "</div>" +
          (is5a ? '<div style="font-size:12px;color:var(--blue-ink);background:var(--blue-tint);padding:7px 10px;border-radius:6px;margin-bottom:8px;"><strong>Timing:</strong> Holds <em>Do Nothing</em> lines in 2028–29 until TTSD releases the 3,953 model &amp; checks 2026–28 builds, then activates these exact Option 1 borders in 2029–30.</div>' : "") +
          '<div style="font-size:12px;color:var(--muted);margin-bottom:6px;">Pick a boundary move (dashed gray = old · solid green = new):</div>' +
          '<div style="display:flex;gap:6px;flex-wrap:wrap;margin-bottom:10px;">' +
          '  <button type="button" class="pill-btn map-pick-opt1' + (STATE.selectedOpt1Area === "A" ? " active" : "") + '" data-area="A">Area A: Beef Bend → AR (~75)</button>' +
          '  <button type="button" class="pill-btn map-pick-opt1' + (STATE.selectedOpt1Area === "B" ? " active" : "") + '" data-area="B">Area B: Tualatin E. of 99W → Tualatin (~118)</button>' +
          "</div>" +
          '<div class="grid-2" style="gap:8px;font-size:12.5px;margin-bottom:10px;">' +
          '  <div class="card-subtle" style="padding:8px;"><div class="text-muted">' + esc(curA.stat1Lbl) + '</div><strong class="tabular">' + esc(curA.stat1Val) + "</strong></div>" +
          '  <div class="card-subtle" style="padding:8px;"><div class="text-muted">' + esc(curA.stat2Lbl) + '</div><strong class="tabular">' + esc(curA.stat2Val) + "</strong></div>" +
          '  <div class="card-subtle" style="padding:8px;"><div class="text-muted">2031–32 Balance</div><strong class="tabular">AR ' + o1Ut["Alberta Rider"].toFixed(1) + "% · DC " + o1Ut["Deer Creek"].toFixed(1) + "% · Tua " + o1Ut.Tualatin.toFixed(1) + "%</strong></div>" +
          '  <div class="card-subtle" style="padding:8px;"><div class="text-muted">2036–37 Base (AR / DC)</div><strong class="tabular">' + o1Ut36["Alberta Rider"].toFixed(1) + "% / " + o1Ut36["Deer Creek"].toFixed(1) + "% full</strong></div>" +
          "</div>" +
          '<p style="font-size:12.5px;margin:0 0 10px;color:var(--ink-2);"><strong>Why it fits:</strong> ' + esc(curA.why) + "<br><strong>Sample streets:</strong> " + esc(curA.sample) + ".</p>" +
          '<button type="button" class="btn btn-sm" id="map-opt1-filter-btn">Filter Street Lookup to Option 1 Changes (90 Streets) &darr;</button>';
        document.querySelectorAll(".map-pick-opt1").forEach(function (b) {
          b.addEventListener("click", function () { STATE.selectedOpt1Area = b.getAttribute("data-area"); renderMap(); });
        });
        var opt1Btn = document.getElementById("map-opt1-filter-btn");
        if (opt1Btn) {
          opt1Btn.addEventListener("click", function () {
            STATE.streetFilter = "opt1_changed";
            document.querySelectorAll("#map-street-filter-pills button").forEach(function (x) { x.classList.toggle("active", x.getAttribute("data-sf") === "opt1_changed"); });
            renderStreetLookup();
            var stEl = document.getElementById("street-lookup");
            if (stEl) stEl.scrollIntoView({ behavior: "smooth", block: "start" });
          });
        }
        return;
      }

      var SHIFT_LBL = {
        1: { idx: 1, lbl: "1. Metzger → C.F. Tigard" },
        2: { idx: 2, lbl: "2. C.F. Tigard → Woodward" },
        3: { idx: 3, lbl: "3. AR → Art Rutkin" },
        4: { idx: 4, lbl: "4. AR → Deer Creek" },
        6: { idx: 5, lbl: "5. Deer Creek → Tualatin" },
        7: { idx: 6, lbl: "6. Bridgeport → Tualatin" },
        8: { idx: 7, lbl: "7. Bridgeport → Byrom" },
        9: { idx: 8, lbl: "8. Tualatin → Byrom" }
      };

      if (STATE.layer === "option2") {
        var o2Allowed = [1, 2, 7, 8, 9];
        var sh2 = data.shifts.find(function (x) { return x.shift_num === STATE.selectedShift && o2Allowed.indexOf(x.shift_num) !== -1; }) || data.shifts[0];
        var sh2Ui = SHIFT_LBL[sh2.shift_num] || { idx: sh2.shift_num, lbl: sh2.sending_school + " → " + sh2.receiving_school };
        document.getElementById("map-shift-card").innerHTML =
          '<div style="display:flex;justify-content:space-between;align-items:center;gap:8px;flex-wrap:wrap;margin-bottom:6px;">' +
          '  <h3 style="margin:0;font-size:1.05rem;">Option 2: 2-Yr Construction Swing + Reopen AR</h3>' +
          '  <span class="badge badge-info">Reopens 2030–31 at 77.6%</span>' +
          "</div>" +
          '<p style="font-size:12.5px;margin:0 0 8px;color:var(--ink-2);"><strong>Two phases:</strong> In 2028–30, AR temporarily hosts Durham &amp; Bridgeport construction (saving $2.5M in portables). Starting 2030–31, AR reopens while East Dual-Language hubs remain active (<strong>53.5% walking</strong>, <strong>+15.44</strong> ongoing + <strong>14</strong> swing bus routes).</p>' +
          '<div style="font-size:12px;color:var(--muted);margin-bottom:6px;">Inspect an ongoing East-Side shift:</div>' +
          '<div style="display:flex;gap:5px;flex-wrap:wrap;margin-bottom:10px;">' +
          o2Allowed.map(function (num) {
            var ui = SHIFT_LBL[num] || { lbl: String(num) };
            return '<button type="button" class="pill-btn map-pick-o2-shift' + (num === sh2.shift_num ? " active" : "") + '" data-sh="' + num + '" style="padding:3px 9px;font-size:11.5px;">' + esc(ui.lbl) + "</button>";
          }).join("") +
          "</div>" +
          '<div class="grid-2" style="gap:8px;font-size:12.5px;margin-bottom:8px;">' +
          '  <div class="card-subtle" style="padding:8px;"><div class="text-muted">Zone ' + sh2Ui.idx + ' (' + esc(sh2.map_ref) + ')</div><strong class="tabular">' + esc(sh2.sending_school) + " &rarr; " + esc(sh2.receiving_school) + "</strong></div>" +
          '  <div class="card-subtle" style="padding:8px;"><div class="text-muted">Homes / Walk Loss</div><strong class="tabular">' + sh2.n_res_parcels.toLocaleString() + " homes · " + sh2.parcels_losing_walk_zone.toLocaleString() + " lose walk</strong></div>" +
          "</div>" +
          '<p style="font-size:12px;margin:0;color:var(--muted);"><strong>Where it is:</strong> ' + esc(sh2.neighborhood_desc) + ".</p>";
        document.querySelectorAll(".map-pick-o2-shift").forEach(function (b) {
          b.addEventListener("click", function () {
            STATE.selectedShift = parseInt(b.getAttribute("data-sh"), 10);
            renderMap();
          });
        });
        return;
      }

      var sh = data.shifts.find(function (x) { return x.shift_num === STATE.selectedShift; }) || data.shifts[0];
      var shUi = SHIFT_LBL[sh.shift_num] || { idx: sh.shift_num, lbl: sh.sending_school + " → " + sh.receiving_school };
      var switchNote = STATE.layer !== "option0" ? ' <span class="text-muted" style="font-weight:400;">(clicking shows District Plan map)</span>' : "";
      document.getElementById("map-shift-card").innerHTML =
        '<div style="display:flex;justify-content:space-between;align-items:center;gap:8px;flex-wrap:wrap;margin-bottom:6px;">' +
        '  <h3 style="margin:0;font-size:1.05rem;">Zone ' + shUi.idx + ": " + esc(sh.sending_school) + " &rarr; " + esc(sh.receiving_school) + "</h3>" +
        '  <span class="badge badge-info">~' + sh.reported_movers_k3 + " K–3 students</span>" +
        "</div>" +
        '<div style="font-size:12px;color:var(--muted);margin-bottom:6px;">Pick any moved neighborhood (1–8):' + switchNote + "</div>" +
        '<div style="display:flex;gap:5px;flex-wrap:wrap;margin-bottom:10px;">' +
        data.shifts.map(function (x) {
          var ui = SHIFT_LBL[x.shift_num] || { lbl: String(x.shift_num) };
          return '<button type="button" class="pill-btn map-pick-shift' + (x.shift_num === sh.shift_num ? " active" : "") + '" data-sh="' + x.shift_num + '" style="padding:3px 9px;font-size:11.5px;">' + esc(ui.lbl) + "</button>";
        }).join("") +
        "</div>" +
        '<div class="grid-2" style="gap:8px;font-size:12.5px;margin-bottom:10px;">' +
        '  <div class="card-subtle" style="padding:8px;"><div class="text-muted">Homes Reassigned</div><strong class="tabular">' + sh.n_res_parcels.toLocaleString() + " homes</strong></div>" +
        '  <div class="card-subtle" style="padding:8px;"><div class="text-muted">Avg Trip (Today &rarr; Plan)</div><strong class="tabular">' + sh.mean_current_road_mi.toFixed(2) + " &rarr; " + sh.mean_option0_road_mi.toFixed(2) + " mi (" + (sh.mean_delta_road_mi >= 0 ? "+" : "") + sh.mean_delta_road_mi.toFixed(2) + ")</strong></div>" +
        '  <div class="card-subtle" style="padding:8px;"><div class="text-muted">1-Mile Walk Impact</div><strong class="tabular text-err">' + sh.parcels_losing_walk_zone.toLocaleString() + ' lose walk</strong> / <strong class="text-ok">' + sh.parcels_gaining_walk_zone.toLocaleString() + " gain</strong></div>" +
        '  <div class="card-subtle" style="padding:8px;"><div class="text-muted">Young Kids Living Here</div><strong class="tabular">' + sh.dhc_2020_age_0_9.toFixed(0) + " kids (ages 0–9)</strong></div>" +
        "</div>" +
        '<p style="font-size:12.5px;margin:0;color:var(--ink-2);"><strong>Where it is (' + esc(sh.map_ref) + "):</strong> " + esc(sh.neighborhood_desc) + " <strong>Key streets:</strong> " + esc(sh.top_streets) + ".</p>";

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
        '<article class="card">' +
        '  <span class="badge badge-warn">Retirement Core</span>' +
        '  <h3 style="margin-top:8px;">King City 55+ Communities</h3>' +
        '  <p style="font-size:13.5px;margin-bottom:10px;">Age-restricted retirement homes sell frequently from one older homeowner to another, contributing roughly zero elementary students.</p>' +
        '  <div class="grid-2" style="gap:8px;font-size:12.5px;">' +
        '    <div class="card-subtle" style="padding:9px;"><div class="text-muted">Housing Stock</div><strong class="tabular">' + kc.n_sfr_parcels.toLocaleString() + " houses + " + kc.n_mfr_102_condos.toLocaleString() + " condos</strong></div>" +
        '    <div class="card-subtle" style="padding:9px;"><div class="text-muted">Typical Home</div><strong class="tabular">Built ' + kc.sfr_median_year_built + " · " + fmtUsd(kc.sfr_median_sale_price_2022_2025) + "</strong></div>" +
        '    <div class="card-subtle" style="padding:9px;"><div class="text-muted">Sold in Last 5 Years</div><strong class="tabular">' + kc.sfr_pct_resale_turnover_5yr_2021_2025 + "% houses · " + kc.mfr_102_pct_turnover_5yr_2021_2025 + "% condos</strong></div>" +
        '    <div class="card-subtle" style="padding:9px;"><div class="text-muted">Elementary Children</div><strong class="tabular">~0 elementary students</strong></div>' +
        "  </div>" +
        "</article>" +
        '<article class="card card-featured">' +
        '  <span class="badge badge-info">Family Housing Next Door</span>' +
        '  <h3 style="margin-top:8px;">Bull Mountain Neighborhoods</h3>' +
        '  <p style="font-size:13.5px;margin-bottom:10px;">Large 1990s–2000s single-family houses near the school are now entering empty-nester turnover, bringing new families with school-age children back onto these streets.</p>' +
        '  <div class="grid-2" style="gap:8px;font-size:12.5px;">' +
        '    <div class="card-subtle" style="padding:9px;"><div class="text-muted">Housing Stock</div><strong class="tabular">' + bm.n_sfr_parcels.toLocaleString() + " family houses</strong></div>" +
        '    <div class="card-subtle" style="padding:9px;"><div class="text-muted">Typical Home</div><strong class="tabular">Built ' + bm.sfr_median_year_built + " · " + bm.sfr_median_bldgsqft.toLocaleString() + " sq ft · " + fmtUsd(bm.sfr_median_sale_price_2022_2025) + "</strong></div>" +
        '    <div class="card-subtle" style="padding:9px;"><div class="text-muted">1990–2009 Boom Share</div><strong class="tabular">' + bm.sfr_pct_built_1990_2009 + "% of homes</strong></div>" +
        '    <div class="card-subtle" style="padding:9px;"><div class="text-muted">Sold in Last 5 Years</div><strong class="tabular">' + bm.sfr_pct_resale_turnover_5yr_2021_2025 + "% (rising as families move in)</strong></div>" +
        "  </div>" +
        "</article>";
    }

    function renderStreetLookup() {
      var nbMap = data.option1_nb_streets || {};
      var rows = data.street_lookup.rows;
      var q = STATE.streetQuery.trim().toUpperCase();
      var matches = [];
      for (var i = 0; i < rows.length; i++) {
        var r = rows[i];
        var nbPair = nbMap[String(i)];
        var effOpt1 = nbPair ? nbPair[0] : r[2];
        var effOpt1Mi = nbPair ? nbPair[1] : r[7];
        var st = r[0], city = r[1], cur = r[2], sh = r[3], opt0 = r[4], loses = r[10];
        if (STATE.streetFilter === "loses_walk" && !loses) continue;
        if (STATE.streetFilter === "shift_1" && sh !== 1) continue;
        if (STATE.streetFilter === "shift_3" && sh !== 3) continue;
        if (STATE.streetFilter === "shift_4" && sh !== 4) continue;
        if (STATE.streetFilter === "shift_7_8" && sh !== 7 && sh !== 8) continue;
        if (STATE.streetFilter === "opt1_changed" && !nbPair) continue;
        if (q && (st + " " + city + " " + cur + " " + opt0 + " " + effOpt1).toUpperCase().indexOf(q) === -1) continue;
        matches.push({ idx: i, r: r, effOpt1: effOpt1, effOpt1Mi: effOpt1Mi });
      }
      var shown = matches.slice(0, 40);
      document.getElementById("map-street-count").textContent = "Showing " + shown.length + " of " + matches.length.toLocaleString() + " matching streets (out of 1,696 districtwide, covering 26,881 homes with zero personal data).";

      var selCard = document.getElementById("map-street-selected-card");
      if (STATE.selectedStreetIdx !== null && rows[STATE.selectedStreetIdx]) {
        var sr = rows[STATE.selectedStreetIdx];
        var selNbPair = nbMap[String(STATE.selectedStreetIdx)];
        var selOpt1 = selNbPair ? selNbPair[0] : sr[2];
        var selOpt1Mi = selNbPair ? selNbPair[1] : sr[7];
        var dMi = sr[9];
        selCard.classList.remove("hidden");
        selCard.innerHTML =
          '<div style="display:flex;justify-content:space-between;align-items:center;gap:10px;flex-wrap:wrap;margin-bottom:8px;">' +
          '  <div><strong style="font-size:1.05rem;">' + esc(sr[0]) + '</strong> <span class="badge badge-info">' + esc(sr[1]) + '</span> <span class="text-muted" style="font-size:12px;">' + sr[6] + " homes on street</span></div>" +
          '  <div style="display:flex;gap:8px;align-items:center;flex-wrap:wrap;">' +
          (sr[10] ? '<span class="badge badge-err">Loses 1-Mile Walk Zone in District Plan</span>' : (sr[8] <= 1.0 ? '<span class="badge badge-ok">Stays Within 1-Mile Walk Zone</span>' : '<span class="badge badge-neutral">Bus Ride (&gt;1 Mile)</span>')) +
          '    <a class="btn btn-sm" href="#interactive-map">See Red Pin on Map &uarr;</a>' +
          '    <button type="button" class="btn btn-sm" id="map-clear-pin-btn">Clear Pin</button>' +
          "  </div>" +
          "</div>" +
          '<div class="grid-3" style="gap:10px;font-size:13px;">' +
          '  <div class="card-subtle" style="padding:10px;"><div class="text-muted">School Today (2026–27)</div><strong>' + esc(sr[2]) + '</strong><div class="tabular">' + sr[7].toFixed(2) + " miles by road</div></div>" +
          '  <div class="card-subtle" style="padding:10px;"><div class="text-muted">District Closure Plan' + (sr[3] > 0 ? " (Changed)" : " (Same)") + '</div><strong>' + esc(sr[4]) + '</strong><div class="tabular">' + sr[8].toFixed(2) + " mi (" + (dMi >= 0 ? "+" : "") + dMi.toFixed(2) + " mi change)</div></div>" +
          '  <div class="card-subtle" style="padding:10px;"><div class="text-muted">Option 1 - Recommendation</div><strong>' + esc(selOpt1) + '</strong><div class="tabular">' + selOpt1Mi.toFixed(2) + " miles by road</div></div>" +
          "</div>";
        var clrBtn = document.getElementById("map-clear-pin-btn");
        if (clrBtn) {
          clrBtn.addEventListener("click", function () {
            STATE.selectedStreetIdx = null;
            renderStreetLookup();
            renderMap();
          });
        }
      } else {
        selCard.classList.add("hidden");
      }

      var tbl = document.getElementById("map-street-table");
      tbl.innerHTML =
        '<thead><tr><th>Street</th><th>City</th><th>Today</th><th>District Plan</th><th>Option 1</th><th class="num">Homes</th><th class="num">Miles Today</th><th class="num">Plan Miles (Change)</th><th class="num">Option 1 Miles</th><th>Walk Zone</th></tr></thead><tbody>' +
        shown.map(function (m) {
          var r = m.r;
          var isSel = m.idx === STATE.selectedStreetIdx;
          var badge = r[10] ? '<span class="badge badge-err">Loses Walk</span>' : (r[8] <= 1.0 ? '<span class="badge badge-ok">&le;1.0 Mi Walk</span>' : '<span class="badge badge-neutral">Bus (&gt;1 Mi)</span>');
          return (
            '<tr class="clickable-row' + (isSel ? " row-selected" : "") + '" data-st-idx="' + m.idx + '">' +
            "<td><strong>" + esc(r[0]) + "</strong></td>" +
            "<td>" + esc(r[1]) + "</td>" +
            "<td>" + esc(r[2]) + "</td>" +
            "<td>" + esc(r[4]) + (r[3] > 0 ? ' <span class="badge badge-info">Moved</span>' : "") + "</td>" +
            "<td>" + esc(m.effOpt1) + "</td>" +
            '<td class="num">' + r[6].toLocaleString() + "</td>" +
            '<td class="num">' + r[7].toFixed(2) + "</td>" +
            '<td class="num">' + r[8].toFixed(2) + " (" + (r[9] >= 0 ? "+" : "") + r[9].toFixed(2) + ")</td>" +
            '<td class="num">' + m.effOpt1Mi.toFixed(2) + "</td>" +
            "<td>" + badge + "</td>" +
            "</tr>"
          );
        }).join("") +
        "</tbody>";

      tbl.querySelectorAll("tbody tr[data-st-idx]").forEach(function (tr) {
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
    var STATE = { entity: "District Neighborhood K-5", showPi: true, showV1: true, showFlo: true, showClosure: true, showVintages: false, lrPacing: "Base", lrKeepAr: true, floDetail: false };
    function fmtInt(n) { return (Math.round(n) || 0).toLocaleString(); }
    function fmtSignedInt(n) { var r = Math.round(n) || 0; return (r > 0 ? "+" : "") + r.toLocaleString(); }
    function fmtDec1(n) { return Number(Number(n).toFixed(1)).toLocaleString(undefined, { minimumFractionDigits: 1, maximumFractionDigits: 1 }); }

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
        ? "FLO Dec. 2025 (2035–36): " + fmtInt(flo35.value) + " vs. Our Forecast (2031–32): " + fmtInt(ent.v2_base[ent.v2_base.length - 1])
        : "Our Forecast w/ Homes (2031–32): " + fmtInt(ent.v2_base[ent.v2_base.length - 1]);

      var allY = [ent.prelim_2026_27];
      ent.ode_2015_2025.forEach(function (p) { if (p.value != null) allY.push(p.value); });
      ent.v2_base.forEach(function (v) { allY.push(v); });
      if (STATE.showV1) ent.v1_base.forEach(function (v) { allY.push(v); });
      if (STATE.showPi) { ent.p10.forEach(function (v) { allY.push(v); }); ent.p90.forEach(function (v) { allY.push(v); }); }
      if (STATE.showFlo) ent.flo_dec_2025.filter(function (p) { return p.year <= 2031; }).forEach(function (p) { allY.push(p.value); });
      if (isDist && STATE.showClosure) allY.push(3953);
      if (STATE.showVintages) ent.historical_vintages.forEach(function (hv) { hv.points.forEach(function (p) { allY.push(p.value); }); });

      var rawMax = Math.max.apply(null, allY);
      var steps = [100, 200, 500, 1000, 2000];
      var step = 1000;
      for (var si = 0; si < steps.length; si++) {
        if (Math.ceil((rawMax * 1.05) / steps[si]) <= 7) { step = steps[si]; break; }
      }
      var nTicks = Math.max(4, Math.ceil((rawMax * 1.05) / step));
      var yMin = 0, yMax = nTicks * step, ticks = [];
      for (var ti = 0; ti <= nTicks; ti++) ticks.push(ti * step);

      var clsWrap = document.getElementById("ev-chk-closure-wrap");
      if (clsWrap) clsWrap.style.display = isDist ? "" : "none";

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
        var cxC = xPx(2028), cyC = yPx(3953), lblYC = cyC + 30;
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
          if (odeP && odeP.value != null) lines.push("State Audited Count: <strong>" + fmtInt(odeP.value) + "</strong>");
          if (yr === 2026) lines.push("Nov. 2026 District Count: <strong>" + fmtInt(ent.prelim_2026_27) + "</strong>");
          var fIdx = ent.forecast_years.indexOf(yr);
          if (fIdx >= 0) {
            lines.push("Our Forecast (w/ Homes): <strong>" + fmtDec1(ent.v2_base[fIdx]) + "</strong> (80% likely range: " + fmtInt(ent.p10[fIdx]) + "&ndash;" + fmtInt(ent.p90[fIdx]) + ")");
            lines.push("Without New Homes: " + fmtDec1(ent.v1_base[fIdx]));
          }
          var floP = ent.flo_dec_2025.find(function (p) { return p.year === yr; });
          if (floP) lines.push("FLO Analytics (Dec. 2025): " + fmtInt(floP.value));
          if (isDist && yr === 2028) lines.push("Closure Report (Unpublished): <strong>3,953</strong>");
          showTip(e, lines.join("<br>"));
        });
        col.addEventListener("mouseleave", hideTip);
      });

      var trajKpis = document.getElementById("ev-traj-kpis");
      var trajKpisTitle = document.getElementById("ev-traj-kpis-title");
      if (trajKpisTitle) trajKpisTitle.textContent = "Quick Takeaways for " + ent.label;
      if (trajKpis) {
        var ode19 = ent.ode_2015_2025.find(function (p) { return p.year === 2019; });
        var v2_28 = ent.v2_base[2];
        var pctOfStart = firstOde ? Math.round((ent.prelim_2026_27 / firstOde.value) * 100) : 100;
        var pctChg26 = ((end2031Val - ent.prelim_2026_27) / Math.max(1, ent.prelim_2026_27)) * 100;
        var absPct26 = Math.abs(pctChg26).toFixed(1) + "%";
        var trendPhrase = Math.abs(pctChg26) < 2.5
          ? "Levels off (" + (pctChg26 >= 0 ? "up " : "down ") + absPct26 + " from today; " + fmtInt(v2_28) + " in 2028–29)"
          : (pctChg26 > 0 ? "Up " + absPct26 + " from today (" + fmtInt(v2_28) + " in 2028–29)" : "Down " + absPct26 + " from today (" + fmtInt(v2_28) + " in 2028–29)");
        var startLbl = firstOde && firstOde.year === 2015
          ? "Ten Years Ago (2015–16)"
          : (firstOde ? "Opened in " + firstOde.year + "–" + String(firstOde.year + 1).slice(-2) : "Starting Count");
        var startSub = (ode19 && ode19.value != null && firstOde && firstOde.year < 2019)
          ? "2019–20 count before COVID: " + fmtInt(ode19.value)
          : (ode25 && ode25.value != null ? "2025–26 state count: " + fmtInt(ode25.value) : "Official state student count");
        var novSub = (firstOde && firstOde.year <= 2019)
          ? pctOfStart + "% of the " + firstOde.year + "–" + String(firstOde.year + 1).slice(-2) + " student count"
          : (firstOde ? ((ent.prelim_2026_27 - firstOde.value >= 0 ? "Up " : "Down ") + fmtInt(Math.abs(ent.prelim_2026_27 - firstOde.value)) + " since " + firstOde.year + " opening") : "District November count");
        trajKpis.innerHTML =
          '<div class="card" style="padding:12px 14px;"><div class="text-muted" style="font-size:11px;font-weight:700;text-transform:uppercase;">' + esc(startLbl) + '</div><div class="kpi-val" style="font-size:1.3rem;">' + (firstOde ? fmtInt(firstOde.value) + " students" : "—") + '</div><div class="text-muted" style="font-size:12px;">' + esc(startSub) + "</div></div>" +
          '<div class="card" style="padding:12px 14px;"><div class="text-muted" style="font-size:11px;font-weight:700;text-transform:uppercase;">Where Things Stand Today (Nov. 2026)</div><div class="kpi-val" style="font-size:1.3rem;">' + fmtInt(ent.prelim_2026_27) + ' students</div><div class="text-muted" style="font-size:12px;">' + esc(novSub) + "</div></div>" +
          '<div class="card" style="padding:12px 14px;"><div class="text-muted" style="font-size:11px;font-weight:700;text-transform:uppercase;">Our Forecast in 5 Years (2031–32)</div><div class="kpi-val text-blue" style="font-size:1.3rem;">' + fmtInt(end2031Val) + ' students</div><div class="text-muted" style="font-size:12px;">' + esc(trendPhrase) + "</div></div>";
      }

      var dc = ent.decomposition;
      var decompSub = document.getElementById("ev-decomp-sub");
      if (decompSub) {
        decompSub.textContent = "Why our forecast moves from " + fmtInt(dc.prelim_2026_27) + " students in Nov. 2026 to " + fmtInt(dc.v2_base_2031_32) + " in 2031–32.";
      }
      var comps = [
        { label: "Smaller Early Grades", val: dc.cohort_aging, color: "var(--chart-red)", tip: "Today's smaller kindergarten class size compared with larger 1st–5th grades currently in school." },
        { label: "Birth Rates", val: dc.birth_trend, color: "var(--chart-amber)", tip: "Changes in incoming kindergarten classes based on local births five years earlier." },
        { label: "Existing Home Move-Ins", val: dc.baseline_gpr_migration, color: "var(--chart-cyan)", tip: "Net students staying year to year plus families moving into existing neighborhood homes." },
        { label: "New Home Builds", val: dc.incremental_housing_yield, color: "var(--chart-green)", tip: "Extra children arriving from approved new subdivisions on top of normal past homebuilding." }
      ];
      var maxAbs = Math.max(15, Math.max.apply(null, comps.map(function (c) { return Math.abs(c.val); })));
      var zX = 288, halfW = 90;
      var dHtml = '<line x1="' + zX + '" y1="10" x2="' + zX + '" y2="188" stroke="var(--border)" stroke-width="1.5" />';
      comps.forEach(function (c, idx) {
        var y = 20 + idx * 42, bw = (Math.abs(c.val) / maxAbs) * halfW, bx = c.val >= 0 ? zX : zX - bw;
        dHtml += '<text x="140" y="' + (y + 15) + '" text-anchor="end" fill="var(--ink)" font-size="11">' + esc(c.label) + "</text>";
        dHtml += '<rect class="ev-decomp-bar" data-tip="' + esc(c.label + ": " + (c.val >= 0 ? "+" : "") + c.val.toFixed(1) + " students — " + c.tip) + '" x="' + bx.toFixed(1) + '" y="' + y + '" width="' + Math.max(2, bw).toFixed(1) + '" height="22" rx="3" fill="' + c.color + '" />';
        dHtml += '<text x="' + (c.val >= 0 ? zX + bw + 6 : zX - bw - 6).toFixed(1) + '" y="' + (y + 15) + '" text-anchor="' + (c.val >= 0 ? "start" : "end") + '" fill="var(--ink)" font-size="11.5" font-weight="700">' + (c.val >= 0 ? "+" : "") + c.val.toFixed(1) + "</text>";
      });
      var dSvg = document.getElementById("ev-decomp-svg");
      dSvg.innerHTML = dHtml;
      dSvg.querySelectorAll(".ev-decomp-bar").forEach(function (el) {
        el.addEventListener("mousemove", function (e) { showTip(e, esc(el.getAttribute("data-tip"))); });
        el.addEventListener("mouseleave", hideTip);
      });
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
      var pct = (100 * endVal / cap).toFixed(1);
      var paceLabels = { Low: "Slower Homebuilding", Base: "Expected Pace", High: "Faster Homebuilding" };
      var paceLbl = paceLabels[STATE.lrPacing] || STATE.lrPacing;
      var halo = 'paint-order:stroke;stroke:var(--card-bg);stroke-width:3.5px;stroke-linejoin:round;';

      document.querySelectorAll("#fc-lr-pacing-btns button").forEach(function (b) { b.classList.toggle("active", b.getAttribute("data-lr") === STATE.lrPacing); });
      document.querySelectorAll("#fc-lr-closure-btns button").forEach(function (b) { b.classList.toggle("active", (b.getAttribute("data-keep") === "1") === STATE.lrKeepAr); });

      var lrKpiEl = document.getElementById("fc-lr-kpis");
      if (lrKpiEl) {
        lrKpiEl.innerHTML =
          '<div class="card-subtle" style="padding:10px;"><div class="text-muted" style="font-size:11.5px;">2036–37 West-Side Total (' + esc(paceLbl) + ')</div><strong class="tabular" style="font-size:1.25rem;">' + fmtInt(endVal) + '</strong><div class="text-muted" style="font-size:11px;">vs. District Closure Report: 1,361</div></div>' +
          '<div class="card-subtle" style="padding:10px;"><div class="text-muted" style="font-size:11.5px;">West-Side Building Space</div><strong class="tabular" style="font-size:1.25rem;">' + cap.toLocaleString() + '</strong><div class="text-muted" style="font-size:11px;">' + (STATE.lrKeepAr ? "4 schools (keep Alberta Rider)" : "3 schools (Alberta Rider closed)") + "</div></div>" +
          '<div class="card-subtle" style="padding:10px;"><div class="text-muted" style="font-size:11.5px;">2036–37 Open Seats / Deficit</div><strong class="tabular ' + (diff < 0 ? "text-err" : "text-ok") + '" style="font-size:1.25rem;">' + fmtSignedInt(diff) + '</strong><div class="text-muted" style="font-size:11px;">' + pct + "% Full</div></div>" +
          '<div class="card-subtle" style="padding:10px;"><div class="text-muted" style="font-size:11.5px;">Homes Still Unbuilt After 2036</div><strong class="tabular" style="font-size:1.25rem;">' + Number(sc.unbuilt_concept_units_post_2036 || 0).toLocaleString() + '</strong><div class="text-muted" style="font-size:11px;">River Terrace 2.0 + Kingston Terrace</div></div>';
      }

      var titleEl = document.getElementById("fc-lr-chart-title");
      if (titleEl) titleEl.textContent = "West-Side Elementary Enrollment vs. Seats (" + paceLbl + ")";
      var badgeEl = document.getElementById("fc-lr-status-badge");
      if (badgeEl) {
        badgeEl.className = "badge " + (diff < 0 ? "badge-err" : (parseFloat(pct) >= 90 ? "badge-warn" : "badge-ok"));
        badgeEl.textContent = diff < 0
          ? Math.round(endVal).toLocaleString() + " students · " + Math.round(Math.abs(diff)).toLocaleString() + " over capacity (" + pct + "% full)"
          : Math.round(endVal).toLocaleString() + " students · +" + Math.round(diff).toLocaleString() + " open seats (" + pct + "% full)";
      }
      var legEl = document.getElementById("fc-lr-legend");
      if (legEl) {
        legEl.innerHTML =
          '<span style="display:inline-flex;align-items:center;gap:6px;"><span style="width:16px;height:3px;background:var(--chart-blue);display:inline-block;border-radius:2px;"></span>Our Forecast (' + esc(paceLbl) + ')</span>' +
          '<span style="display:inline-flex;align-items:center;gap:6px;"><span style="width:16px;height:0;border-top:2.5px dotted var(--chart-amber);display:inline-block;"></span>District Closure Report (3 schools)</span>' +
          '<span style="display:inline-flex;align-items:center;gap:6px;opacity:' + (STATE.lrKeepAr ? "1" : "0.55") + ';"><span style="width:16px;height:0;border-top:2px dashed var(--green);display:inline-block;"></span>2,100 Seats (Keep AR)</span>' +
          '<span style="display:inline-flex;align-items:center;gap:6px;opacity:' + (!STATE.lrKeepAr ? "1" : "0.55") + ';"><span style="width:16px;height:0;border-top:2px dashed var(--red);display:inline-block;"></span>1,600 Seats (Close AR)</span>';
      }

      var padL = 56, padR = 26, padT = 26, padB = 34, W = 720, H = 270, plotW = W - padL - padR, plotH = H - padT - padB;
      var yMin = 0, yMax = 2500;
      var xPx = function (idx) { return padL + (idx / (yrs.length - 1)) * plotW; };
      var yPx = function (v) { return padT + plotH - ((v - yMin) / (yMax - yMin)) * plotH; };
      var lHtml = "";
      [0, 500, 1000, 1500, 2000, 2500].forEach(function (v) {
        var y = yPx(v).toFixed(1), isZero = v === 0;
        lHtml += '<line x1="' + padL + '" y1="' + y + '" x2="' + (W - padR) + '" y2="' + y + '" stroke="' + (isZero ? "var(--ink)" : "var(--border-light)") + '" stroke-width="' + (isZero ? "1.3" : "1") + '" opacity="' + (isZero ? "0.65" : "1") + '" />';
        lHtml += '<text x="' + (padL - 8) + '" y="' + (parseFloat(y) + 4) + '" text-anchor="end" fill="var(--muted)" font-size="11">' + v.toLocaleString() + "</text>";
      });
      yrs.forEach(function (yr, idx) { lHtml += '<text x="' + xPx(idx).toFixed(1) + '" y="' + (H - 10) + '" text-anchor="middle" fill="var(--muted)" font-size="11">' + esc(yr) + "</text>"; });

      var keepOp = STATE.lrKeepAr ? "1" : "0.45";
      var closeOp = !STATE.lrKeepAr ? "1" : "0.45";
      lHtml += '<line x1="' + padL + '" y1="' + yPx(1600).toFixed(1) + '" x2="' + (W - padR) + '" y2="' + yPx(1600).toFixed(1) + '" stroke="var(--red)" stroke-width="' + (!STATE.lrKeepAr ? "2.4" : "1.4") + '" stroke-dasharray="5 3" opacity="' + closeOp + '" />';
      lHtml += '<text x="' + (padL + 8) + '" y="' + (yPx(1600) - 6).toFixed(1) + '" fill="var(--red)" font-size="11" font-weight="700" opacity="' + closeOp + '" style="' + halo + '">1,600 Seats (Alberta Rider Closed)</text>';
      lHtml += '<line x1="' + padL + '" y1="' + yPx(2100).toFixed(1) + '" x2="' + (W - padR) + '" y2="' + yPx(2100).toFixed(1) + '" stroke="var(--green)" stroke-width="' + (STATE.lrKeepAr ? "2.4" : "1.4") + '" stroke-dasharray="5 3" opacity="' + keepOp + '" />';
      lHtml += '<text x="' + (padL + 8) + '" y="' + (yPx(2100) - 6).toFixed(1) + '" fill="var(--green)" font-size="11" font-weight="700" opacity="' + keepOp + '" style="' + halo + '">2,100 Seats (Alberta Rider Open)</text>';

      var tPts = ttsdSeries.map(function (v, idx) { return v != null ? (idx === 0 ? "M" : "L") + xPx(idx).toFixed(1) + "," + yPx(v).toFixed(1) : ""; }).join("");
      if (tPts) {
        lHtml += '<path d="' + tPts + '" fill="none" stroke="var(--chart-amber)" stroke-width="2.2" stroke-dasharray="3 3" />';
        var tEnd = ttsdSeries[ttsdSeries.length - 1];
        if (tEnd != null) {
          lHtml += '<circle cx="' + xPx(yrs.length - 1).toFixed(1) + '" cy="' + yPx(tEnd).toFixed(1) + '" r="3.8" fill="var(--chart-amber)" />';
          lHtml += '<text x="' + (xPx(yrs.length - 1) - 6).toFixed(1) + '" y="' + (yPx(tEnd) + 15).toFixed(1) + '" text-anchor="end" fill="#b45309" font-size="11" font-weight="700" style="' + halo + '">District Report: ' + Math.round(tEnd).toLocaleString() + "</text>";
        }
      }

      var pPath = westSeries.map(function (v, idx) { return (idx === 0 ? "M" : "L") + xPx(idx).toFixed(1) + "," + yPx(v).toFixed(1); }).join("");
      lHtml += '<path d="' + pPath + '" fill="none" stroke="var(--chart-blue)" stroke-width="3" />';
      westSeries.forEach(function (v, idx) {
        var isOver = v > cap;
        lHtml += '<circle cx="' + xPx(idx).toFixed(1) + '" cy="' + yPx(v).toFixed(1) + '" r="' + (idx === yrs.length - 1 ? "5" : "4") + '" fill="' + (isOver ? "var(--red)" : "var(--chart-blue)") + '" stroke="var(--card-bg)" stroke-width="1.4"><title>' + esc(yrs[idx]) + ': ' + Math.round(v).toLocaleString() + " students</title></circle>";
      });
      var endX = xPx(yrs.length - 1), endY = yPx(endVal);
      var endLblY = endVal > 1880 ? endY + 15 : (endVal > 1620 ? endY - 10 : endY + 3);
      var endLblX = endVal > 1620 ? endX - 6 : endX - 9;
      lHtml += '<text x="' + endLblX.toFixed(1) + '" y="' + endLblY.toFixed(1) + '" text-anchor="end" fill="' + (endVal > cap ? "var(--red)" : "var(--chart-blue)") + '" font-size="11.5" font-weight="700" style="' + halo + '">' + Math.round(endVal).toLocaleString() + "</text>";
      document.getElementById("fc-lr-svg").innerHTML = lHtml;

      var schools = ["Alberta Rider", "Art Rutkin", "Deer Creek", "Mary Woodward", "West-Side Total"];
      document.getElementById("fc-lr-table").innerHTML =
        '<thead><tr><th>West-Side School</th><th class="num">2031–32</th><th class="num">2033–34</th><th class="num">2036–37</th><th class="num">Extra From New Homes</th><th class="num">District Closure Report</th></tr></thead><tbody>' +
        schools.map(function (s) {
          var row = sc[s];
          var isTot = s === "West-Side Total";
          var val36 = row.projected[5];
          var totCls = isTot ? (diff < 0 ? ' class="text-err"' : ' class="text-ok"') : "";
          var rowStyle = isTot ? ' style="background:var(--surface);border-top:2px solid var(--border);"' : "";
          return "<tr" + rowStyle + "><td><strong>" + esc(s) + '</strong></td><td class="num">' + fmtInt(row.projected[0]) + '</td><td class="num">' + fmtInt(row.projected[2]) + '</td><td class="num"><strong' + totCls + ">" + fmtInt(val36) + '</strong></td><td class="num">' + fmtSignedInt(row.housing_excess[5]) + '</td><td class="num">' + (row.ttsd_p54[5] != null ? fmtInt(row.ttsd_p54[5]) : "— (Closes)") + "</td></tr>";
        }).join("") +
        "</tbody>";
    }

    function renderForecastAudit() {
      var fa = data.forecast_audit;
      if (!fa) return;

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
        '<thead><tr><th style="min-width:170px;">What We Compared</th><th>Our Forecast</th><th>FLO Analytics (Dec. 2025)</th><th>Closure Report (Unpublished)</th></tr></thead><tbody>' +
        fa.method_comparison_matrix.map(function (row, idx) {
          var isTop = idx === 0;
          var rs = isTop ? ' style="background:var(--surface-blue);font-weight:600;"' : "";
          var ttCls = isTop ? ' class="text-err"' : "";
          return "<tr" + rs + "><td><strong>" + esc(row.dimension) + "</strong></td><td>" + esc(row.ours) + "</td><td>" + esc(row.flo) + '</td><td' + ttCls + ">" + esc(row.ttsd_unpub) + "</td></tr>";
        }).join("") +
        "</tbody>";

      var trackCards = document.getElementById("fc-flo-track-cards");
      if (trackCards && data.forecast_entities["District Neighborhood K-5"]) {
        var dEnt = data.forecast_entities["District Neighborhood K-5"];
        var act26 = dEnt.prelim_2026_27;
        var floRuns = dEnt.historical_vintages
          .filter(function (hv) { return hv.author === "FLO"; })
          .map(function (hv) {
            var p26 = hv.points.find(function (p) { return p.year === 2026; });
            return p26 ? { lbl: "FLO " + hv.vintage + " Report", pred: p26.value } : null;
          })
          .filter(Boolean);
        var floDecPt = dEnt.flo_dec_2025.find(function (p) { return p.year === 2026; });
        if (floDecPt) floRuns.push({ lbl: "FLO Dec. 2025 Report", pred: floDecPt.value });
        trackCards.innerHTML = floRuns.map(function (run) {
          var miss = run.pred - act26;
          return (
            '<div class="card-subtle" style="padding:11px 13px;">' +
            '<div class="text-muted" style="font-size:11px;font-weight:700;text-transform:uppercase;">' + esc(run.lbl) + "</div>" +
            '<div style="font-size:1.15rem;font-weight:700;margin:3px 0;">Predicted ' + Math.round(run.pred).toLocaleString() + "</div>" +
            '<div class="text-warn" style="font-size:12px;font-weight:600;">+' + Math.round(miss).toLocaleString() + " too high (Actual: " + Math.round(act26).toLocaleString() + ")</div>" +
            "</div>"
          );
        }).join("");
      }

      var fTbl = document.getElementById("fc-flo-school-table");
      function renderFloSchoolTable() {
        if (STATE.floDetail) {
          fTbl.innerHTML =
            '<thead><tr><th>School or District Total</th><th class="num">Nov. 2026 Count</th><th class="num">FLO 2026 (Miss)</th><th class="num">Our 2028–29</th><th class="num">FLO 2028–29</th><th class="num">Our 2030–31</th><th class="num">FLO 2030–31</th><th class="num">2030 Difference</th><th class="num">No New Homes \'31–32</th><th class="num">Our 2031–32</th><th class="num">FLO End (\'31 or \'35)</th></tr></thead><tbody>' +
            fa.school_vs_flo_table.map(function (r) {
              var entKey = r.is_district ? "District Neighborhood K-5" : r.name;
              var floMiss = r.flo_2026_miss != null ? fmtSignedInt(r.flo_2026_miss) : "—";
              var diff30 = r.diff_2030 != null ? ((r.diff_2030 > 0 ? "+" : "") + fmtDec1(r.diff_2030)) : "—";
              var floEnd = r.flo_2031 != null ? (fmtInt(r.flo_2031) + " ('31)") : (r.flo_2035 != null ? (fmtInt(r.flo_2035) + " ('35)") : "—");
              return (
                '<tr class="clickable-row' + (r.is_district ? " row-selected" : "") + '" data-ent="' + esc(entKey) + '">' +
                "<td><strong>" + esc(r.name) + "</strong></td>" +
                '<td class="num">' + (r.prelim_2026 != null ? r.prelim_2026.toLocaleString() : "—") + "</td>" +
                '<td class="num">' + (r.flo_2026 != null ? r.flo_2026.toLocaleString() : "—") + ' <span class="text-muted">(' + esc(floMiss) + ")</span></td>" +
                '<td class="num">' + fmtDec1(r.our_v2_2028) + "</td>" +
                '<td class="num">' + (r.flo_2028 != null ? r.flo_2028.toLocaleString() : "—") + "</td>" +
                '<td class="num"><strong>' + fmtDec1(r.our_v2_2030) + "</strong></td>" +
                '<td class="num">' + (r.flo_2030 != null ? r.flo_2030.toLocaleString() : "—") + "</td>" +
                '<td class="num tabular">' + esc(diff30) + "</td>" +
                '<td class="num text-muted">' + fmtDec1(r.our_v1_2031) + "</td>" +
                '<td class="num"><strong>' + fmtDec1(r.our_v2_2031) + "</strong></td>" +
                '<td class="num">' + esc(floEnd) + "</td>" +
                "</tr>"
              );
            }).join("") +
            "</tbody>";
        } else {
          fTbl.innerHTML =
            "<thead>" +
            '<tr><th rowspan="2" style="vertical-align:bottom;">School or District Total</th><th colspan="2" style="text-align:center;border-bottom:1px solid var(--border-light);">This School Year (2026–27)</th><th colspan="2" style="text-align:center;border-bottom:1px solid var(--border-light);">2028–29 Forecast</th><th colspan="2" style="text-align:center;border-bottom:1px solid var(--border-light);">2030–31 Forecast</th></tr>' +
            '<tr><th class="num">Actual Now</th><th class="num">FLO Expected (Miss)</th><th class="num">Our Forecast</th><th class="num">FLO Forecast</th><th class="num">Our Forecast</th><th class="num">FLO Forecast</th></tr>' +
            "</thead><tbody>" +
            fa.school_vs_flo_table.map(function (r) {
              var entKey = r.is_district ? "District Neighborhood K-5" : r.name;
              var m = r.flo_2026_miss;
              var missBadge = m == null ? "—" : (m === 0 ? '<span class="badge badge-ok">On target</span>' : (m > 0 ? '<span class="badge badge-warn">+' + Math.round(m) + " high</span>" : '<span class="badge badge-info">' + Math.round(m) + " low</span>"));
              var noteTag = r.name === "Alberta Rider" ? ' <span class="badge badge-err">Proposed Closure</span>' : (r.name === "Deer Creek" ? ' <span class="badge badge-ok">High Growth</span>' : "");
              return (
                '<tr class="clickable-row' + (r.is_district ? " row-selected" : "") + '" data-ent="' + esc(entKey) + '">' +
                "<td><strong>" + esc(r.name) + "</strong>" + noteTag + "</td>" +
                '<td class="num"><strong>' + (r.prelim_2026 != null ? r.prelim_2026.toLocaleString() : "—") + "</strong></td>" +
                '<td class="num">' + (r.flo_2026 != null ? r.flo_2026.toLocaleString() : "—") + " " + missBadge + "</td>" +
                '<td class="num text-blue"><strong>' + Math.round(r.our_v2_2028).toLocaleString() + "</strong></td>" +
                '<td class="num">' + (r.flo_2028 != null ? Math.round(r.flo_2028).toLocaleString() : "—") + "</td>" +
                '<td class="num text-blue"><strong>' + Math.round(r.our_v2_2030).toLocaleString() + "</strong></td>" +
                '<td class="num">' + (r.flo_2030 != null ? Math.round(r.flo_2030).toLocaleString() : "—") + "</td>" +
                "</tr>"
              );
            }).join("") +
            "</tbody>";
        }
        var fDetBtn = document.getElementById("fc-flo-detail-btn");
        if (fDetBtn) fDetBtn.textContent = STATE.floDetail ? "Switch Back to Simple Table" : "Show All 11 Columns (Incl. 2031–32 & 2035–36)";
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
      }
      var fDetBtnEl = document.getElementById("fc-flo-detail-btn");
      if (fDetBtnEl) {
        fDetBtnEl.addEventListener("click", function () {
          STATE.floDetail = !STATE.floDetail;
          renderFloSchoolTable();
        });
      }
      renderFloSchoolTable();
    }

    var sel = document.getElementById("ev-entity-select");
    sel.innerHTML = Object.keys(data.forecast_entities).filter(function (k) {
      return k !== "west_side_super_zone";
    }).map(function (k) {
      return '<option value="' + esc(k) + '">' + esc(data.forecast_entities[k].label) + "</option>";
    }).join("");
    sel.value = STATE.entity;
    sel.addEventListener("change", function () { STATE.entity = sel.value; renderForecast(); });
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

  /* ================= PAGE 5: FACT-CHECK & PUBLIC RECORDS ================= */
  function initFactCheckPage() {
    var data = window.TTSD_DATA;
    var STATE = { rVerdict: "all", rSource: "all", rQuery: "", sCategory: "all", sQuery: "" };
    var vc = data.meta.verdict_counts;
    var CAT_LABELS = {
      births_and_demographics: "Births & Census",
      capacity_and_utilization: "Building Capacity",
      class_sizes_and_split_grades: "Class Sizes & Split Grades",
      closure_analysis: "Closure Candidates",
      districtwide_enrollment_forecast: "Enrollment Forecast",
      districtwide_enrollment_trend: "Past Enrollment",
      financial_and_bond_claims: "Savings & Bonds",
      historical_context: "History & Growth",
      receiving_schools_and_headroom: "Neighborhood Shifts & Space",
      timeline_and_governance: "Timeline & Vote"
    };

    var pdfBase = data.meta.closure_report_pdf_url || "";
    var ALL_CHECKS = (data.claims || []).map(function (c) {
      return {
        sourceType: "report",
        verdictKey: c.verdict,
        badgeCls: verdictBadgeClass(c.verdict),
        badgeTxt: verdictLabel(c.verdict),
        extUrl: pdfBase + "#page=" + c.pdf_page,
        extLbl: "Closure Report p. " + c.pdf_page,
        tagLbl: CAT_LABELS[c.category] || c.category.replace(/_/g, " "),
        title: c.claim_summary,
        summary: c.explanation,
        facts: [],
        links: []
      };
    }).concat((data.meeting_claims || []).map(function (c) {
      var vk = c.verdict_group === "verified" ? "verified" : (c.verdict_group === "unverifiable" ? "unverifiable_publicly" : "verified_with_caveat");
      return {
        sourceType: "outside",
        verdictKey: vk,
        badgeCls: verdictBadgeClass(vk),
        badgeTxt: c.verdict_label,
        extUrl: "",
        extLbl: "",
        tagLbl: c.stakeholder + " · " + c.meeting_ref,
        title: c.claim_quote,
        summary: c.plain_english_summary,
        facts: c.verified_facts || [],
        links: c.sources || []
      };
    }));

    var cntMap = { all: ALL_CHECKS.length, discrepancy: 0, unverifiable_publicly: 0, verified_with_caveat: 0, verified: 0 };
    var srcCnt = { all: ALL_CHECKS.length, report: 0, outside: 0 };
    ALL_CHECKS.forEach(function (ch) {
      if (cntMap[ch.verdictKey] != null) cntMap[ch.verdictKey] += 1;
      srcCnt[ch.sourceType] = (srcCnt[ch.sourceType] || 0) + 1;
    });

    document.getElementById("fc-summary-cards").innerHTML = [
      { label: "Total Fact-Checks", val: String(ALL_CHECKS.length) + " Checks", sub: srcCnt.report + " Closure Report + " + srcCnt.outside + " Timeline, Bond & City", cls: "text-blue", cardCls: "card" },
      { label: "Data Error Found", val: String(cntMap.discrepancy) + " Mismatch", sub: "County birth chart (p. 5) is ~300/yr off", cls: "text-err", cardCls: "card card-danger" },
      { label: "Missing Public Math", val: String(cntMap.unverifiable_publicly) + " Unreleased", sub: "3,953 model, split classes, $1.09M & $2.5M", cls: "text-warn", cardCls: "card" },
      { label: "Verified / Context", val: String(cntMap.verified + cntMap.verified_with_caveat) + " Grounded", sub: cntMap.verified + " exact matches + " + cntMap.verified_with_caveat + " needing context", cls: "card-ok text-ok", cardCls: "card card-featured" }
    ].map(function (c) {
      return '<div class="' + c.cardCls + '"><div class="text-muted" style="font-size:11.5px;font-weight:700;text-transform:uppercase;">' + esc(c.label) + '</div><div class="kpi-val ' + c.cls + '">' + esc(c.val) + '</div><div class="text-muted" style="font-size:12.5px;">' + esc(c.sub) + "</div></div>";
    }).join("");

    function renderFactChecks() {
      var pills = [
        { id: "all", lbl: "All (" + cntMap.all + ")" },
        { id: "discrepancy", lbl: "Data Mismatch (" + cntMap.discrepancy + ")" },
        { id: "unverifiable_publicly", lbl: "Not Public (" + cntMap.unverifiable_publicly + ")" },
        { id: "verified_with_caveat", lbl: "Needs Context (" + cntMap.verified_with_caveat + ")" },
        { id: "verified", lbl: "Exact Match (" + cntMap.verified + ")" }
      ];
      var pWrap = document.getElementById("fc-r-verdict-pills");
      pWrap.innerHTML = pills.map(function (p) { return '<button type="button" class="pill-btn' + (STATE.rVerdict === p.id ? " active" : "") + '" data-v="' + p.id + '">' + esc(p.lbl) + "</button>"; }).join("");
      pWrap.querySelectorAll("button").forEach(function (b) { b.addEventListener("click", function () { STATE.rVerdict = b.getAttribute("data-v"); renderFactChecks(); }); });

      var srcPills = [
        { id: "all", lbl: "All Sources (" + srcCnt.all + ")" },
        { id: "report", lbl: "Closure Report (" + srcCnt.report + ")" },
        { id: "outside", lbl: "Timeline, Bond & City (" + srcCnt.outside + ")" }
      ];
      var sWrap = document.getElementById("fc-r-source-pills");
      if (sWrap) {
        sWrap.innerHTML = srcPills.map(function (p) { return '<button type="button" class="pill-btn' + (STATE.rSource === p.id ? " active" : "") + '" data-src="' + p.id + '">' + esc(p.lbl) + "</button>"; }).join("");
        sWrap.querySelectorAll("button").forEach(function (b) { b.addEventListener("click", function () { STATE.rSource = b.getAttribute("data-src"); renderFactChecks(); }); });
      }

      var q = STATE.rQuery.trim().toLowerCase();
      var filtered = ALL_CHECKS.filter(function (c) {
        if (STATE.rVerdict !== "all" && c.verdictKey !== STATE.rVerdict) return false;
        if (STATE.rSource !== "all" && c.sourceType !== STATE.rSource) return false;
        if (q && [c.title, c.summary, c.tagLbl, c.facts.join(" ")].join(" ").toLowerCase().indexOf(q) === -1) return false;
        return true;
      });
      var list = document.getElementById("fc-report-list");
      list.innerHTML = filtered.length ? filtered.map(function (c) {
        var factsHtml = c.facts.length ? ('<ul style="padding-left:18px;font-size:13.5px;margin:8px 0 0;color:var(--ink-2);">' + c.facts.map(function (f) { return "<li>" + esc(f) + "</li>"; }).join("") + "</ul>") : "";
        var linksHtml = c.links.length ? ('<div style="display:flex;gap:8px;flex-wrap:wrap;margin-top:10px;">' + c.links.map(function (src) {
          var ext = src.kind === "external" || src.url.indexOf("http") === 0;
          return '<a class="btn btn-sm" href="' + esc(src.url) + '"' + (ext ? ' target="_blank" rel="noopener noreferrer"' : "") + ">" + esc(src.label) + (ext ? " &#8599;" : " &rarr;") + "</a>";
        }).join("") + "</div>") : "";
        return (
          '<article class="card">' +
          '  <div style="display:flex;gap:6px;align-items:center;flex-wrap:wrap;margin-bottom:6px;">' +
          '    <span class="' + c.badgeCls + '">' + esc(c.badgeTxt) + "</span>" +
          (c.extUrl ? '    <a class="ext-badge" href="' + esc(c.extUrl) + '" target="_blank" rel="noopener noreferrer">' + esc(c.extLbl) + " &#8599;</a>" : "") +
          '    <span class="badge badge-neutral">' + esc(c.tagLbl) + "</span>" +
          "  </div>" +
          '  <h3 style="font-size:1rem;">' + (c.sourceType === "outside" ? "&ldquo;" + esc(c.title) + "&rdquo;" : esc(c.title)) + "</h3>" +
          '  <p style="font-size:13.5px;margin-bottom:0;">' + esc(c.summary) + "</p>" +
          factsHtml +
          linksHtml +
          "</article>"
        );
      }).join("") : '<div class="card text-muted">No fact-checks match this search or filter.</div>';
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
          return "<tr><td>" + (ext ? '<span class="ext-badge">Official &#8599;</span>' : '<span class="int-badge">Review</span>') + '</td><td><span class="badge badge-info">' + esc(s.category) + "</span></td><td><strong>" + esc(s.title) + '</strong></td><td class="text-muted">' + esc(s.ref) + '</td><td><a href="' + esc(s.url) + '"' + (ext ? ' target="_blank" rel="noopener noreferrer"' : "") + ">" + (ext ? "Open &#8599;" : "Read &rarr;") + "</a></td></tr>";
        }).join("") + "</tbody>";
    }

    document.getElementById("fc-r-search").addEventListener("input", function (e) { STATE.rQuery = e.target.value; renderFactChecks(); });
    document.getElementById("fc-s-search").addEventListener("input", function (e) { STATE.sQuery = e.target.value; renderSources(); });

    renderFactChecks();
    renderSources();
  }

  /* ================= PAGE 6: FAQ & BOARD Q&A ================= */
  function initActionPage() {
    var data = window.TTSD_DATA;
    mountQaAccordion(data.scripts.qa_rebuttals, "act-qa-list", "act-qa-search", "act-qa-toggle-all");
  }

  /* ================= PAGE 7: ONE EVIDENCE & DOWNLOADS PAGE ================= */
  function initReportsPage() {
    var data = window.TTSD_DATA;
    var STATE = { tab: "", figFilter: "All", manCat: "all", manQuery: "" };

    function setTab(tabKey) {
      STATE.tab = tabKey;
      var tabs = [
        { id: "provenance", lbl: data.manifest_summary.total_files + " Public Sources" },
        { id: "datapack", lbl: data.data_pack.length + " CSV/JSON Files" },
        { id: "figures", lbl: data.figures.length + " Charts" },
        { id: "reports", lbl: "Written Archive (" + data.reports_catalog.length + ")" }
      ];
      var pWrap = document.getElementById("ev-lib-pills");
      if (pWrap) {
        pWrap.innerHTML = tabs.map(function (t) {
          return '<button type="button" class="pill-btn' + (STATE.tab === t.id ? " active" : "") + '" data-evtab="' + t.id + '">' + esc(t.lbl) + "</button>";
        }).join("");
        pWrap.querySelectorAll("button").forEach(function (b) {
          b.addEventListener("click", function () {
            var k = b.getAttribute("data-evtab");
            setTab(STATE.tab === k ? "" : k);
          });
        });
      }
      tabs.forEach(function (t) {
        var panel = document.getElementById("ev-panel-" + t.id);
        if (panel) panel.classList.toggle("hidden", STATE.tab !== t.id);
      });
    }

    function syncTabFromHash() {
      var h = (window.location.hash || "").replace(/^#/, "");
      if (h === "datapack" || h === "provenance" || h === "figures" || h === "reports") {
        setTab(h);
        var el = document.getElementById(h);
        if (el) setTimeout(function () { el.scrollIntoView({ behavior: "auto", block: "start" }); }, 20);
      }
    }

    document.getElementById("ev-reports-table").innerHTML =
      "<thead><tr><th>Report</th><th>Focus</th><th>Summary</th><th>Open</th></tr></thead><tbody>" +
      data.reports_catalog.map(function (r) {
        return (
          "<tr><td><strong>" + esc(r.title) + "</strong></td>" +
          '<td><span class="badge badge-info">' + esc(r.tag) + "</span></td>" +
          '<td class="text-muted">' + esc(r.summary) + "</td>" +
          '<td style="white-space:nowrap;"><a class="btn btn-sm" href="' + esc(r.path) + '">Read</a> <a href="' + esc(r.raw_path) + '" download style="font-size:12px;color:var(--muted);margin-left:6px;">.md</a></td></tr>'
        );
      }).join("") +
      "</tbody>";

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

    document.getElementById("ev-manifest-search").addEventListener("input", function (e) { STATE.manQuery = e.target.value; renderManifest(); });
    window.addEventListener("hashchange", syncTabFromHash);
    renderFacilityComparisonTable();
    renderFigures();
    renderManifest();
    setTab("");
    syncTabFromHash();
  }

  function boot() {
    renderHeaderFooter();
    ensureOverlays();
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
