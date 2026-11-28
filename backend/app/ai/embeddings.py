"""Embeddings: OpenAI when configured, otherwise a deterministic local embedding.

The local embedding is a signed feature-hashing model over normalised words, word bigrams
and canonical skill names. It is far weaker than a neural embedding, but it is stable, free,
private (nothing leaves the server) and good enough for an offline demo and for tests. Both
produce 1536-dimensional unit vectors so they share the same pgvector columns, but the
`model` stored with each vector keeps them from ever being compared with each other.
"""

import hashlib
import itertools
import math
import re

DIMS = 1536
LOCAL_MODEL = "local-hash-v1"

_STOP = frozenset(
    "a an and are as at be by for from has have in is it its of on or our the to we with you your "
    "will this that who what us they their them can across into about more".split()
)
_TOKEN = re.compile(r"[a-z0-9][a-z0-9+#.]*[a-z0-9+#]|[a-z0-9]")


def tokens(text: str) -> list[str]:
    return [t for t in _TOKEN.findall(text.lower()) if t not in _STOP]


def _bucket(feature: str) -> tuple[int, float]:
    h = hashlib.blake2b(feature.encode(), digest_size=8).digest()
    idx = int.from_bytes(h[:4], "little") % DIMS
    sign = 1.0 if h[4] & 1 else -1.0
    return idx, sign


def local_embedding(text: str) -> list[float]:
    vec = [0.0] * DIMS
    toks = tokens(text)
    for t in toks:
        i, s = _bucket(f"w:{t}")
        vec[i] += s
    for a, b in itertools.pairwise(toks):
        i, s = _bucket(f"b:{a} {b}")
        vec[i] += 0.5 * s
    norm = math.sqrt(sum(v * v for v in vec)) or 1.0
    return [v / norm for v in vec]


def cosine(a: list[float], b: list[float]) -> float:
    return sum(x * y for x, y in zip(a, b, strict=True))
