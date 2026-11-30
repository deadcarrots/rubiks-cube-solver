"""Coordinates, move tables and pruning tables for Kociemba's two-phase algorithm.

Phase 1 brings the cube into the subgroup G1 = <U, D, R2, L2, F2, B2>:
corners untwisted, edges unflipped, the four middle-layer edges in the middle
layer. Coordinates: corner twist (2187), edge flip (2048), slice position (495).

Phase 2 solves the cube using only G1 moves. Coordinates: corner permutation
(40320), permutation of the 8 U/D-layer edges (40320), slice permutation (24).

Pruning tables hold the exact distance to the goal for pairs of coordinates.
They are built once with numpy (a few seconds) and cached on disk.
"""
import itertools
import math
import os
import time
from pathlib import Path

import numpy as np

from .cube import MOVES

N_TWIST, N_FLIP, N_SLICE, N_PERM8, N_SP = 2187, 2048, 495, 40320, 24
SLICE_SOLVED = math.comb(8, 1) + math.comb(9, 2) + math.comb(10, 3) + math.comb(11, 4)
# U U2 U' D D2 D' R2 L2 F2 B2 as indices into MOVES, and the face of each
P2_MOVES = [0, 1, 2, 9, 10, 11, 4, 13, 7, 16]
P2_FACE = [0, 0, 0, 3, 3, 3, 1, 4, 2, 5]
VERSION = "v1"


def enc_twist(co):
    t = 0
    for i in range(7):
        t = 3 * t + co[i]
    return t


def dec_twist(t):
    co = [0] * 8
    for i in range(6, -1, -1):
        co[i], t = t % 3, t // 3
    co[7] = (-sum(co)) % 3
    return co


def enc_flip(eo):
    f = 0
    for i in range(11):
        f = 2 * f + eo[i]
    return f


def dec_flip(f):
    eo = [0] * 12
    for i in range(10, -1, -1):
        eo[i], f = f & 1, f >> 1
    eo[11] = sum(eo) & 1
    return eo


def enc_slice(ep):
    pos = [i for i in range(12) if ep[i] >= 8]
    return sum(math.comb(p, k + 1) for k, p in enumerate(pos))


def dec_slice(n):
    pos, k, p = [], 4, 11
    while k > 0:
        while math.comb(p, k) > n:
            p -= 1
        pos.append(p)
        n -= math.comb(p, k)
        k -= 1
        p -= 1
    arr, low, high = [-1] * 12, iter(range(8)), iter(range(8, 12))
    on_slice = set(pos)
    for i in range(12):
        arr[i] = next(high) if i in on_slice else next(low)
    return arr


def rank_perm(p):
    """Lexicographic rank of a permutation of 0..n-1."""
    n, r = len(p), 0
    for i in range(n - 1):
        r += sum(1 for j in range(i + 1, n) if p[j] < p[i]) * math.factorial(n - 1 - i)
    return r


def _rank_rows(q):
    n, r = q.shape[1], np.zeros(len(q), np.int64)
    for i in range(n - 1):
        r += (q[:, i + 1:] < q[:, i:i + 1]).sum(axis=1) * math.factorial(n - 1 - i)
    return r


def _bfs(mt_a, mt_b, goal_a, goal_b):
    n_a, nm = mt_a.shape
    n_b = mt_b.shape[0]
    dist = np.full(n_a * n_b, 255, np.uint8)
    goal = goal_a * n_b + goal_b
    dist[goal] = 0
    frontier, d = np.array([goal], np.int64), 0
    while frontier.size:
        d += 1
        a, b = frontier // n_b, frontier % n_b
        nxt = np.unique(np.concatenate(
            [mt_a[a, m].astype(np.int64) * n_b + mt_b[b, m] for m in range(nm)]))
        nxt = nxt[dist[nxt] == 255]
        dist[nxt] = d
        frontier = nxt
    return dist


def _build():
    tw = np.zeros((N_TWIST, 18), np.int32)
    for t in range(N_TWIST):
        co = dec_twist(t)
        for m, mv in enumerate(MOVES):
            tw[t, m] = enc_twist([(co[mv.cp[c]] + mv.co[c]) % 3 for c in range(8)])
    fl = np.zeros((N_FLIP, 18), np.int32)
    for f in range(N_FLIP):
        eo = dec_flip(f)
        for m, mv in enumerate(MOVES):
            fl[f, m] = enc_flip([(eo[mv.ep[e]] + mv.eo[e]) % 2 for e in range(12)])
    sl = np.zeros((N_SLICE, 18), np.int32)
    for s in range(N_SLICE):
        ep = dec_slice(s)
        for m, mv in enumerate(MOVES):
            sl[s, m] = enc_slice([ep[mv.ep[e]] for e in range(12)])

    perms8 = np.array(list(itertools.permutations(range(8))), np.int8)
    cp2 = np.zeros((N_PERM8, 10), np.int32)
    ep2 = np.zeros((N_PERM8, 10), np.int32)
    perms4 = list(itertools.permutations(range(4)))
    sp2 = np.zeros((N_SP, 10), np.int32)
    for k, m in enumerate(P2_MOVES):
        mv = MOVES[m]
        assert max(mv.ep[:8]) < 8
        cp2[:, k] = _rank_rows(perms8[:, mv.cp])
        ep2[:, k] = _rank_rows(perms8[:, mv.ep[:8]])
        for r, s in enumerate(perms4):
            sp2[r, k] = rank_perm([s[mv.ep[8 + i] - 8] for i in range(4)])

    return dict(
        tw=tw, fl=fl, sl=sl, cp2=cp2, ep2=ep2, sp2=sp2,
        pa1=_bfs(tw, sl, 0, SLICE_SOLVED), pb1=_bfs(fl, sl, 0, SLICE_SOLVED),
        pa2=_bfs(cp2, sp2, 0, 0), pb2=_bfs(ep2, sp2, 0, 0))


def _cache_file():
    base = os.environ.get("CUBESOLVER_CACHE")
    folder = Path(base) if base else Path.home() / ".cache" / "cubesolver"
    return folder / f"tables-{VERSION}.npz"


class Tables:
    """Move tables as flat Python lists (fast scalar lookups), pruning as bytes."""

    def __init__(self, verbose=False):
        path = _cache_file()
        data = None
        if path.exists():
            try:
                with np.load(path) as z:
                    data = {k: z[k] for k in z.files}
            except Exception:
                data = None
        if data is None:
            if verbose:
                print("Building lookup tables (first run only)...", flush=True)
            t0 = time.perf_counter()
            data = _build()
            if verbose:
                print(f"  done in {time.perf_counter() - t0:.1f}s", flush=True)
            try:
                path.parent.mkdir(parents=True, exist_ok=True)
                np.savez_compressed(path, **data)
            except OSError:
                pass  # no cache directory: tables are rebuilt next run
        for name in ("tw", "fl", "sl", "cp2", "ep2", "sp2"):
            setattr(self, name, data[name].ravel().tolist())
        for name in ("pa1", "pb1", "pa2", "pb2"):
            setattr(self, name, data[name].tobytes())
