/* Judge mode: two-phone simulation. No network calls, no real emails. */
(function () {
  "use strict";

  var reduceMotion = window.matchMedia && window.matchMedia("(prefers-reduced-motion: reduce)").matches;

  var DATA = {
    marko: {
      name: "Marko",
      scam: "Hi Grandma, it's Marko. I urgently need €300 sent to account 160-1234567890123-12. Don't tell mom.",
      amount: "€300",
      account: "160-1234567890123-12",
      question: "Is this really you?",
      noAnswer: "Still not confirmed. Call Marko on his old number."
    },
    unclear: {
      name: "Marko",
      scam: "Grandma, it's me. I need money urgently, please don't tell anyone.",
      amount: "€300",
      account: "160-1234567890123-12",
      question: "Is this really you?",
      noAnswer: "Still not confirmed. Call Marko on his old number."
    }
  };

  var grandmaScreen = document.getElementById("grandma-screen");
  var kidScreen = document.getElementById("grandson-screen");
  var grandmaEl = document.getElementById("grandma-messages");
  var kidEl = document.getElementById("grandson-content");
  var hintEl = document.getElementById("hint");
  var vaccineEl = document.getElementById("vaccine-note");
  var resetBtn = document.getElementById("btn-reset");
  var btnMarko = document.getElementById("scenario-marko");
  var btnUnclear = document.getElementById("scenario-unclear");

  var current = "marko";
  var resolved = false;
  var timers = [];

  function el(tag, className, text) {
    var node = document.createElement(tag);
    if (className) { node.className = className; }
    if (text !== undefined) { node.textContent = text; }
    return node;
  }

  function bubble(kind, who, text) {
    var b = el("div", "bubble " + kind);
    if (who) { b.appendChild(el("span", "who", who)); }
    b.appendChild(document.createTextNode(text));
    return b;
  }

  function scrollBottom(screen) {
    screen.scrollTop = screen.scrollHeight;
  }

  function focusQuietly(node) {
    node.tabIndex = -1;
    node.focus({ preventScroll: true });
  }

  function addGrandma(kind, who, text) {
    var node = bubble(kind, who, text);
    grandmaEl.appendChild(node);
    scrollBottom(grandmaScreen);
    return node;
  }

  function clearTimers() {
    timers.forEach(function (t) { clearTimeout(t); });
    timers = [];
  }

  function later(fn, ms) {
    timers.push(setTimeout(fn, reduceMotion ? 0 : ms));
  }

  function setHint(text) { hintEl.textContent = text; }

