"""
ot.py - 1-out-of-2 Oblivious Transfer (Diffie-Hellman based, Chou-Orlandi style)

Group: RFC 3526 MODP safe-prime groups (p = 2q + 1, g = 2 generates the
order-q subgroup).  Everything else (HKDF, AES-GCM, randomness) comes from the
`cryptography` library / `secrets` - no custom primitives.

Protocol (sender = vendor, receiver = buyer, choice c in {0, 1}):
    Sender   : a <- Z_q,  A = g^a                      ---- A ---->
    Receiver : b <- Z_q,  B = g^b        if c == 0
                          B = A * g^b    if c == 1      ---- B ---->
    Sender   : k0 = KDF(B^a),  k1 = KDF((B / A)^a)
               sends AES-GCM(k0, m0), AES-GCM(k1, m1)   ---- C0, C1 ---->
    Receiver : kc = KDF(A^b)  -> can open only C_c
"""
import secrets
from cryptography.hazmat.primitives import hashes
from cryptography.hazmat.primitives.kdf.hkdf import HKDF
from cryptography.hazmat.primitives.ciphers.aead import AESGCM

# --- RFC 3526 groups -------------------------------------------------------
_P2048 = int(
    "FFFFFFFFFFFFFFFFC90FDAA22168C234C4C6628B80DC1CD129024E088A67CC74"
    "020BBEA63B139B22514A08798E3404DDEF9519B3CD3A431B302B0A6DF25F1437"
    "4FE1356D6D51C245E485B576625E7EC6F44C42E9A637ED6B0BFF5CB6F406B7ED"
    "EE386BFB5A899FA5AE9F24117C4B1FE649286651ECE45B3DC2007CB8A163BF05"
    "98DA48361C55D39A69163FA8FD24CF5F83655D23DCA3AD961C62F356208552BB"
    "9ED529077096966D670C354E4ABC9804F1746C08CA18217C32905E462E36CE3B"
    "E39E772C180E86039B2783A2EC07A28FB5C55DF06F4C52C9DE2BCBF695581718"
    "3995497CEA956AE515D2261898FA051015728E5A8AACAA68FFFFFFFFFFFFFFFF",
    16,
)
_P3072 = int(
    "FFFFFFFFFFFFFFFFC90FDAA22168C234C4C6628B80DC1CD129024E088A67CC74"
    "020BBEA63B139B22514A08798E3404DDEF9519B3CD3A431B302B0A6DF25F1437"
    "4FE1356D6D51C245E485B576625E7EC6F44C42E9A637ED6B0BFF5CB6F406B7ED"
    "EE386BFB5A899FA5AE9F24117C4B1FE649286651ECE45B3DC2007CB8A163BF05"
    "98DA48361C55D39A69163FA8FD24CF5F83655D23DCA3AD961C62F356208552BB"
    "9ED529077096966D670C354E4ABC9804F1746C08CA18217C32905E462E36CE3B"
    "E39E772C180E86039B2783A2EC07A28FB5C55DF06F4C52C9DE2BCBF695581718"
    "3995497CEA956AE515D2261898FA051015728E5A8AAAC42DAD33170D04507A33"
    "A85521ABDF1CBA64ECFB850458DBEF0A8AEA71575D060C7DB3970F85A6E1E4C7"
    "ABF5AE8CDB0933D71E8C94E04A25619DCEE3D2261AD2EE6BF12FFA06D98A0864"
    "D87602733EC86A64521F2B18177B200CBBE117577A615D6C770988C0BAD946E2"
    "08E24FA074E5AB3143DB5BFCE0FD108E4B82D120A93AD2CAFFFFFFFFFFFFFFFF",
    16,
)


class Group:
    def __init__(self, bits, p):
        self.bits = bits
        self.p = p
        self.q = (p - 1) // 2
        self.g = 2
        self.nbytes = (bits + 7) // 8


GROUPS = {2048: Group(2048, _P2048), 3072: Group(3072, _P3072)}


def get_group(bits):
    if bits not in GROUPS:
        raise ValueError("unsupported group size")
    return GROUPS[bits]


# --- helpers ---------------------------------------------------------------
def rand_exp(group):
    """Uniform exponent in [1, q-1]."""
    return secrets.randbelow(group.q - 1) + 1


def in_group(group, x):
    """True only for elements of the order-q subgroup (rejects 0, 1, p-1, non-residues...)."""
    return 1 < x < group.p - 1 and pow(x, group.q, group.p) == 1


def derive_key(group, shared, session_id, index):
    """KDF(shared secret) -> 256-bit AES key. Bound to session and slot index."""
    return HKDF(
        algorithm=hashes.SHA256(),
        length=32,
        salt=session_id.encode(),
        info=b"OT-DH-key-" + bytes([index]),
    ).derive(shared.to_bytes(group.nbytes, "big"))


def _aad(session_id, index):
    return session_id.encode() + bytes([index])


def seal(key, session_id, index, plaintext):
    nonce = secrets.token_bytes(12)
    return nonce, AESGCM(key).encrypt(nonce, plaintext, _aad(session_id, index))


def open_box(key, session_id, index, nonce, ct):
    """Raises cryptography.exceptions.InvalidTag if the key is wrong or ct was modified."""
    return AESGCM(key).decrypt(nonce, ct, _aad(session_id, index))


# --- sender (vendor) -------------------------------------------------------
def sender_start(group):
    a = rand_exp(group)
    return a, pow(group.g, a, group.p)


def sender_respond(group, a, A, B, session_id, m0, m1):
    """Validate B, derive both keys, return [(nonce, ct), (nonce, ct)]."""
    if not in_group(group, B):
        raise ValueError("invalid B (not an element of the order-q subgroup)")
    p = group.p
    Ba = pow(B, a, p)
    Aa = pow(A, a, p)
    k0 = derive_key(group, Ba, session_id, 0)
    k1 = derive_key(group, (Ba * pow(Aa, -1, p)) % p, session_id, 1)  # (B/A)^a
    return [seal(k0, session_id, 0, m0), seal(k1, session_id, 1, m1)]


# --- receiver (buyer) ------------------------------------------------------
def receiver_choose(group, A, c):
    if not in_group(group, A):
        raise ValueError("invalid A")
    b = rand_exp(group)
    B = pow(group.g, b, group.p)
    if c == 1:
        B = (A * B) % group.p
    return b, B


def receiver_key(group, A, b, session_id, index):
    return derive_key(group, pow(A, b, group.p), session_id, index)


def receiver_decrypt(group, A, b, c, session_id, boxes):
    nonce, ct = boxes[c]
    return open_box(receiver_key(group, A, b, session_id, c), session_id, c, nonce, ct)
