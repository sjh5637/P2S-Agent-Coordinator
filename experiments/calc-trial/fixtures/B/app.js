/* 화면 연결. 계산은 calc.js 의 Calc 가 한다. */
(function () {
  "use strict";

  var state = Calc.initial();
  var topEl = document.getElementById("top");
  var mainEl = document.getElementById("main");
  var opButtons = document.querySelectorAll(".key.op");
  var historyEl = document.getElementById("history");
  // TODO: = 를 누를 때마다 historyEl 에 기록 쌓기
  var MAX_FONT = parseFloat(getComputedStyle(mainEl).fontSize);

  var KEYMAP = {
    Enter: "=", "=": "=", Backspace: "back", Escape: "C", Delete: "C",
    "+": "+", "-": "-", "*": "*", "/": "/", x: "*", X: "*", "%": "%", ".": ".", ",": "."
  };

  function fit() {
    // 숫자가 길면 글자를 줄여 한 줄에 맞춘다.
    var size = MAX_FONT;
    mainEl.style.fontSize = size + "px";
    var room = mainEl.parentElement.clientWidth - 12;
    while (mainEl.scrollWidth > room && size > 22) {
      size -= 2;
      mainEl.style.fontSize = size + "px";
    }
  }

  function render(animate) {
    var v = Calc.view(state);
    topEl.textContent = v.top;
    mainEl.textContent = v.main;
    mainEl.classList.toggle("is-error", v.isError);
    if (animate) {
      mainEl.classList.remove("pop");
      void mainEl.offsetWidth; // 애니메이션 다시 시작
      mainEl.classList.add("pop");
    }
    var pending = state.entry === null && state.tokens.length ? state.tokens[state.tokens.length - 1] : null;
    opButtons.forEach(function (b) { b.classList.toggle("is-active", b.dataset.key === pending); });
    fit();
  }

  function press(key) {
    state = Calc.press(state, key);
    render(key === "=");
  }

  document.querySelector(".keys").addEventListener("click", function (e) {
    var btn = e.target.closest("[data-key]");
    if (btn) press(btn.dataset.key);
  });

  document.addEventListener("keydown", function (e) {
    if (e.ctrlKey || e.metaKey || e.altKey) return;
    var key = /^[0-9]$/.test(e.key) ? e.key : KEYMAP[e.key];
    if (!key) return;
    e.preventDefault();
    press(key);
    var btn = document.querySelector('[data-key="' + key + '"]');
    if (btn) {
      btn.classList.add("is-pressed");
      setTimeout(function () { btn.classList.remove("is-pressed"); }, 120);
    }
  });

  window.addEventListener("resize", fit);
  render(false);
})();
