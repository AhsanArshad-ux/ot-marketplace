// Interop test: the browser-side JS client (ot-client.js) against the Flask vendor.
// Usage: node tests/interop_test.js http://localhost:5000
const OT = require("../frontend/ot-client.js");
const base = process.argv[2] || "http://localhost:5000";
const post = (path, body) => fetch(base + path, { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(body) }).then((r) => r.json());
const get = (path) => fetch(base + path).then((r) => r.json());

(async () => {
  const catalog = await get("/api/catalog");
  let failures = 0;
  for (const bits of [2048, 3072]) {
    const grp = OT.makeGroup(await get(`/api/params?bits=${bits}`));
    for (const offer of catalog) for (const c of [0, 1]) {
      const s = await post("/api/ot/start", { offer_id: offer.id, bits });
      const { b, A, B } = OT.makeChoice(grp, s.A, c);
      const r = await post("/api/ot/choose", { session_id: s.session_id, B });
      const shared = OT.sharedSecret(grp, A, b);
      const key = await OT.deriveKey(grp, shared, s.session_id, c);
      const text = new TextDecoder().decode(await OT.decryptBox(key, s.session_id, c, r.boxes[c]));
      const okChosen = text.startsWith("<svg") && text.includes(offer.items[c].name);
      let okOther = false;
      try { await OT.decryptBox(await OT.deriveKey(grp, shared, s.session_id, 1 - c), s.session_id, 1 - c, r.boxes[1 - c]); }
      catch (e) { okOther = true; }
      console.log(`${okChosen && okOther ? "PASS" : "FAIL"}  ${bits}-bit  ${offer.id}  c=${c}  chosen-decrypts=${okChosen}  other-blocked=${okOther}`);
      if (!(okChosen && okOther)) failures++;
    }
  }
  process.exit(failures ? 1 : 0);
})();
