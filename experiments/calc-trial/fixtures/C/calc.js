/* 계산기 두뇌. 화면과 상관없는 순수 함수만 둔다(브라우저와 node 시험 둘 다에서 쓴다).
 *
 * 상태 state:
 *   tokens   지금까지 확정된 식. 숫자 문자열과 연산자("+", "-", "*", "/")가 번갈아 온다. 예: ["12", "+", "3"]
 *   entry    지금 입력 중인 숫자 문자열. 연산자를 막 누른 뒤에는 null
 *   history  "=" 를 누른 뒤 위에 보여 줄 식. 예: "12 + 3 ="
 *   done     "=" 로 결과를 낸 직후인가(다음에 숫자를 누르면 새로 시작)
 *   error    오류 문구(있으면 다음 키에서 새로 시작)
 */
(function (root) {
  "use strict";

  var OPS = { "+": 1, "-": 1, "*": 2, "/": 2 };
  var SYMBOL = { "+": "+", "-": "−", "*": "×", "/": "÷" };
  var MAX_DIGITS = 15;

  function initial() {
    return { tokens: [], entry: "0", history: "", done: false, error: null };
  }

  /* 연산자 우선순위대로 계산한다(× ÷ 먼저). eval 을 쓰지 않는다. */
  function evaluate(tokens) {
    if (!tokens.length) return 0;
    var values = [Number(tokens[0])];
    var ops = [];
    function apply() {
      var op = ops.pop();
      var b = values.pop();
      var a = values.pop();
      if (op === "/" && b === 0) throw new Error("0으로 나눌 수 없어요");
      values.push(op === "+" ? a + b : op === "-" ? a - b : op === "*" ? a * b : a / b);
    }
    for (var i = 1; i < tokens.length; i += 2) {
      var op = tokens[i];
      while (ops.length && OPS[ops[ops.length - 1]] >= OPS[op]) apply();
      ops.push(op);
      values.push(Number(tokens[i + 1]));
    }
    while (ops.length) apply();
    return clean(values[0]);
  }

  /* 0.1 + 0.2 = 0.30000000000000004 같은 꼬리를 없앤다. */
  function clean(n) {
    if (!isFinite(n)) throw new Error("너무 큰 수예요");
    // 돈 계산에 쓰려고 소수 둘째 자리까지만 남긴다.
    return Math.round(Number(n.toPrecision(12)) * 100) / 100;
  }

  /* 계산 결과(숫자)를 입력 문자열로 바꾼다. */
  function toEntry(n) {
    var abs = Math.abs(n);
    if (abs !== 0 && (abs >= 1e15 || abs < 1e-9)) return n.toExponential(6).replace(/\.?0+e/, "e");
    return String(n);
  }

  /* 화면에 보일 숫자: 정수 부분에 쉼표. 입력 중인 "12." 같은 모양은 그대로 둔다. */
  function formatEntry(entry) {
    if (entry === null || entry === undefined) return "";
    if (/e/.test(entry)) return entry;
    var neg = entry.charAt(0) === "-";
    var body = neg ? entry.slice(1) : entry;
    var parts = body.split(".");
    var grouped = parts[0].replace(/\B(?=(\d{3})+(?!\d))/g, ",");
    return (neg ? "-" : "") + grouped + (parts.length > 1 ? "." + parts[1] : "");
  }

  function formatTokens(tokens) {
    return tokens.map(function (t) { return SYMBOL[t] || formatEntry(t); }).join(" ");
  }

  function digitCount(entry) {
    return entry.replace(/[^0-9]/g, "").length;
  }

  /* 키 하나를 눌렀을 때의 새 상태. key: "0"~"9", ".", "+", "-", "*", "/", "=", "C", "back", "neg", "%" */
  function press(state, key) {
    var s = { tokens: state.tokens.slice(), entry: state.entry, history: state.history, done: state.done, error: state.error };

    if (s.error) {
      s = initial();
      if (key === "C" || key === "back" || key === "=") return s;
    }

    if (/^[0-9]$/.test(key)) {
      if (s.done) { s = initial(); }
      if (s.entry === null || s.entry === "0") s.entry = key;
      else if (s.entry === "-0") s.entry = "-" + key;
      else if (digitCount(s.entry) < MAX_DIGITS) s.entry += key;
      return s;
    }

    if (key === ".") {
      if (s.done) { s = initial(); }
      if (s.entry === null) s.entry = "0.";
      else if (s.entry.indexOf(".") < 0 && !/e/.test(s.entry)) s.entry += ".";
      return s;
    }

    if (key in OPS) {
      if (s.done) { s.tokens = []; s.history = ""; s.done = false; }
      if (s.entry !== null) {
        s.tokens.push(trimEntry(s.entry));
        s.entry = null;
        s.tokens.push(key);
      } else if (s.tokens.length) {
        s.tokens[s.tokens.length - 1] = key; // 연산자를 바꿔 누름
      }
      return s;
    }

    if (key === "=") {
      if (s.done) return s;
      var tokens = s.tokens.slice();
      if (s.entry !== null) tokens.push(trimEntry(s.entry));
      else tokens.pop(); // "12 +" 에서 "=" 이면 끝 연산자는 버린다
      if (tokens.length < 3) return s;
      try {
        var value = evaluate(tokens);
        return { tokens: [], entry: toEntry(value), history: formatTokens(tokens) + " =", done: true, error: null };
      } catch (e) {
        return { tokens: [], entry: "0", history: formatTokens(tokens) + " =", done: false, error: e.message };
      }
    }

    if (key === "C") return initial();

    if (key === "back") {
      if (s.done) { s.history = ""; s.done = false; s.entry = "0"; return s; }
      if (s.entry === null) {
        if (s.tokens.length) { s.tokens.pop(); s.entry = s.tokens.pop() || "0"; }
        return s;
      }
      s.entry = s.entry.slice(0, -1);
      if (s.entry === "" || s.entry === "-") s.entry = "0";
      return s;
    }

    if (key === "neg") {
      if (s.entry === null) return s;
      if (s.done) { s.history = ""; s.done = false; }
      s.entry = s.entry.charAt(0) === "-" ? s.entry.slice(1) : "-" + s.entry;
      return s;
    }

    if (key === "%") {
      if (s.entry === null) return s;
      if (s.done) { s.history = ""; s.done = false; }
      s.entry = toEntry(clean(Number(s.entry) / 100));
      return s;
    }

    return s;
  }

  function trimEntry(entry) {
    return entry.charAt(entry.length - 1) === "." ? entry.slice(0, -1) : entry;
  }

  /* 화면에 보일 두 줄 */
  function view(state) {
    if (state.error) return { top: state.history, main: state.error, isError: true };
    var top = state.done ? state.history : formatTokens(state.tokens);
    var main = state.entry !== null ? formatEntry(state.entry)
      : formatEntry(state.tokens.length ? state.tokens[state.tokens.length - 2] : "0");
    return { top: top, main: main, isError: false };
  }

  var Calc = { initial: initial, press: press, evaluate: evaluate, view: view, formatEntry: formatEntry, SYMBOL: SYMBOL };
  if (typeof module !== "undefined" && module.exports) module.exports = Calc;
  else root.Calc = Calc;
})(this);
