(function () {
  // ---- Bootstrap styling for Django-rendered form widgets
  document.querySelectorAll("form.dj input, form.dj select, form.dj textarea").forEach(function (el) {
    var t = (el.getAttribute("type") || "").toLowerCase();
    if (["checkbox", "radio", "hidden", "submit"].indexOf(t) !== -1) { if (t === "checkbox" || t === "radio") el.classList.add("form-check-input"); return; }
    el.classList.add(el.tagName === "SELECT" ? "form-select" : "form-control");
  });

  // ---- Dark mode + font size (accessibility)
  var root = document.documentElement;
  var themeBtn = document.getElementById("theme-toggle");
  if (themeBtn) themeBtn.addEventListener("click", function () {
    var next = root.getAttribute("data-bs-theme") === "dark" ? "light" : "dark";
    root.setAttribute("data-bs-theme", next);
    try { localStorage.setItem("sc-theme", next); } catch (e) {}
  });
  function changeFont(delta) {
    var cur = parseFloat(getComputedStyle(root).fontSize) || 16;
    var next = Math.max(13, Math.min(22, cur + delta));
    root.style.fontSize = next + "px";
    try { localStorage.setItem("sc-font", next); } catch (e) {}
  }
  var up = document.getElementById("font-up"), down = document.getElementById("font-down");
  if (up) up.addEventListener("click", function () { changeFont(1); });
  if (down) down.addEventListener("click", function () { changeFont(-1); });

  // ---- Chatbot FAQ assistant
  var open = document.getElementById("chat-open"), box = document.getElementById("chat-box");
  var form = document.getElementById("chat-form"), log = document.getElementById("chat-log");
  if (open && box) {
    open.addEventListener("click", function () { box.classList.toggle("d-none"); });
    document.getElementById("chat-close").addEventListener("click", function () { box.classList.add("d-none"); });
    form.addEventListener("submit", function (e) {
      e.preventDefault();
      var input = document.getElementById("chat-input"), q = input.value.trim();
      if (!q) return;
      var u = document.createElement("div"); u.className = "chat-user"; u.textContent = q; log.appendChild(u);
      input.value = "";
      fetch(form.dataset.url + "?q=" + encodeURIComponent(q))
        .then(function (r) { return r.json(); })
        .then(function (d) {
          var b = document.createElement("div"); b.className = "chat-bot"; b.textContent = d.reply;
          if (d.link) { var a = document.createElement("a"); a.href = d.link; a.textContent = " Open"; b.appendChild(a); }
          log.appendChild(b); log.scrollTop = log.scrollHeight;
        });
    });
  }
})();
