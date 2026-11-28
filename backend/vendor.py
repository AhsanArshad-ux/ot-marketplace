"""vendor.py - the vendor's (OT sender) service logic: sessions, one-time use of `a`, and an audit log
of exactly what the vendor observes (used to demonstrate that the choice is hidden)."""
import base64
import secrets
import threading
import time
from collections import deque

import ot
from catalog import get_offer

SESSION_TTL = 120      # seconds
MAX_SESSIONS = 1000


class VendorError(Exception):
    pass


class Vendor:
    def __init__(self):
        self.sessions = {}                 # sid -> dict(a, A, offer_id, bits, expires)
        self.log = deque(maxlen=30)        # what the vendor "sees"
        self.lock = threading.Lock()

    def _purge(self):
        now = time.time()
        for sid in [s for s, v in self.sessions.items() if v["expires"] < now]:
            del self.sessions[sid]

    def start(self, offer_id, bits):
        if get_offer(offer_id) is None:
            raise VendorError("unknown offer")
        group = ot.get_group(bits)
        a, A = ot.sender_start(group)
        sid = secrets.token_hex(16)
        with self.lock:
            self._purge()
            if len(self.sessions) >= MAX_SESSIONS:
                raise VendorError("server busy")
            self.sessions[sid] = dict(a=a, A=A, offer_id=offer_id, bits=bits,
                                      expires=time.time() + SESSION_TTL)
        return sid, A

    def choose(self, sid, B):
        with self.lock:
            self._purge()
            s = self.sessions.pop(sid, None)   # single use: `a` is never reused
        if s is None:
            raise VendorError("unknown, expired or already-used session")
        group = ot.get_group(s["bits"])
        offer = get_offer(s["offer_id"])
        try:
            boxes = ot.sender_respond(group, s["a"], s["A"], B, sid,
                                      offer["items"][0]["content"], offer["items"][1]["content"])
        except ValueError as e:
            self._record(sid, s, B, accepted=False)
            raise VendorError(str(e))
        self._record(sid, s, B, accepted=True)
        return [{"nonce": base64.b64encode(n).decode(), "ct": base64.b64encode(c).decode()}
                for n, c in boxes]

    def _record(self, sid, s, B, accepted):
        # NOTE: the vendor only ever receives B - there is no field for the buyer's choice.
        self.log.appendleft({"time": time.strftime("%H:%M:%S"), "session": sid[:8],
                             "offer": s["offer_id"], "bits": s["bits"],
                             "B": format(B, "x")[:24] + "...", "accepted": accepted})

    def vendor_log(self):
        return list(self.log)
