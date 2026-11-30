"""Cube models.

Two independent models live here and test each other:

* a *geometric sticker model*: every sticker has a 3-D position and a normal,
  and a face turn is a real 90 degree rotation of the stickers in one layer.
  It is the ground truth for what U, R, F, D, L, B mean;
* the *cubie model* (corner/edge permutations and orientations) the solver
  searches on. Its move tables and facelet tables are derived from the
  geometric model, never typed in by hand.

Facelet strings use the usual 54-character layout: faces in the order
U R F D L B, nine stickers each, read row by row as seen from outside the
cube (U with B on top, D with F on top, side faces with U on top).
"""
from itertools import product

FACE_ORDER = "URFDLB"
SOLVED = "".join(f * 9 for f in FACE_ORDER)
# move index = face * 3 + power; power 0 = clockwise, 1 = half turn, 2 = counter-clockwise
MOVE_NAMES = [f + s for f in FACE_ORDER for s in ("", "2", "'")]

_NORMAL = {"U": (0, 1, 0), "R": (1, 0, 0), "F": (0, 0, 1),
           "D": (0, -1, 0), "L": (-1, 0, 0), "B": (0, 0, -1)}
_FACE_OF_NORMAL = {v: k for k, v in _NORMAL.items()}


def facelet_index(pos, face):
    """Index 0..53 of the sticker at 3-D position `pos` showing on `face`.
    x points to R, y to U, z to F."""
    x, y, z = pos
    if face == "U":
        r, c = z + 1, x + 1
    elif face == "R":
        r, c = 1 - y, 1 - z
    elif face == "F":
        r, c = 1 - y, x + 1
    elif face == "D":
        r, c = 1 - z, x + 1
    elif face == "L":
        r, c = 1 - y, z + 1
    else:  # B
        r, c = 1 - y, 1 - x
    return FACE_ORDER.index(face) * 9 + 3 * r + c


# A clockwise quarter turn (seen from outside that face) and the layer it moves.
_TURNS = {
    "U": (lambda x, y, z: (-z, y, x), lambda p: p[1] == 1),
    "R": (lambda x, y, z: (x, z, -y), lambda p: p[0] == 1),
    "F": (lambda x, y, z: (y, -x, z), lambda p: p[2] == 1),
    "D": (lambda x, y, z: (z, y, -x), lambda p: p[1] == -1),
    "L": (lambda x, y, z: (x, -z, y), lambda p: p[0] == -1),
    "B": (lambda x, y, z: (-y, x, z), lambda p: p[2] == -1),
}


def _face_perms():
    perms = {}
    for face, (rot, in_layer) in _TURNS.items():
        perm = list(range(54))
        for pos in product((-1, 0, 1), repeat=3):
            if not in_layer(pos):
                continue
            for nf, nv in _NORMAL.items():
                if sum(p * n for p, n in zip(pos, nv)) != 1:
                    continue  # no sticker here
                new_pos, new_normal = rot(*pos), rot(*nv)
                perm[facelet_index(new_pos, _FACE_OF_NORMAL[new_normal])] = \
                    facelet_index(pos, nf)
        perms[face] = perm
    return perms


_FACE_PERMS = _face_perms()


