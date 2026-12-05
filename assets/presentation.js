(() => {
  "use strict";
  const pages = Array.from(document.querySelectorAll(".stage > .slide"));
  const menu = document.querySelector(".chapter-menu select");
  const previous = document.querySelector("#previous");
  const next = document.querySelector("#next");
  const progress = document.querySelector("progress");
  const counter = document.querySelector("#counter");
  const fit = (n, min, max) => Math.max(min, Math.min(n, max));

  function paintPlot(figure) {
    if (figure.closest(".slide").hidden) return;
    const canvas = figure.querySelector("canvas");
    const points = JSON.parse(figure.dataset.points);
    const index = Number(figure.querySelector("input").value);
    const [selectedX, selectedY] = points[index];
    const [xlabel, ylabel] = Array.from(figure.querySelectorAll("th"), th => th.dataset.label ?? th.textContent);
    figure.querySelector("output").textContent = xlabel + " = " + selectedX + "　·　" + ylabel + " = " + selectedY;
    const width = Math.max(100, canvas.clientWidth), height = canvas.clientHeight;
    const ratio = window.devicePixelRatio || 1;
    canvas.width = width * ratio;
    canvas.height = height * ratio;
    const ctx = canvas.getContext("2d");
    ctx.scale(ratio, ratio);
    const xs = points.map(p => p[0]), ys = points.map(p => p[1]);
    const xMin = Math.min(...xs), xMax = Math.max(...xs), yMin = Math.min(...ys), yMax = Math.max(...ys);
    const left = 60, right = width - 23, top = 28, bottom = height - 48;
    const px = x => left + (right - left) * (x - xMin) / (xMax - xMin || 1);
    const py = y => bottom - (bottom - top) * (y - yMin) / (yMax - yMin || 1);
    const label = n => Number(n.toPrecision(3)).toString();
    ctx.font = "12px system-ui, sans-serif";
    ctx.fillStyle = "#35474e";
    if (!figure.querySelector(".plot-area")) {
      ctx.fillText(ylabel, 8, 16);
      ctx.textAlign = "right";
      ctx.fillText(xlabel, width - 8, height - 5);
    }
    for (let i = 0; i <= 4; i++) {
      const y = yMin + (yMax - yMin) * i / 4, x = xMin + (xMax - xMin) * i / 4;
      ctx.strokeStyle = "#d7e0e2"; ctx.beginPath(); ctx.moveTo(left, py(y)); ctx.lineTo(right, py(y)); ctx.stroke();
      ctx.textAlign = "right"; ctx.fillText(label(y), left - 5, py(y) + 4);
      ctx.textAlign = "center"; ctx.fillText(label(x), px(x), bottom + 18);
    }
    ctx.strokeStyle = getComputedStyle(document.querySelector(".lesson-deck")).getPropertyValue("--accent").trim() || "#b7433f";
    ctx.lineWidth = 2.6; ctx.beginPath();
    points.forEach(([x, y], i) => i === 0 ? ctx.moveTo(px(x), py(y)) : ctx.lineTo(px(x), py(y)));
    ctx.stroke();
    const accent = ctx.strokeStyle;
    points.forEach(([x, y], i) => {
      if (i === index) return;
      ctx.fillStyle = "#ffffff";
      ctx.strokeStyle = accent;
      ctx.lineWidth = 1.8;
      ctx.beginPath(); ctx.arc(px(x), py(y), 3.6, 0, 2 * Math.PI); ctx.fill(); ctx.stroke();
    });
    ctx.fillStyle = accent; ctx.beginPath(); ctx.arc(px(selectedX), py(selectedY), 6, 0, 2 * Math.PI); ctx.fill();
  }
  document.querySelectorAll(".data-plot").forEach(figure => {
    figure.querySelector("input").addEventListener("input", () => paintPlot(figure));
    new ResizeObserver(() => paintPlot(figure)).observe(figure.querySelector("canvas"));
  });

  // Ghost-to-visible step derivation (numerical-methods equation-stage pattern)
  document.querySelectorAll(".derivation").forEach(panel => {
    const steps = Array.from(panel.querySelectorAll(".equation-line"));
    const advance = panel.querySelector("[data-step]");
    const revealAll = panel.querySelector("[data-all]");
    const restart = panel.querySelector("[data-rewind]");
    const status = panel.querySelector("[data-progress-text]");
    let visibleCount = 1;
    function reveal(count) {
      visibleCount = fit(count, 1, steps.length);
      steps.forEach((step, i) => {
        step.classList.toggle("is-visible", i < visibleCount);
      });
      if (advance) advance.disabled = visibleCount === steps.length;
      if (revealAll) revealAll.disabled = visibleCount === steps.length;
      if (restart) restart.disabled = visibleCount === 1;
      if (status) status.textContent = `${visibleCount} / ${steps.length}`;
    }
    if (advance) advance.addEventListener("click", () => reveal(visibleCount + 1));
    if (revealAll) revealAll.addEventListener("click", () => reveal(steps.length));
    if (restart) restart.addEventListener("click", () => reveal(1));
    reveal(1);
  });

  document.querySelectorAll(".knowledge-check").forEach(form => {
    form.addEventListener("submit", event => {
      event.preventDefault();
      const input = form.elements.value;
      const text = input.value.trim().replaceAll("−", "-");
      const value = Number(text);
      const answer = Number(form.dataset.answer), tolerance = Number(form.dataset.tolerance);
      const correct = text !== "" && Number.isFinite(value) && Math.abs(value - answer) <= tolerance + Number.EPSILON * Math.max(1, Math.abs(answer)) * 4;
      const feedback = form.querySelector("[role=status]");
      feedback.dataset.state = correct ? "correct" : "incorrect";
      feedback.textContent = correct ? "答对了。" + form.dataset.explanation : "再算一次。" + form.dataset.hint;
    });
    form.elements.value.addEventListener("input", () => { form.querySelector("[role=status]").textContent = ""; });
  });

  function current() {
    const match = /^#(?:slide-)?(\d+)$/.exec(location.hash);
    return match ? fit(Number(match[1]), 1, pages.length) - 1 : 0;
  }
  function show() {
    const index = current();
    pages.forEach((page, i) => {
      const active = i === index;
      page.hidden = !active;
      page.classList.toggle("is-active", active);
      if (active) page.scrollTop = 0;
    });
    menu.selectedIndex = index;
    progress.value = index + 1;
    counter.textContent = (index + 1) + " / " + pages.length;
    previous.disabled = index === 0;
    next.disabled = index === pages.length - 1;
    if (pages[index].querySelector(".workbench") || pages[index].querySelector(".data-plot")) {
      requestAnimationFrame(() => window.dispatchEvent(new Event("resize")));
    }
  }
  function go(index) {
    const hash = "#" + String(fit(index, 0, pages.length - 1) + 1);
    if (location.hash === hash) return;
    history.replaceState(null, "", hash);
    show();
    window.scrollTo(0, 0);
  }
  document.querySelectorAll('.mast nav a[href^="#"]').forEach(link => {
    link.addEventListener("click", event => {
      const m = /^#(\d+)$/.exec(link.getAttribute("href") || "");
      if (!m) return;
      event.preventDefault();
      go(Number(m[1]) - 1);
    });
  });
  const overview = document.querySelector("#slide-overview");
  if (overview) {
    document.querySelector("#overview").addEventListener("click", () => {
      overview.querySelector("[aria-current]")?.removeAttribute("aria-current");
      const active = overview.querySelector(`[data-jump="${current() + 1}"]`);
      active.setAttribute("aria-current", "page");
      overview.showModal();
      active.focus();
    });
    overview.querySelector("[data-close]").addEventListener("click", () => overview.close());
    overview.addEventListener("click", event => {
      const card = event.target.closest("[data-jump]");
      if (card) {
        overview.close();
        go(Number(card.dataset.jump) - 1);
      } else if (event.target === overview) {
        const { left, top, right, bottom } = overview.getBoundingClientRect();
        if (event.clientX < left || event.clientX > right || event.clientY < top || event.clientY > bottom) overview.close();
      }
    });
  }
  menu.addEventListener("change", () => go(menu.selectedIndex));
  previous.addEventListener("click", () => go(current() - 1));
  next.addEventListener("click", () => go(current() + 1));
  document.addEventListener("keydown", event => {
    if (overview?.open) return;
    if (event.ctrlKey || event.metaKey || event.altKey || event.shiftKey || event.target.closest("input,select,textarea,[contenteditable=true]")) return;
    if (event.key === " " && event.target.closest("button,a,summary")) return;
    const targets = { ArrowLeft: current() - 1, ArrowRight: current() + 1, PageUp: current() - 1, PageDown: current() + 1, Home: 0, End: pages.length - 1, " ": current() + 1 };
    if (Object.hasOwn(targets, event.key)) { event.preventDefault(); go(targets[event.key]); }
  });
  let start;
  const stage = document.querySelector(".stage");
  stage.addEventListener("touchstart", e => {
    start = e.target.closest("input,button,canvas,select,a,summary") ? null : e.touches[0];
  }, { passive: true });
  stage.addEventListener("touchend", e => {
    if (!start) return;
    const dx = e.changedTouches[0].clientX - start.clientX, dy = e.changedTouches[0].clientY - start.clientY;
    if (Math.abs(dx) > 75 && Math.abs(dy) < Math.abs(dx) * .45) go(current() + (dx < 0 ? 1 : -1));
    start = null;
  });
  const fullscreen = document.querySelector("#fullscreen");
  fullscreen.hidden = !document.fullscreenEnabled;
  fullscreen.addEventListener("click", () => document.fullscreenElement ? document.exitFullscreen() : document.documentElement.requestFullscreen());
  document.addEventListener("fullscreenchange", () => {
    const label = document.fullscreenElement ? "退出全屏" : "全屏";
    fullscreen.setAttribute("aria-label", label);
    fullscreen.title = label;
    fullscreen.setAttribute("aria-pressed", String(Boolean(document.fullscreenElement)));
    if (!fullscreen.firstElementChild) fullscreen.textContent = label;
  });
  window.addEventListener("hashchange", () => { show(); window.scrollTo(0, 0); });
  show();
})();
