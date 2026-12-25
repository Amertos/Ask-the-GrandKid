/* Judge mode: two-phone simulation. No network calls, no real emails. */
(function () {
  "use strict";

  var reduceMotion = window.matchMedia && window.matchMedia("(prefers-reduced-motion: reduce)").matches;

  // 🥚 Press X to doubt. (L.A. Noire)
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

  function setScenario(name) {
    current = name;
    btnMarko.classList.toggle("active", name === "marko");
    btnMarko.setAttribute("aria-pressed", name === "marko" ? "true" : "false");
    btnUnclear.classList.toggle("active", name === "unclear");
    btnUnclear.setAttribute("aria-pressed", name === "unclear" ? "true" : "false");
    reset();
  }

  function reset() {
    clearTimers();
    resolved = false;
    var d = DATA[current];
    grandmaEl.textContent = "";
    kidEl.textContent = "";
    vaccineEl.hidden = true;
    vaccineEl.textContent = "";
    grandmaScreen.scrollTop = 0;
    kidScreen.scrollTop = 0;

    if (current === "marko") {
      addGrandma("incoming", "Suspicious message on Grandma's phone", d.scam);
      addGrandma("agent", "Ask the Grandkid", "Grandma forwards it to the agent. No app needed.");
      setHint("Try it: on Marko's phone, press “No, it wasn't me”.");
      showKidCard(d, false);
    } else {
      addGrandma("incoming", "Suspicious message on Grandma's phone", d.scam);
      addGrandma("agent", "Ask the Grandkid", "No name in the message. The agent does not guess.");
      addGrandma("agent", "Ask the Grandkid", "Who do you think this looks like?");
      var replyBtn = el("button", "btn secondary", "Grandma replies: “Marko”");
      replyBtn.type = "button";
      replyBtn.addEventListener("click", function () {
        replyBtn.disabled = true;
        addGrandma("incoming", "Grandma", "Marko");
        showKidCard(d, true);
        setHint("Now on Marko's phone, press “No, it wasn't me” or confirm with “Yes, it's me”.");
      });
      kidEl.appendChild(el("p", "waiting", "Waiting for Grandma's answer…"));
      kidEl.appendChild(replyBtn);
      setHint("Try it: on Grandma's phone, press “Grandma replies: Marko”.");
    }
  }

  function showKidCard(d, focusNo) {
    kidEl.textContent = "";

    kidEl.appendChild(el("h3", null, "We ask the real grandkid"));
    kidEl.appendChild(el("p", "phone-meta", "From: Ask the Grandkid"));
    var q = el("div", "bubble agent");
    q.appendChild(el("span", "who", "Ask the Grandkid"));
    q.appendChild(document.createTextNode("Grandma got a message that claims to be from you. " + d.question));
    kidEl.appendChild(q);

    var quote = el("blockquote", "bubble incoming", d.scam);
    kidEl.appendChild(quote);

    var meta = el("div", "phone-meta");
    meta.appendChild(el("strong", null, "Amount:"));
    meta.appendChild(document.createTextNode(" " + d.amount));
    kidEl.appendChild(meta);

    var meta2 = el("div", "phone-meta");
    meta2.appendChild(el("strong", null, "Account:"));
    meta2.appendChild(document.createTextNode(" " + d.account));
    kidEl.appendChild(meta2);

    var checkRow = el("div", "checkbox-row");
    var check = document.createElement("input");
    check.type = "checkbox";
    check.id = "judge-confirm";
    var checkLabel = el("label", null, "I confirm this amount and this account are mine.");
    checkLabel.htmlFor = "judge-confirm";
    checkRow.appendChild(check);
    checkRow.appendChild(checkLabel);
    kidEl.appendChild(checkRow);

    var actions = el("div", "kid-actions");

    var yesBtn = el("button", "btn yes", "Yes, it's me");
    yesBtn.type = "button";
    yesBtn.disabled = true;
    yesBtn.id = "btn-yes";
    check.addEventListener("change", function () {
      yesBtn.disabled = !check.checked || resolved;
    });

    var noBtn = el("button", "btn no", "No, it wasn't me");
    noBtn.type = "button";
    noBtn.id = "btn-no";

    var silence = el("button", "link-btn", "No answer (simulate silence)");
    silence.type = "button";
    silence.id = "btn-silence";

    yesBtn.addEventListener("click", function () { onYes(d, check, yesBtn, noBtn, silence); });
    noBtn.addEventListener("click", function () { onNo(d, check, yesBtn, noBtn, silence); });
    silence.addEventListener("click", function () { onSilence(d, check, yesBtn, noBtn, silence); });

    actions.appendChild(yesBtn);
    actions.appendChild(noBtn);
    actions.appendChild(silence);
    kidEl.appendChild(actions);

    kidScreen.scrollTop = 0;
    if (focusNo) { focusQuietly(noBtn); }
  }

  function kidAnswer(text) {
    kidEl.textContent = "";
    var b = el("div", "bubble agent");
    b.appendChild(el("span", "who", "Ask the Grandkid"));
    b.appendChild(document.createTextNode(text));
    kidEl.appendChild(b);
    scrollBottom(kidScreen);
    focusQuietly(b);
    return b;
  }

  function onNo(d, check, yesBtn, noBtn, silence) {
    if (resolved) { return; }
    resolved = true;
    check.disabled = yesBtn.disabled = true;
    noBtn.disabled = silence.disabled = true;
    kidAnswer("Answer sent: No, it wasn't me.");
    addGrandma("answer-bad", "Ask the Grandkid → Grandma", "Don't send money. " + d.name + " says it wasn't him.");
    vaccineEl.hidden = false;
    vaccineEl.textContent = "Added to the family vaccine as a fingerprint (not the raw account). Another family that sees the same account gets: “This account was reported as a scam.” No family data is shared.";
    setHint("Done. Press Restart, or switch the scenario above to try another answer.");
  }

  function onYes(d, check, yesBtn, noBtn, silence) {
    if (resolved || !check.checked) { return; }
    resolved = true;
    check.disabled = yesBtn.disabled = true;
    noBtn.disabled = silence.disabled = true;
    kidAnswer("Answer sent: Yes — I confirm " + d.amount + " to " + d.account + ".");
    addGrandma("answer-good", "Ask the Grandkid → Grandma", d.name + " confirmed this request: " + d.amount + " to account " + d.account + ".");
    setHint("Done. Notice it says exactly what was confirmed, not “It's safe”.");
  }

  function onSilence(d, check, yesBtn, noBtn, silence) {
    if (resolved) { return; }
    resolved = true;
    check.disabled = yesBtn.disabled = true;
    noBtn.disabled = silence.disabled = true;
    kidEl.textContent = "";
    var b1 = el("div", "bubble agent");
    b1.appendChild(el("span", "who", "Ask the Grandkid"));
    b1.appendChild(document.createTextNode("Waiting for " + d.name + "…"));
    kidEl.appendChild(b1);
    scrollBottom(kidScreen);
    focusQuietly(b1);
    setHint("Nobody answered yet. The agent asks the next family member.");

    later(function () {
      var b2 = el("div", "bubble agent");
      b2.appendChild(el("span", "who", "Ask the Grandkid"));
      b2.appendChild(document.createTextNode("No answer from " + d.name + ". Asking the next family member: Ana…"));
      kidEl.appendChild(b2);
      scrollBottom(kidScreen);
      later(function () {
        var b3 = el("div", "bubble agent");
        b3.appendChild(el("span", "who", "Ask the Grandkid"));
        b3.appendChild(document.createTextNode("Ana didn't answer either."));
        kidEl.appendChild(b3);
        scrollBottom(kidScreen);
        var answer = addGrandma("answer-warn", "Ask the Grandkid → Grandma", d.noAnswer);
        focusQuietly(answer);
        setHint("Done. No answer means: not confirmed, no money.");
      }, 900);
    }, 900);
  }

  resetBtn.addEventListener("click", function () { reset(); });
  btnMarko.addEventListener("click", function () { setScenario("marko"); });
  btnUnclear.addEventListener("click", function () { setScenario("unclear"); });

  reset();
})();
