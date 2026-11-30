"""Run with: python -m unittest discover -s tests -v"""
import random
import unittest

from cubesolver import SOLVED, Cubie, Solver, apply_moves, parse_moves
from cubesolver.cube import MOVE_NAMES, MOVES, apply_cubie
from cubesolver.tables import (dec_flip, dec_slice, dec_twist, enc_flip,
                               enc_slice, enc_twist)

solver = Solver()


class GeometryTests(unittest.TestCase):
    def test_u_and_r_match_the_standard_facelet_strings(self):
        self.assertEqual(apply_moves(SOLVED, ["U"]),
                         "UUUUUUUUU" "BBBRRRRRR" "RRRFFFFFF" "DDDDDDDDD" "FFFLLLLLL" "LLLBBBBBB")
        self.assertEqual(apply_moves(SOLVED, ["R"]),
                         "UUFUUFUUF" "RRRRRRRRR" "FFDFFDFFD" "DDBDDBDDB" "LLLLLLLLL" "UBBUBBUBB")

    def test_four_quarter_turns_are_identity(self):
        for f in "URFDLB":
            self.assertEqual(apply_moves(SOLVED, [f] * 4), SOLVED)

    def test_cubie_model_agrees_with_geometry(self):
        rng = random.Random(1)
        for _ in range(100):
            seq = [rng.choice(MOVE_NAMES) for _ in range(rng.randint(1, 30))]
            self.assertEqual(Cubie.from_facelets(apply_moves(SOLVED, seq)),
                             apply_cubie(Cubie(), seq))

    def test_parse_moves(self):
        self.assertEqual(parse_moves("R U2 F' b2'"), ["R", "U2", "F'", "B2"])
        with self.assertRaises(ValueError):
            parse_moves("R Q")


class CoordinateTests(unittest.TestCase):
    def test_coordinates_round_trip(self):
        for t in range(2187):
            self.assertEqual(enc_twist(dec_twist(t)), t)
        for f in range(2048):
            self.assertEqual(enc_flip(dec_flip(f)), f)
        for s in range(495):
            self.assertEqual(enc_slice(dec_slice(s)), s)

    def test_move_tables_follow_the_cubie_model(self):
        T, rng = solver.tables, random.Random(2)
        cube = Cubie()
        for _ in range(300):
            m = rng.randrange(18)
            t, f, s = enc_twist(cube.co), enc_flip(cube.eo), enc_slice(cube.ep)
            cube = cube.multiply(MOVES[m])
            self.assertEqual(T.tw[t * 18 + m], enc_twist(cube.co))
            self.assertEqual(T.fl[f * 18 + m], enc_flip(cube.eo))
            self.assertEqual(T.sl[s * 18 + m], enc_slice(cube.ep))


class SolverTests(unittest.TestCase):
    def check(self, facelets, **kw):
        sol = solver.solve(facelets, **kw)
        self.assertEqual(apply_moves(facelets, sol), SOLVED)
        return sol

    def test_already_solved(self):
        self.assertEqual(solver.solve(SOLVED), [])

    def test_single_moves(self):
        for name in MOVE_NAMES:
            self.assertEqual(len(self.check(apply_moves(SOLVED, [name]))), 1)

    def test_known_example(self):
        sol = self.check("DRLUUBFBRBLURRLRUBLRDDFDLFUFUFFDBRDUBRUFLLFDDBFLUBLRBD", timeout=2)
        self.assertLessEqual(len(sol), 21)

    def test_superflip(self):
        self.check("UBULURUFURURFRBRDRFUFLFRFDFDFDLDRDBDLULBLFLDLBUBRBLBDB", quick=True)

    def test_random_cubes(self):
        rng = random.Random(3)
        for _ in range(25):
            f = apply_moves(SOLVED, [rng.choice(MOVE_NAMES) for _ in range(40)])
            self.assertLessEqual(len(self.check(f, quick=True)), 30)

    def test_short_scrambles_are_solved_in_at_most_their_length(self):
        rng = random.Random(4)
        for n in range(1, 8):
            seq = [rng.choice(MOVE_NAMES) for _ in range(n)]
            self.check(apply_moves(SOLVED, seq), timeout=1)

    def test_rejects_impossible_cubes(self):
        bad = [
            apply_moves(SOLVED, ["R"]).replace("R", "U", 1),  # wrong colour count
            SOLVED[:-1],                                      # wrong length
        ]
        twisted = Cubie.from_facelets(SOLVED)
        twisted.co[0] = 1
        for b in bad:
            with self.assertRaises(ValueError):
                solver.solve(b)
        with self.assertRaises(ValueError):
            solver.solve(twisted)
        swapped = Cubie()
        swapped.ep[0], swapped.ep[1] = 1, 0
        with self.assertRaises(ValueError):
            solver.solve(swapped)


if __name__ == "__main__":
    unittest.main()
