/* app.js - UI glue: talks to the vendor REST API and drives OTClient (the buyer side). */
const $ = (s) => document.querySelector(s);
const $$ = (s) => [...document.querySelectorAll(s)];
let catalog = [];
let run = null;                  // latest transfer (needed for the "try to open the locked box" demo)
const groups = {};               // cached group parameters
const lastRun = {};              // bits -> total ms, for the security-vs-speed comparison

const ICON = {
  lock: '<svg viewBox="0 0 24 24" width="16" height="16" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><rect x="5" y="11" width="14" height="9" rx="2"/><path d="M8 11V8a4 4 0 0 1 8 0v3"/></svg>',
  open: '<svg viewBox="0 0 24 24" width="16" height="16" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><rect x="5" y="11" width="14" height="9" rx="2"/><path d="M8 11V8a4 4 0 0 1 7.6-1.7"/></svg>',
};

async function api(path, body) {
  const r = await fetch(path, body ? { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(body) } : undefined);
  const data = await r.json();
  if (!r.ok) throw new Error(data.error || r.statusText);
  return data;
}
function el(tag, cls, text) {
  const e = document.createElement(tag);
  if (cls) e.className = cls;
  if (text !== undefined) e.textContent = text;
  return e;
}
const ms = (t0) => `${Math.round(performance.now() - t0)} ms`;
const tick = () => new Promise((r) => setTimeout(r, 40));   // let the page repaint before heavy maths
const shortHex = (h) => (h.length > 56 ? h.slice(0, 56) + "…" : h);

// ---------- small render helpers ----------
function addEvent(listSel, text, opts = {}) {
  const li = el("li", "new " + (opts.kind || ""));
  if (opts.ms) li.appendChild(el("span", "t", opts.ms));
  li.appendChild(document.createTextNode(text));
  $(listSel).appendChild(li);
  li.scrollIntoView({ block: "nearest" });
}
function addPacket(name, direction, hex, note) {
  $("#wire-empty").classList.add("d-none");
  const li = el("li", "new packet");
  const head = el("div");
  head.append(el("span", "pill", name), el("span", "dir", direction));
  li.append(head, el("code", "hex", shortHex(hex)), el("div", "note", note));
  $("#wire-log").appendChild(li);
  li.scrollIntoView({ block: "nearest" });
}
function setSecret(sel, text, cls) {
  const b = $(sel);
  b.textContent = text;
  b.className = cls || "";
}
function setStep(n) {
  $$("#stepper li").forEach((li) => {
    const i = Number(li.dataset.step);
    li.className = i <= n ? "done" : i === n + 1 && n > 0 ? "current" : "";
  });
  if (n === 0) $$("#stepper li").forEach((li) => (li.className = ""));
}

// ---------- catalogue ----------
async function loadCatalog() {
  catalog = await api("/api/catalog");
  const offers = $("#offers");
  offers.innerHTML = "";
  catalog.forEach((o, i) => {
    const label = el("label", "seg-item");
    const input = el("input", "visually-hidden");
    input.type = "radio"; input.name = "offer"; input.value = o.id; input.checked = i === 0;
    input.addEventListener("change", renderChoices);
    label.append(input, el("span", "", o.title));
    offers.appendChild(label);
  });
  renderChoices();
}
function currentOffer() {
  return catalog.find((o) => o.id === $("input[name=offer]:checked").value);
}
function renderChoices() {
  const box = $("#choices");
  box.innerHTML = "";
  currentOffer().items.forEach((item, i) => {
    const col = el("div", "col-md-6");
    const label = el("label", "tile");
    const input = el("input", "visually-hidden");
    input.type = "radio"; input.name = "choice"; input.value = i; input.checked = i === 0;
    const body = el("div", "tile-body");
    const lock = el("div", "tile-lock");
    lock.innerHTML = ICON.lock + "<span>Locked until you buy</span>";
    body.append(el("div", "tile-name", item.name), el("div", "tile-desc", item.desc), lock);
    label.append(input, body);
    col.appendChild(label);
    box.appendChild(col);
  });
}

// ---------- the protocol ----------
function resetStage(item, bits) {
  ["#buyer-log", "#wire-log", "#vendor-log"].forEach((s) => ($(s).innerHTML = ""));
  $("#wire-empty").classList.remove("d-none");
  $("#sec-boxes").classList.add("d-none");
  setSecret("#sec-c-val", item.name);
  setSecret("#sec-b-val", "not made yet");
  setSecret("#sec-a-val", "not made yet");
  setStep(0);
}

