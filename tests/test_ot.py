"""Unit tests for the OT core. Run:  python -m unittest discover -s tests -v   (from the project root)"""
import os
import secrets
import sys
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "backend"))
from cryptography.exceptions import InvalidTag

import attacks
import ot


class TestOT(unittest.TestCase):
    def transfer(self, bits, c):
        g = ot.get_group(bits)
        a, A = ot.sender_start(g)
        b, B = ot.receiver_choose(g, A, c)
        sid = secrets.token_hex(16)
        boxes = ot.sender_respond(g, a, A, B, sid, b"zero", b"one")
        return g, A, b, sid, boxes

    def test_chosen_item_decrypts(self):
        for bits in (2048, 3072):
            for c in (0, 1):
                g, A, b, sid, boxes = self.transfer(bits, c)
                self.assertEqual(ot.receiver_decrypt(g, A, b, c, sid, boxes), [b"zero", b"one"][c])

    def test_other_item_does_not_decrypt(self):
        for c in (0, 1):
            g, A, b, sid, boxes = self.transfer(2048, c)
            key = ot.receiver_key(g, A, b, sid, 1 - c)
            with self.assertRaises(InvalidTag):
                ot.open_box(key, sid, 1 - c, *boxes[1 - c])

    def test_group_is_safe_prime_subgroup(self):
        for g in ot.GROUPS.values():
            self.assertTrue(ot.in_group(g, g.g))
            self.assertFalse(ot.in_group(g, 1))
            self.assertFalse(ot.in_group(g, g.p - 1))

    def test_all_attacks_defended(self):
        for r in attacks.run_all(trials=15):
            self.assertTrue(r["passed"], r["name"])


if __name__ == "__main__":
    unittest.main()
