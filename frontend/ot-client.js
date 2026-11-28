/* ot-client.js - the BUYER (OT receiver) side. Runs entirely in the browser.
 * Uses native BigInt for the group arithmetic and WebCrypto for HKDF + AES-GCM (no custom primitives).
 * The choice c and the secret exponent b never leave this file / the browser. */
(function (root) {
  "use strict";
  const enc = new TextEncoder();
  const subtle = () => root.crypto.subtle;

  const hexToBig = (h) => BigInt("0x" + h);
  const bigToHex = (x) => x.toString(16);

  function bigToBytes(x, n) {
    const hex = x.toString(16).padStart(n * 2, "0");
    const out = new Uint8Array(n);
    for (let i = 0; i < n; i++) out[i] = parseInt(hex.substr(i * 2, 2), 16);
    return out;
  }
  function b64ToBytes(s) {
    const bin = atob(s);
    return Uint8Array.from(bin, (ch) => ch.charCodeAt(0));
  }
  function concat(a, b) {
    const out = new Uint8Array(a.length + b.length);
    out.set(a); out.set(b, a.length);
    return out;
  }

  function modpow(base, exp, mod) {
    let result = 1n;
    base %= mod;
    while (exp > 0n) {
      if (exp & 1n) result = (result * base) % mod;
      exp >>= 1n;
      base = (base * base) % mod;
    }
    return result;
  }

  // uniform-ish value in [0, n): 64 extra random bits make the modulo bias negligible
  function randBelow(n) {
    const nbytes = Math.ceil(n.toString(2).length / 8) + 8;
    let x = 0n;
    for (const v of root.crypto.getRandomValues(new Uint8Array(nbytes))) x = (x << 8n) | BigInt(v);
    return x % n;
  }

  function makeGroup(params) {
    const p = hexToBig(params.p);
    return { bits: params.bits, p, q: (p - 1n) / 2n, g: BigInt(params.g), nbytes: params.bits / 8 };
  }

  // element of the order-q subgroup? (same check the vendor applies to B)
  function inGroup(grp, x) {
    return x > 1n && x < grp.p - 1n && modpow(x, grp.q, grp.p) === 1n;
  }

  // Step 2: given the vendor's A and our choice c, produce B (sent) and b (kept secret)
  function makeChoice(grp, Ahex, c) {
    const A = hexToBig(Ahex);
    if (!inGroup(grp, A)) throw new Error("Vendor sent an invalid A - aborting");
    const b = randBelow(grp.q - 1n) + 1n;
    let B = modpow(grp.g, b, grp.p);
    if (c === 1) B = (A * B) % grp.p;
    return { b, A, B: bigToHex(B) };
  }

  // shared = A^b ; this is the only key material the buyer can compute (it matches slot c only)
  const sharedSecret = (grp, A, b) => modpow(A, b, grp.p);

  async function deriveKey(grp, shared, sessionId, index) {
    const ikm = await subtle().importKey("raw", bigToBytes(shared, grp.nbytes), "HKDF", false, ["deriveKey"]);
    return subtle().deriveKey(
      { name: "HKDF", hash: "SHA-256", salt: enc.encode(sessionId), info: concat(enc.encode("OT-DH-key-"), Uint8Array.of(index)) },
      ikm, { name: "AES-GCM", length: 256 }, false, ["decrypt"]);
  }

  // throws (OperationError) if the key is wrong or the ciphertext was modified
  async function decryptBox(key, sessionId, index, box) {
    const aad = concat(enc.encode(sessionId), Uint8Array.of(index));
    const plain = await subtle().decrypt(
      { name: "AES-GCM", iv: b64ToBytes(box.nonce), additionalData: aad }, key, b64ToBytes(box.ct));
    return new Uint8Array(plain);
  }

  const api = { makeGroup, makeChoice, sharedSecret, deriveKey, decryptBox, bigToHex, hexToBig };
  if (typeof module !== "undefined" && module.exports) module.exports = api;
  root.OTClient = api;
})(typeof globalThis !== "undefined" ? globalThis : window);