async function buy() {
  const offer = currentOffer();
  const c = Number($("input[name=choice]:checked").value);
  const bits = Number($("input[name=bits]:checked").value);
  const started = performance.now();
  resetStage(offer.items[c], bits);
  $("#btn-buy").disabled = true;
  $("#btn-buy").textContent = "Working…";
  try {
    if (!groups[bits]) groups[bits] = OTClient.makeGroup(await api(`/api/params?bits=${bits}`));
    const grp = groups[bits];

    // 1. vendor offers A
    let t = performance.now();
    const start = await api("/api/ot/start", { offer_id: offer.id, bits });
    setSecret("#sec-a-val", `${bits}-bit random number`);
    addEvent("#vendor-log", "Made a secret random number a and computed A = g^a.", { ms: ms(t) });
    addPacket("A", "vendor to you", start.A, "Public. Reveals nothing about a.");
    addEvent("#buyer-log", "Received A and checked it is a valid group element.");
    setStep(1);

    // 2. buyer hides the choice inside B
    await tick(); t = performance.now();
    const { b, A, B } = OTClient.makeChoice(grp, start.A, c);
    setSecret("#sec-b-val", `${bits}-bit random number`);
    addEvent("#buyer-log", `Hid your choice in B = ${c === 0 ? "g^b" : "A·g^b"}, using a fresh random b.`, { ms: ms(t) });
    addPacket("B", "you to vendor", B, "Looks equally random whether you chose 0 or 1.");
    setStep(2);

    // 3. vendor locks both templates
    t = performance.now();
    const reply = await api("/api/ot/choose", { session_id: start.session_id, B });
    addEvent("#vendor-log", "Received B. It cannot tell whether you chose template 0 or 1.", { kind: "good" });
    addEvent("#vendor-log", "Locked template 0 with key k0 = KDF(B^a) and template 1 with k1 = KDF((B/A)^a). Then deleted a.", { ms: ms(t) });
    setSecret("#sec-a-val", "deleted", "gone");
    reply.boxes.forEach((box, i) => addPacket("C" + i, "vendor to you", box.ct, `Template ${i}, encrypted with AES-GCM.`));
    addEvent("#buyer-log", "Received both locked templates.");
    setStep(3);

    // 4. buyer opens the one box its key fits
    await tick(); t = performance.now();
    const shared = OTClient.sharedSecret(grp, A, b);
    const key = await OTClient.deriveKey(grp, shared, start.session_id, c);
    const plain = await OTClient.decryptBox(key, start.session_id, c, reply.boxes[c]);
    addEvent("#buyer-log", `Worked out one key from A^b. It fits box ${c} only. Opened ${plain.length} bytes.`, { ms: ms(t), kind: "good" });
    setStep(4);

    run = { grp, shared, sid: start.session_id, c, boxes: reply.boxes };
    renderBoxes(offer, c, plain, reply.boxes);
    lastRun[bits] = Math.round(performance.now() - started);
    $("#timings").textContent = "Total time: " + Object.keys(lastRun).map((k) => `${k}-bit ${lastRun[k]} ms`).join(", ");
    loadVendorLog();
  } catch (e) {
    addEvent("#buyer-log", "Something failed: " + e.message, { kind: "bad" });
  } finally {
    $("#btn-buy").disabled = false;
    $("#btn-buy").textContent = "Buy privately";
  }
}

function renderBoxes(offer, c, bytes, boxes) {
  const wrap = $("#boxes");
  wrap.innerHTML = "";
  offer.items.forEach((item, i) => {
    const col = el("div", "col-md-6");
    const card = el("div", "box " + (i === c ? "open" : "locked"));
    const h = el("h3");
    h.innerHTML = (i === c ? ICON.open : ICON.lock) + `<span></span>`;
    h.lastChild.textContent = `Box ${i}: ${item.name}`;
    card.appendChild(h);
    if (i === c) {
      const url = URL.createObjectURL(new Blob([bytes], { type: "image/svg+xml" }));
      const img = el("img"); img.src = url; img.alt = item.name + " preview";
      const dl = el("a", "btn btn-success btn-sm", "Download " + item.filename);
      dl.href = url; dl.download = item.filename;
      card.append(img, dl);
    } else {
      card.append(el("p", "mb-2", "Locked. Your key does not fit this box."), el("code", "hex d-block mb-3", shortHex(boxes[i].ct)));
      const btn = el("button", "btn btn-outline-danger btn-sm", "Try to open it anyway");
      btn.addEventListener("click", () => tryOther(card, btn));
      card.appendChild(btn);
    }
    col.appendChild(card);
    wrap.appendChild(col);
  });
  $("#sec-boxes").classList.remove("d-none");
}

