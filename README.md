# 🔐 Oblivious Templates (OT Template Marketplace)
**CS 3002 Information Security – Term Project · Topic 5: Oblivious Transfer**

A digital-asset marketplace where a buyer gets **exactly one** template out of a pair offered by a vendor, and the
vendor learns **nothing** about which one was chosen. Built on a **1-out-of-2 Diffie-Hellman Oblivious Transfer**
(Chou-Orlandi style) over RFC 3526 MODP groups.

- **Team:** Muhammad Ahsan (24i-2049), Hassam Ali (24i-2115), Talal Naeem (24i-2053)
- **Live demo:** https://ot-marketplace.onrender.com  ·  **Repo:** https://github.com/AhsanArshad-ux/ot-marketplace

## 1. Protocol
Group: safe prime `p = 2q+1` (RFC 3526, 2048 or 3072-bit), `g = 2` generating the order-`q` subgroup.

| Step | Vendor (sender, server) | Buyer (receiver, browser) |
|---|---|---|
| 1 | `a ← Z_q`, sends `A = g^a` | checks `A` is in the subgroup |
| 2 | | choice `c`, `b ← Z_q`; sends `B = g^b` if `c=0`, `B = A·g^b` if `c=1` |
| 3 | checks `B`; `k0 = HKDF(B^a)`, `k1 = HKDF((B/A)^a)`; sends `AES-GCM(k0,T0)`, `AES-GCM(k1,T1)`; deletes `a` | |
| 4 | | `kc = HKDF(A^b)` opens **only** box `c` |

Why it works: if `c=0`, `B^a = A^b` so `k0 = kc`; if `c=1`, `(B/A)^a = (g^b)^a = A^b` so `k1 = kc`. The other key needs
`(B/A)^a` (resp. `B^a`), i.e. solving Computational Diffie-Hellman.
Sequence diagram: `docs/sequence.mmd` (paste into https://mermaid.live or GitHub renders it in a ```mermaid block).

## 2. Architecture
```
frontend/ (Bootstrap + vanilla JS)          backend/ (Flask)
  index.html, app.js  ── UI + guided tour     app.py      REST endpoints, serves frontend
  ot-client.js ── BUYER side (BigInt +        vendor.py   sessions, single-use `a`, audit log
                  WebCrypto HKDF/AES-GCM)     ot.py       OT protocol (+ HKDF/AES-GCM via `cryptography`)
                                              catalog.py  template pairs (content never public)
                                              attacks.py  attack simulations   bench.py  timings
```
The **buyer's choice and secret `b` never leave the browser** - that is what makes the privacy claim real.

| Endpoint | Purpose |
|---|---|
| `GET /api/catalog` | offers (names only, no content) |
| `GET /api/params?bits=` | group parameters `p`, `g` |
| `POST /api/ot/start` `{offer_id,bits}` | → `session_id`, `A` |
| `POST /api/ot/choose` `{session_id,B}` | → the two ciphertexts |
| `GET /api/vendor-log` | everything the vendor has observed |
| `GET /api/attacks?trials=` | runs the attack simulations live |

## 3. Threat model
- **Parties:** vendor (server) and buyer (browser). Network is untrusted but TLS is provided by the hosting platform.
- **Honest-but-curious vendor:** follows the protocol, tries to learn `c`. **Guarantee:** `B` is uniform in the subgroup for
  both choices, so the vendor's view is identical (perfectly hiding - even a malicious vendor learns nothing about `c`
  provided the buyer validates `A`, which the client does).
- **Curious / greedy buyer:** tries to open both templates. **Guarantee:** relies on CDH in the group + KDF as a random
  oracle. Malicious `B` values (0, 1, p-1, non-residues) are rejected by a subgroup-membership check.
- **Active network attacker:** ciphertexts are AES-GCM authenticated and bound to session id + slot via AAD.
- **Out of scope:** payment (simulated), denial of service, a malicious vendor sending garbage templates (no verifiability), traffic analysis.

## 4. Key lifecycle
| Key | Generated | Stored | Destroyed |
|---|---|---|---|
| vendor `a` | per session, `secrets` | server memory only | on first `/choose` or after 120 s |
| buyer `b` | per purchase, `crypto.getRandomValues` | browser memory only | page reload |
| `k0`, `k1`, `kc` | HKDF per transfer (salt = session id) | never persisted | immediately |
Fresh `a` per session = no key reuse; revocation = session expiry/deletion.

## 5. Security evaluation (simulated attacks – run `python backend/attacks.py` or the UI button)
| Attack | Countermeasure | Result |
|---|---|---|
| Curious vendor runs statistical guessers on `B` | `B` uniform for both choices | ≈ 50% accuracy (chance) |
| Greedy buyer decrypts the other template | needs CDH; AES-GCM tag | fails (InvalidTag) |
| Invalid `B` (0, 1, p-1, non-residue…) | subgroup check `B^q = 1` | all rejected |
| Bit-flip in a ciphertext | AES-GCM authentication | detected |
| Replay / reuse of a session to open both | `a` is single-use | second request rejected |

### Security vs. usability (`python backend/bench.py`, median of 5 runs, my dev machine)
| Group | sender `A` | buyer `B` | vendor keys+encrypt | buyer decrypt | `A`+`B` size |
|---|---|---|---|---|---|
| 2048-bit | 21 ms | 45 ms | 76 ms | 26 ms | 512 B |
| 3072-bit | 68 ms | 151 ms | 235 ms | 79 ms | 768 B |
3072-bit costs ~3x the compute and 1.5x the bandwidth. In the browser, `BigInt` modexp is slower than OpenSSL, so expect a few hundred ms on 3072-bit.

## 6. Run locally
```bash
pip install -r requirements.txt
python backend/app.py            # open http://localhost:5000
```
Tests:
```bash
python -m unittest discover -s tests -v          # protocol + attacks
node tests/interop_test.js http://localhost:5000 # JS buyer <-> Python vendor (server must be running)
```

## 7. Deploy (free)
**Render:** New → Web Service → connect the GitHub repo → it reads `render.yaml` (build `pip install -r requirements.txt`).
**Railway:** New project from repo; it uses the `Procfile`.
Keep **one gunicorn worker** (sessions are in memory; `--threads` gives concurrency). Free tiers sleep when idle - open the URL before the demo.
Then paste the repo + live URL into the Topic Selection Sheet.

## 8. Library choices
`cryptography` (HKDF, AES-GCM), Python `secrets`, WebCrypto (browser HKDF/AES-GCM/RNG). No hand-written primitives; the only
"own" code is the DH group arithmetic (`pow` / `BigInt` modpow) and the OT message flow.
