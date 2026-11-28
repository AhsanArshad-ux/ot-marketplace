"""attacks.py - simulated attacks against the OT marketplace, each paired with the countermeasure that stops it.
Run from the CLI (python attacks.py) or via GET /api/attacks."""
import copy
import math
import secrets

from cryptography.exceptions import InvalidTag

import ot
from vendor import Vendor, VendorError

BITS = 2048


def _result(name, attack, defence, outcome, passed):
    return {"name": name, "attack": attack, "defence": defence, "outcome": outcome, "passed": passed}


def curious_vendor(trials):
    """The vendor sees only A and B. Can simple statistics on B reveal c?"""
    g = ot.get_group(BITS)
    samples = []
    for c in (0, 1):
        for _ in range(trials):
            _, A = ot.sender_start(g)
            _, B = ot.receiver_choose(g, A, c)
            samples.append((c, A, B))
    guessers = {
        "parity of B": lambda A, B: B & 1,
        "B > A": lambda A, B: int(B > A),
        "top bit of B": lambda A, B: int(B >= 1 << (BITS - 1)),
    }
    n = len(samples)
    bound = 4 * math.sqrt(0.25 / n)  # ~4 standard deviations around 50%
    accs = {name: sum(f(A, B) == c for c, A, B in samples) / n for name, f in guessers.items()}
    ok = all(abs(a - 0.5) < bound for a in accs.values())
    text = ", ".join(f"{k}: {v:.0%}" for k, v in accs.items())
    return _result("Curious vendor guesses the buyer's choice",
                   f"Vendor tries 3 statistical guessers on B over {n} transfers.",
                   "B = g^b or A*g^b is uniform in the group either way (perfectly hiding).",
                   f"Accuracy {text} (chance = 50%).", ok)


def greedy_buyer():
    """Buyer holds the key for slot c and tries to open slot 1-c."""
    g = ot.get_group(BITS)
    a, A = ot.sender_start(g)
    c = secrets.randbelow(2)
    b, B = ot.receiver_choose(g, A, c)
    sid = secrets.token_hex(16)
    boxes = ot.sender_respond(g, a, A, B, sid, b"template-0", b"template-1")
    other = 1 - c
    tries = {
        "key derived for the other slot": ot.receiver_key(g, A, b, sid, other),
        "own key (slot c) on the other box": ot.receiver_key(g, A, b, sid, c),
    }
    blocked = 0
    for key in tries.values():
        try:
            ot.open_box(key, sid, other, *boxes[other])
        except InvalidTag:
            blocked += 1
    return _result("Greedy buyer opens the other template",
                   "Buyer reuses its key material to decrypt the template it did NOT choose.",
                   "The other key needs (B/A)^a, i.e. solving the Computational Diffie-Hellman problem.",
                   f"{blocked}/{len(tries)} attempts failed with an AES-GCM authentication error.",
                   blocked == len(tries))


def invalid_b():
    """Malicious buyer sends degenerate / out-of-subgroup values for B."""
    g = ot.get_group(BITS)
    non_residue = next(x for x in range(2, 100) if pow(x, g.q, g.p) != 1)
    bad = {"B = 0": 0, "B = 1": 1, "B = p-1": g.p - 1, "B = p+5": g.p + 5, "non-residue": non_residue}
    vendor, rejected = Vendor(), 0
    for value in bad.values():
        sid, _ = vendor.start("logos", BITS)
        try:
            vendor.choose(sid, value)
        except VendorError:
            rejected += 1
    return _result("Malicious buyer sends an invalid B",
                   "Degenerate or out-of-subgroup B values (" + ", ".join(bad) + ").",
                   "Vendor checks 1 < B < p-1 and B^q = 1 (subgroup membership) before using B.",
                   f"{rejected}/{len(bad)} rejected.", rejected == len(bad))


def tampered_ciphertext():
    g = ot.get_group(BITS)
    vendor = Vendor()
    sid, A = vendor.start("logos", BITS)
    b, B = ot.receiver_choose(g, A, 0)
    import base64
    boxes = vendor.choose(sid, B)
    nonce = base64.b64decode(boxes[0]["nonce"])
    ct = bytearray(base64.b64decode(boxes[0]["ct"]))
    ct[10] ^= 1  # flip one bit in transit
    try:
        ot.receiver_decrypt(g, A, b, 0, sid, [(nonce, bytes(ct)), None])
        ok = False
    except InvalidTag:
        ok = True
    return _result("Ciphertext tampered in transit",
                   "A single bit of the encrypted template is flipped.",
                   "AES-GCM authenticates the ciphertext (and binds it to session + slot via AAD).",
                   "Decryption refused (InvalidTag)." if ok else "Tampering NOT detected!", ok)


def replay_session():
    g = ot.get_group(BITS)
    vendor = Vendor()
    sid, A = vendor.start("logos", BITS)
    _, B0 = ot.receiver_choose(g, A, 0)
    _, B1 = ot.receiver_choose(g, A, 1)
    vendor.choose(sid, B0)
    try:
        vendor.choose(sid, B1)   # attacker tries to get the second slot under the same `a`
        ok = False
    except VendorError:
        ok = True
    return _result("Session replay / key reuse",
                   "Same session answered twice with different B values to open BOTH templates.",
                   "Vendor's secret a is single-use: the session is deleted after the first answer.",
                   "Second request rejected." if ok else "Replay accepted!", ok)


def run_all(trials=30):
    return [curious_vendor(trials), greedy_buyer(), invalid_b(), tampered_ciphertext(), replay_session()]


if __name__ == "__main__":
    for r in run_all(trials=100):
        print(("PASS" if r["passed"] else "FAIL"), "-", r["name"])
        print("   attack :", r["attack"])
        print("   defence:", r["defence"])
        print("   outcome:", r["outcome"], "\n")