async function tryOther(card, btn) {
  const other = 1 - run.c;
  btn.disabled = true;
  const out = el("p", "verdict");
  try {
    const key = await OTClient.deriveKey(run.grp, run.shared, run.sid, other);
    await OTClient.decryptBox(key, run.sid, other, run.boxes[other]);
    out.textContent = "It opened. That would be a bug.";
  } catch (e) {
    out.textContent = "Failed: AES-GCM rejected the key. The right key needs (B/A)^a, and only the vendor knows a.";
  }
  card.appendChild(out);
}

// ---------- attacks & vendor record ----------
async function runAttacks() {
  const out = $("#attack-out");
  out.textContent = "Running the attacks (a few seconds)…";
  $("#btn-attacks").disabled = true;
  try {
    const results = await api("/api/attacks?trials=30");
    out.innerHTML = "";
    results.forEach((r) => {
      const row = el("div", "attack");
      row.appendChild(el("span", "status " + (r.passed ? "ok" : "bad"), r.passed ? "Blocked" : "Not blocked"));
      const body = el("div");
      body.appendChild(el("strong", "", r.name));
      const dl = el("dl");
      [["Attack", r.attack], ["Defence", r.defence], ["Result", r.outcome]].forEach(([k, v]) => {
        dl.append(el("dt", "", k + ":"), el("dd", "", v));
      });
      body.appendChild(dl);
      row.appendChild(body);
      out.appendChild(row);
    });
  } catch (e) { out.textContent = "Error: " + e.message; }
  $("#btn-attacks").disabled = false;
}

async function loadVendorLog() {
  const rows = await api("/api/vendor-log");
  const body = $("#vlog-body");
  body.innerHTML = "";
  rows.forEach((r) => {
    const tr = el("tr");
    [r.time, r.session, r.offer, r.bits + "-bit", r.B, r.accepted ? "yes" : "rejected"].forEach((v) => tr.appendChild(el("td", "", v)));
    body.appendChild(tr);
  });
}

// ---------- guided tour ----------
const TOUR = [
  { sel: "#sec-choose", text: "Pick an offer, then one of its two templates. Your pick is the secret the vendor must never learn." },
  { sel: "#opt-bits", text: "Group size sets the strength of the maths. 3072-bit is stronger but slower. After two purchases the timings show by how much." },
  { sel: "#stage", text: "Press Buy privately. Left is your browser, right is the vendor's server. The middle column lists every message on the network." },
  { sel: "#wire-col", text: "Look at what is missing from the middle: your choice and your random number b never leave your browser." },
  { sel: "#sec-attacks", text: "Attack the system yourself. Each attack comes with the countermeasure that stops it." },
  { sel: "#sec-vendor", text: "This is the vendor's whole record. There is no column for your choice, because it was never sent." },
];
let tourIdx = -1;
function showTour(i) {
  $$(".tour-highlight").forEach((e) => e.classList.remove("tour-highlight"));
  if (i < 0 || i >= TOUR.length) { $("#tour-card").classList.add("d-none"); tourIdx = -1; return; }
  tourIdx = i;
  const target = $(TOUR[i].sel);
  target.classList.add("tour-highlight");
  target.scrollIntoView({ behavior: "smooth", block: "center" });
  $("#tour-step").textContent = `Step ${i + 1} of ${TOUR.length}`;
  $("#tour-text").textContent = TOUR[i].text;
  $("#tour-next").textContent = i === TOUR.length - 1 ? "Finish" : "Next";
  $("#tour-card").classList.remove("d-none");
}

// ---------- init ----------
document.addEventListener("DOMContentLoaded", async () => {
  $$("[data-icon=lock]").forEach((e) => (e.innerHTML = ICON.lock));
  if (window.bootstrap) $$('[data-bs-toggle="tooltip"]').forEach((e) => new bootstrap.Tooltip(e));
  $("#btn-buy").addEventListener("click", buy);
  $("#btn-attacks").addEventListener("click", runAttacks);
  $("#btn-vlog").addEventListener("click", loadVendorLog);
  $("#sec-vendor").addEventListener("toggle", (e) => e.target.open && loadVendorLog());
  $("#btn-tour").addEventListener("click", () => showTour(0));
  $("#tour-next").addEventListener("click", () => showTour(tourIdx + 1));
  $("#tour-prev").addEventListener("click", () => showTour(Math.max(0, tourIdx - 1)));
  $("#tour-close").addEventListener("click", () => showTour(-1));
  await loadCatalog();
  try {   // offer the tour once, on the first visit
    if (!localStorage.getItem("ot-toured")) { localStorage.setItem("ot-toured", "1"); showTour(0); }
  } catch (e) { /* storage blocked: skip */ }
});
