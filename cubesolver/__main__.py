"""Command line: python -m cubesolver "R U R' U'"  (see --help)."""
import argparse
import random
import sys
import time

from . import SOLVED, Solver, apply_moves, parse_moves
from .cube import MOVE_NAMES


def main(argv=None):
    ap = argparse.ArgumentParser(
        prog="cubesolver", description="Solve a Rubik's Cube (Kociemba two-phase).")
    ap.add_argument("scramble", nargs="?",
                    help="moves that scramble a solved cube, e.g. \"R U R' F2\"")
    ap.add_argument("--facelets", metavar="STR",
                    help="54 characters (U R F D L B faces, nine stickers each) instead of a scramble")
    ap.add_argument("--random", type=int, nargs="?", const=25, metavar="N",
                    help="solve a random cube scrambled with N moves (default 25)")
    ap.add_argument("--time", type=float, default=2.0, metavar="SEC",
                    help="seconds spent looking for shorter solutions (default 2)")
    ap.add_argument("--target", type=int, default=0, metavar="N",
                    help="stop as soon as a solution of N moves or fewer is found")
    ap.add_argument("--quick", action="store_true", help="return the first solution found")
    ap.add_argument("--bench", type=int, metavar="N", help="solve N random cubes and print statistics")
    args = ap.parse_args(argv)

    solver = Solver(verbose=True)
    try:
        if args.bench:
            return bench(solver, args)
        if args.facelets:
            state, shown = args.facelets.strip().upper(), None
        elif args.random is not None:
            moves = [random.choice(MOVE_NAMES) for _ in range(args.random)]
            state, shown = apply_moves(SOLVED, moves), " ".join(moves)
        elif args.scramble:
            moves = parse_moves(args.scramble)
            state, shown = apply_moves(SOLVED, moves), " ".join(moves)
        else:
            ap.print_help()
            return 2
        if shown:
            print("Scramble:", shown)
        t0 = time.perf_counter()
        solution = solver.solve(state, timeout=args.time, quick=args.quick, target=args.target)
        dt = time.perf_counter() - t0
    except ValueError as e:
        print("Error:", e, file=sys.stderr)
        return 1
    assert apply_moves(state, solution) == SOLVED
    print(f"Solution ({len(solution)} moves, {dt:.2f}s):", " ".join(solution) or "(already solved)")
    return 0


def bench(solver, args):
    lengths, times = [], []
    for _ in range(args.bench):
        state = apply_moves(SOLVED, [random.choice(MOVE_NAMES) for _ in range(40)])
        t0 = time.perf_counter()
        sol = solver.solve(state, timeout=args.time, quick=args.quick, target=args.target)
        times.append(time.perf_counter() - t0)
        lengths.append(len(sol))
        assert apply_moves(state, sol) == SOLVED
    print(f"{args.bench} random cubes, all solved and verified")
    print(f"moves: average {sum(lengths) / len(lengths):.2f}, shortest {min(lengths)}, longest {max(lengths)}")
    print(f"time:  average {sum(times) / len(times):.2f}s, slowest {max(times):.2f}s")
    return 0


if __name__ == "__main__":
    sys.exit(main())
