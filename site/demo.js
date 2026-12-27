(function () {
  "use strict";
  var $ = function (id) { return document.getElementById(id); };
  var limit = 3, chosen = 2, answered = false, shelf = $("shelf"), pins = $("pins"), panel = $("case"), touched = false;
  var colors = ["#0b6e5a", "#d98e2b", "#3b7ea1", "#b5533c", "#5c8f3e", "#7a5aa6"], heights = [210, 178, 230, 194, 218, 186];

  function books(n) { return n === 1 ? "[[1 book||1 livro]]" : n + " [[books||livros]]"; }
  function tests() {
    var list = [
      { title: "[[The first book||O primeiro livro]]", steps: ["[[Sign in as a member with no loans.||Entre como sócio sem empréstimos.]]", "[[Borrow one book.||Pegue um livro emprestado.]]"], expect: "[[The loan is accepted and the member has 1 book.||O empréstimo é aceito e o sócio fica com 1 livro.]]" },
      { title: "[[Exactly at the limit||Exatamente no limite]]", steps: ["[[Sign in as a member who has||Entre como sócio que tem]] " + books(limit - 1) + ".", "[[Borrow one more.||Pegue mais um.]]"], expect: "[[The loan is accepted and the member has||O empréstimo é aceito e o sócio fica com]] " + books(limit) + "." },
      { title: "[[One past the limit||Um além do limite]]", steps: ["[[Sign in as a member who has||Entre como sócio que tem]] " + books(limit) + ".", "[[Try to borrow one more.||Tente pegar mais um.]]", "[[Open the list of loans again.||Abra a lista de empréstimos de novo.]]"], expect: "[[The loan is refused and the member still has||O empréstimo é recusado e o sócio continua com]] " + books(limit) + "." }
    ];
    if (limit === 1) list.splice(0, 1);
    list.push(answered
      ? { title: "[[A member with a late book||Sócio com livro atrasado]]", steps: ["[[Sign in as a member whose book is late.||Entre como sócio com um livro atrasado.]]", "[[Try to borrow another.||Tente pegar outro.]]"], expect: "[[The loan is refused until the late book is back.||O empréstimo é recusado até o livro atrasado voltar.]]", from: "[[Rule: your answer, recorded with the suite||Regra: sua resposta, registrada com a suíte]]" }
      : { title: "[[A member with a late book||Sócio com livro atrasado]]", ask: "[[Can someone with a late book borrow another one? The rule does not say, so the test waits instead of guessing.||Quem está com um livro atrasado pode pegar outro? A regra não diz, então o teste espera em vez de supor.]]" });
    return list;
  }
  function element(tag, text, name) { var e = document.createElement(tag); if (text) e.textContent = text; if (name) e.className = name; return e; }

  function drawShelf(added) {
    shelf.textContent = "";
    for (var i = 0; i <= limit; i++) {
      var book = element("div", "", i === limit ? "book over" : "book");
      book.style.setProperty("--h", heights[i % 6] * (innerWidth < 700 ? 0.75 : 1) + "px");
      book.style.setProperty("--c", colors[i % 6]);
      book.style.setProperty("--i", added === undefined ? i : 0);
      if (added !== undefined && i !== added) book.style.animation = "none";
      shelf.appendChild(book);
    }
    var line = element("div", "", "limit");
    line.appendChild(element("span", "[[limit||limite]]"));
    shelf.appendChild(line);
    var last = shelf.children[limit - 1];
    line.style.left = last.offsetLeft + last.offsetWidth + 14 + "px";
    $("limit").textContent = limit;
    $("less").disabled = limit === 1;
    $("more").disabled = limit === 6;
  }
  function drawTests(fresh) {
    var list = tests();
    if (chosen >= list.length) chosen = list.length - 1;
    pins.textContent = "";
    list.forEach(function (test, i) {
      var pin = element("button", test.title, (test.ask ? "q" : "") + (fresh ? " fresh" : ""));
      pin.type = "button";
      pin.setAttribute("aria-pressed", i === chosen);
      pin.addEventListener("click", function () { touched = true; chosen = i; drawTests(); pins.children[i].focus(); });
      pins.appendChild(pin);
    });
    var test = list[chosen];
    panel.textContent = "";
    panel.appendChild(element("h2", test.title));
    if (test.ask) {
      panel.appendChild(element("p", test.ask));
      var button = element("button", "[[Answer: no, the late book comes first||Responder: não, primeiro o atrasado]]");
      button.type = "button";
      button.addEventListener("click", function () { touched = true; answered = true; drawTests(true); pins.children[chosen].focus(); });
      panel.appendChild(button);
      return;
    }
    var steps = element("ol");
    test.steps.forEach(function (s) { steps.appendChild(element("li", s)); });
    panel.appendChild(steps);
    panel.appendChild(element("p", test.expect, "expect"));
    panel.appendChild(element("p", test.from || "[[Rule: up to||Regra: até]] " + books(limit) + " [[at the same time||ao mesmo tempo]]", "from"));
  }
  function change(by) { limit += by; drawShelf(by > 0 ? limit - 1 : limit); drawTests(); }
  $("less").addEventListener("click", function () { touched = true; change(-1); });
  $("more").addEventListener("click", function () { touched = true; change(1); });
  addEventListener("resize", function () { drawShelf(-1); });

  drawShelf();
  drawTests(true);
  /* once, on arrival: the rule changes and the tests move with it */
  if (matchMedia("(prefers-reduced-motion: reduce)").matches) return;
  [function () { change(1); }, function () { change(1); }, function () { chosen = 3; drawTests(); }].forEach(function (act, i) {
    setTimeout(function () { if (!touched) act(); }, 2200 + i * 1700);
  });
})();
