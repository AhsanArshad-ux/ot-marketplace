"""bench.py - security vs. usability: cost of each protocol step for 2048- vs 3072-bit groups."""
import secrets
import statistics
import time

import ot


def timed(fn, n=5):
    ts = []
    for _ in range(n):
        t = time.perf_counter()
        out = fn()
        ts.append((time.perf_counter() - t) * 1000)
    return statistics.median(ts), out


if __name__ == "__main__":
    print(f"{'group':>6} {'sender A':>10} {'buyer B':>10} {'sender keys+enc':>16} {'buyer dec':>10} {'|A|+|B| bytes':>14}")
    for bits in (2048, 3072):
        g = ot.get_group(bits)
        sid = secrets.token_hex(16)
        t_a, (a, A) = timed(lambda: ot.sender_start(g))
        t_b, (b, B) = timed(lambda: ot.receiver_choose(g, A, 1))
        t_s, boxes = timed(lambda: ot.sender_respond(g, a, A, B, sid, b"x" * 1000, b"y" * 1000))
        t_d, _ = timed(lambda: ot.receiver_decrypt(g, A, b, 1, sid, boxes))
        print(f"{bits:>6} {t_a:>8.1f}ms {t_b:>8.1f}ms {t_s:>14.1f}ms {t_d:>8.1f}ms {2 * g.nbytes:>14}")
