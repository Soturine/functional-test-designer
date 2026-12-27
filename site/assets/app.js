(function () {
  "use strict";
  var root = document.documentElement, $ = function (s, c) { return Array.from((c || document).querySelectorAll(s)); };
  function save(key, value) { try { localStorage.setItem(key, value); } catch (e) { /* private mode */ } }
  function isDark() {
    return root.dataset.theme ? root.dataset.theme === "dark" : matchMedia("(prefers-color-scheme: dark)").matches;
  }
  var calm = matchMedia("(prefers-reduced-motion: reduce)");

  /* theme: the new one opens as a circle from the button */
  document.getElementById("theme").addEventListener("click", function (event) {
    var next = isDark() ? "light" : "dark", box = event.currentTarget.getBoundingClientRect();
    function apply() {
      root.dataset.theme = next;
      save("theme", next);
      $("iframe").forEach(frameTheme);
    }
    root.style.setProperty("--x", box.left + box.width / 2 + "px");
    root.style.setProperty("--y", box.top + box.height / 2 + "px");
    if (document.startViewTransition && !calm.matches) document.startViewTransition(apply); else apply();
  });
  function frameTheme(frame) {
    try { frame.contentDocument.documentElement.dataset.theme = isDark() ? "dark" : "light"; } catch (e) { /* not loaded */ }
  }

  /* a report with a language menu opens in the language of this page */
  function frameLanguage(frame) {
    var wanted = root.lang === "en" ? "English" : "Portugu\u00eas";
    $("select", frame.contentDocument).forEach(function (menu) {
      var option = Array.from(menu.options).find(function (o) { return o.text.indexOf(wanted) === 0; });
      if (!option) return;
      menu.value = option.value;
      menu.dispatchEvent(new Event("change", { bubbles: true }));
    });
  }

  $(".lang").forEach(function (link) {
    link.addEventListener("click", function () { save("lang", link.dataset.lang); link.href = link.href.split("#")[0] + location.hash; });
  });

  /* tabs: [role=tablist] with buttons that name their panel; arrows move, as people expect */
  $("[role=tablist]").forEach(function (list) {
    var tabs = $("[role=tab]", list);
    function pick(tab, focus) {
      tabs.forEach(function (t) {
        var on = t === tab;
        t.setAttribute("aria-selected", on);
        t.tabIndex = on ? 0 : -1;
        document.getElementById(t.getAttribute("aria-controls")).hidden = !on;
      });
      if (focus) tab.focus();
    }
    tabs.forEach(function (tab, i) {
      tab.addEventListener("click", function () { pick(tab); });
      tab.addEventListener("keydown", function (e) {
        var step = { ArrowRight: 1, ArrowDown: 1, ArrowLeft: -1, ArrowUp: -1 }[e.key];
        if (step) { e.preventDefault(); pick(tabs[(i + step + tabs.length) % tabs.length], true); }
      });
    });
    if (list.dataset.os !== undefined && !/Win/i.test(navigator.platform || "")) pick(tabs[1]); else pick(tabs[0]);
  });

  /* copy buttons */
  var toast = document.getElementById("toast"), timer;
  $("pre[data-copy]").forEach(function (pre) {
    var words = pre.dataset.copy.split("|"), button = document.createElement("button");
    button.type = "button"; button.className = "copy"; button.textContent = words[0];
    button.addEventListener("click", function () {
      navigator.clipboard.writeText(pre.querySelector("code").textContent.trim()).then(function () {
        button.textContent = toast.textContent = words[1];
        button.classList.add("done");
        clearTimeout(timer);
        timer = setTimeout(function () { button.textContent = words[0]; toast.textContent = ""; button.classList.remove("done"); }, 1800);
      });
    });
    pre.appendChild(button);
  });

  /* the real report loads when it is near, in the theme of this page */
  $("iframe[data-src]").forEach(function (frame) {
    frame.addEventListener("load", function () { frameTheme(frame); frameLanguage(frame); });
    new IntersectionObserver(function (seen, watch) {
      if (seen.some(function (s) { return s.isIntersecting; })) { frame.src = frame.dataset.src; watch.disconnect(); }
    }, { rootMargin: "600px" }).observe(frame);
  });

  /* the section being read */
  var links = $(".top nav a"), byId = {};
  links.forEach(function (a) { byId[a.hash.slice(1)] = a; });
  var spy = new IntersectionObserver(function (seen) {
    seen.forEach(function (s) { byId[s.target.id].classList.toggle("on", s.isIntersecting); });
  }, { rootMargin: "-45% 0px -50% 0px" });
  Object.keys(byId).forEach(function (id) { spy.observe(document.getElementById(id)); });

  /* steps light up as they are reached */
  var steps = new IntersectionObserver(function (seen) {
    seen.forEach(function (s) { if (s.isIntersecting) s.target.classList.add("reached"); });
  }, { rootMargin: "0px 0px -30% 0px" });
  $(".steps > li").forEach(function (li) { steps.observe(li); });
})();