def turn_facelets(state, move):
    """Apply move index `move` to a facelet list/string; returns a new list."""
    perm = _FACE_PERMS[FACE_ORDER[move // 3]]
    state = list(state)
    for _ in range(move % 3 + 1):
        state = [state[i] for i in perm]
    return state


def apply_moves(state, moves):
    """Apply a sequence of move names such as ["R", "U'", "F2"] to a facelet string."""
    state = list(state)
    for name in moves:
        state = turn_facelets(state, MOVE_NAMES.index(name))
    return "".join(state)


def parse_moves(text):
    """'R U2 F'' -> ['R', 'U2', "F'"]. Accepts R2' and R2 spelled either way."""
    out = []
    for tok in text.replace("\u2019", "'").split():
        face, rest = tok[0].upper(), tok[1:]
        if face not in FACE_ORDER or rest not in ("", "2", "'", "2'", "'2"):
            raise ValueError(f"cannot read move {tok!r} (use U R F D L B with ' or 2)")
        out.append(face + ("2" if "2" in rest else "'" if rest else ""))
    return out


# --- cubie model ---------------------------------------------------------

CORNER_FACES = ["URF", "UFL", "ULB", "UBR", "DFR", "DLF", "DBL", "DRB"]
EDGE_FACES = ["UR", "UF", "UL", "UB", "DR", "DF", "DL", "DB", "FR", "FL", "BL", "BR"]


def _slot_facelets(faces):
    pos = tuple(sum(_NORMAL[f][k] for f in faces) for k in range(3))
    return [facelet_index(pos, f) for f in faces]


CORNER_FACELETS = [_slot_facelets(f) for f in CORNER_FACES]
EDGE_FACELETS = [_slot_facelets(f) for f in EDGE_FACES]


class Cubie:
    """cp[i]/co[i]: which corner sits in slot i and how it is twisted (0..2);
    ep[i]/eo[i]: the same for edges (flip 0..1)."""
    __slots__ = ("cp", "co", "ep", "eo")

    def __init__(self, cp=None, co=None, ep=None, eo=None):
        self.cp = list(range(8)) if cp is None else list(cp)
        self.co = [0] * 8 if co is None else list(co)
        self.ep = list(range(12)) if ep is None else list(ep)
        self.eo = [0] * 12 if eo is None else list(eo)

    def multiply(self, other):
        """The cube after `self`, then `other` is applied."""
        cp = [self.cp[other.cp[c]] for c in range(8)]
        co = [(self.co[other.cp[c]] + other.co[c]) % 3 for c in range(8)]
        ep = [self.ep[other.ep[e]] for e in range(12)]
        eo = [(self.eo[other.ep[e]] + other.eo[e]) % 2 for e in range(12)]
        return Cubie(cp, co, ep, eo)

    def __eq__(self, o):
        return (self.cp, self.co, self.ep, self.eo) == (o.cp, o.co, o.ep, o.eo)

    def is_solved(self):
        return self == Cubie()

    @classmethod
    def from_facelets(cls, s):
        s = "".join(s).upper()
        if len(s) != 54 or any(ch not in FACE_ORDER for ch in s):
            raise ValueError("facelet string must be 54 characters from U R F D L B")
        for f in FACE_ORDER:
            if s.count(f) != 9:
                raise ValueError(f"colour {f} appears {s.count(f)} times, expected 9")
        cp, co, ep, eo = [0] * 8, [0] * 8, [0] * 12, [0] * 12
        for i, fl in enumerate(CORNER_FACELETS):
            ori = next((o for o in range(3) if s[fl[o]] in "UD"), None)
            if ori is None:
                raise ValueError(f"corner {CORNER_FACES[i]} has no U or D sticker")
            c1, c2 = s[fl[(ori + 1) % 3]], s[fl[(ori + 2) % 3]]
            for j, fs in enumerate(CORNER_FACES):
                if fs[1] == c1 and fs[2] == c2 and fs[0] == s[fl[ori]]:
                    cp[i], co[i] = j, ori
                    break
            else:
                raise ValueError(f"corner in slot {CORNER_FACES[i]} is not a real corner")
        for i, fl in enumerate(EDGE_FACELETS):
            a, b = s[fl[0]], s[fl[1]]
            for j, fs in enumerate(EDGE_FACES):
                if (a, b) == (fs[0], fs[1]):
                    ep[i], eo[i] = j, 0
                    break
                if (a, b) == (fs[1], fs[0]):
                    ep[i], eo[i] = j, 1
                    break
            else:
                raise ValueError(f"edge in slot {EDGE_FACES[i]} is not a real edge")
        return cls(cp, co, ep, eo)

    def verify(self):
        """Raise ValueError unless this cube can be reached by legal turns."""
        if sorted(self.cp) != list(range(8)):
            raise ValueError("a corner is missing or repeated")
        if sorted(self.ep) != list(range(12)):
            raise ValueError("an edge is missing or repeated")
        if sum(self.co) % 3:
            raise ValueError("a corner is twisted in place")
        if sum(self.eo) % 2:
            raise ValueError("an edge is flipped in place")
        if _parity(self.cp) != _parity(self.ep):
            raise ValueError("two pieces are swapped (parity error)")


def _parity(p):
    return sum(1 for i in range(len(p)) for j in range(i + 1, len(p)) if p[i] > p[j]) & 1


def _make_moves():
    basic = [Cubie.from_facelets(turn_facelets(SOLVED, f * 3)) for f in range(6)]
    moves = []
    for b in basic:
        m2 = b.multiply(b)
        moves += [b, m2, m2.multiply(b)]
    return moves


MOVES = _make_moves()


def apply_cubie(cube, moves):
    for name in moves:
        cube = cube.multiply(MOVES[MOVE_NAMES.index(name)])
    return cube
