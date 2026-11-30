# Rubik's Cube solver

A fast, dependency-light Rubik's Cube solver in Python using **Kociemba's two-phase algorithm**,
with a search that keeps improving until your time budget runs out. Give it more time and it
returns shorter solutions; around 20 moves is typical within a few seconds.

## Quick start

```bash
pip install -r requirements.txt      # only numpy
python -m cubesolver "R U R' U' R' F R2 U' R' U' R U R' F'"
```

```
Scramble: R U R' U' R' F R2 U' R' U' R U R' F'
Solution (11 moves, 1.07s): U F2 U' F2 D R2 B2 U B2 D' R2
```

The first run builds lookup tables (about 10 seconds) and caches them in
`~/.cache/cubesolver` (set `CUBESOLVER_CACHE` to use another folder). Later runs start instantly.

## Usage

```bash
python -m cubesolver "R U2 F' L"             # scramble given as moves applied to a solved cube
python -m cubesolver --facelets UUUU...      # a real cube, as 54 facelets (see below)
python -m cubesolver --random 30             # a random cube
python -m cubesolver --time 10 --target 19   # look for up to 10 s, stop early at 19 moves or fewer
python -m cubesolver --quick                 # first solution found (typically ~0.1 s, 23 moves)
python -m cubesolver --bench 50 --time 3 --target 20
```

As a library:

```python
from cubesolver import Solver, apply_moves, SOLVED

solver = Solver()
cube = apply_moves(SOLVED, ["R", "U", "F2"])
print(solver.solve(cube, timeout=3))      # ['F2', "U'", "R'"]
```

### Facelet format

54 characters, faces in the order **U R F D L B**, nine stickers each, every character
naming the face that sticker's colour belongs to when the cube is solved. Each face is read
row by row as seen from outside, with U having B at the top and D having F at the top.
A solved cube is `UUUUUUUUURRRRRRRRRFFFFFFFFFDDDDDDDDDLLLLLLLLLBBBBBBBBB`.
Impossible cubes (twisted corner, flipped edge, swapped pieces, wrong colour counts) are
rejected with a clear message.

Moves use standard notation: `U R F D L B`, with `'` for counter-clockwise and `2` for half turns.

## How it works

1. **Phase 1** searches for a short move sequence that takes the cube into the subgroup
   `<U, D, R2, L2, F2, B2>`: all corners untwisted, all edges unflipped and the four middle-layer
   edges back in the middle layer.
2. **Phase 2** solves the cube from there using only those ten moves.
3. Both phases are iterative-deepening A* searches guided by exact-distance pruning tables
   (about a million entries each) built by breadth-first search.
4. After the first solution, the search keeps lengthening phase 1 and shortening the allowed
   phase 2 until no shorter total is possible or time runs out.

Every solution is applied to the input cube and checked before it is returned.

## Correctness

The code has two independent models of the cube. A **geometric sticker model** rotates real 3-D
sticker positions, and the **cubie model** the solver uses has its move tables derived from it
rather than typed in. The tests check them against each other, check `U` and `R` against the
standard facelet strings, round-trip every coordinate, verify the move tables against the cubie
model, and solve special cases (superflip, a known example from the Kociemba project, every
single move, 25 random cubes) and confirm impossible cubes are rejected.

```bash
python -m unittest discover -s tests -v
```

## Measured performance

One core of a cloud VM, Python 3.12, 20 random cubes, 3 s budget, stopping early at 20 moves:
average 20.15 moves (18 to 22), average 1.5 s per cube. In `--quick` mode, 40 random cubes
averaged 23.2 moves in 0.12 s each (slowest 0.53 s). Results on your machine will differ.

## License

MIT

## make.fun entrypoint: `main.ts`
`main.ts` at the repository root is the same Kociemba two-phase solver, ported to TypeScript for make.fun's
"Build the best Rubik's Cube solver" bounty harness: Node 22, no dependencies, no build step. It reads every
`<id>/cube.txt` under `$MAKEFUN_INPUT_DIR` (default `/input`) and writes `<id>/solution.txt` under
`$MAKEFUN_OUTPUT_DIR` (default `/output`):

```shell
MAKEFUN_INPUT_DIR=practice/input MAKEFUN_OUTPUT_DIR=out node main.ts
```

The search is cut by a fixed count of phase-1 nodes (`CUBESOLVER_NODES`, default 1,200,000 per cube), never by the
clock, so two executions on the same set write the same bytes.
