"""Kociemba's two-phase algorithm, with a search that keeps improving.

solve() finds a first solution quickly, then keeps looking for shorter ones
until the time budget runs out. More time means shorter solutions; 20 moves
or fewer is typical within a few seconds.
"""
import time

from .cube import MOVE_NAMES, MOVES, Cubie, apply_cubie
from .tables import (N_SLICE, P2_FACE, P2_MOVES, Tables, enc_flip, enc_slice,
                     enc_twist, rank_perm)

_ALLOWED1 = [[m for m in range(18)
              if not (m // 3 == last or (m // 3 < 3 and last == m // 3 + 3))]
             for last in range(-1, 6)]
_ALLOWED2 = [[k for k in range(10)
              if not (P2_FACE[k] == last or (P2_FACE[k] < 3 and last == P2_FACE[k] + 3))]
             for last in range(-1, 6)]


class Solver:
    def __init__(self, verbose=False):
        self.tables = Tables(verbose)

    def solve(self, cube, max_length=30, timeout=2.0, quick=False, target=0):
        """Return a list of move names that solves `cube`.

        cube: a 54-character facelet string or a Cubie.
        max_length: longest solution accepted (30 always succeeds).
        timeout: seconds to keep looking for shorter solutions after the first.
        quick: stop at the first solution found.
        target: stop as soon as a solution of at most this many moves is found.
        Raises ValueError for an impossible cube or if nothing fits max_length.
        """
        if isinstance(cube, str):
            cube = Cubie.from_facelets(cube)
        cube.verify()
        T = self.tables
        tw, fl, sl, cp2, ep2, sp2 = T.tw, T.fl, T.sl, T.cp2, T.ep2, T.sp2
        pa1, pb1, pa2, pb2 = T.pa1, T.pb1, T.pa2, T.pb2
        deadline = time.perf_counter() + timeout
        best = None
        nodes = 0

        def dfs2(cp, ep, sp, depth, last, out):
            h = max(pa2[cp * 24 + sp], pb2[ep * 24 + sp])
            if h > depth:
                return False
            if depth == 0:
                return True
            for k in _ALLOWED2[last + 1]:
                out.append(k)
                if dfs2(cp2[cp * 10 + k], ep2[ep * 10 + k], sp2[sp * 10 + k],
                        depth - 1, P2_FACE[k], out):
                    return True
                out.pop()
            return False

        def leaf(path):
            nonlocal best
            limit = (len(best) - 1 if best is not None else max_length) - len(path)
            if limit < 0:
                return False
            c = cube
            for m in path:
                c = c.multiply(MOVES[m])
            cp, ep = rank_perm(c.cp), rank_perm(c.ep[:8])
            sp = rank_perm([e - 8 for e in c.ep[8:]])
            last = path[-1] // 3 if path else -1
            for d in range(max(pa2[cp * 24 + sp], pb2[ep * 24 + sp]), limit + 1):
                out = []
                if dfs2(cp, ep, sp, d, last, out):
                    best = path + [P2_MOVES[k] for k in out]
                    return quick or len(best) <= target
            return False

        path = []

        def dfs1(t, f, s, depth, last):
            nonlocal nodes
            if max(pa1[t * N_SLICE + s], pb1[f * N_SLICE + s]) > depth:
                return False
            if depth == 0:
                return leaf(path)
            nodes += 1
            if best is not None and not nodes & 1023 and time.perf_counter() > deadline:
                return True
            for m in _ALLOWED1[last + 1]:
                path.append(m)
                if dfs1(tw[t * 18 + m], fl[f * 18 + m], sl[s * 18 + m], depth - 1, m // 3):
                    return True
                path.pop()
            return False

        t0, f0, s0 = enc_twist(cube.co), enc_flip(cube.eo), enc_slice(cube.ep)
        for d1 in range(max_length + 1):
            if best is not None and d1 >= len(best):
                break
            path.clear()
            if dfs1(t0, f0, s0, d1, -1):
                break
        if best is None:
            raise ValueError(f"no solution of at most {max_length} moves found")
        if not apply_cubie(cube, [MOVE_NAMES[m] for m in best]).is_solved():
            raise AssertionError("internal error: solution does not solve the cube")
        return [MOVE_NAMES[m] for m in best]
