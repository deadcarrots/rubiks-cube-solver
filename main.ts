// Rubik's Cube solver for a make.fun set: main.ts at the repository root, run as `node /bot/main.ts` on Node 22.
//
// Kociemba's two-phase algorithm, ported from this repository's Python package (cubesolver/). The move tables and the
// facelet model are derived from a geometric sticker model at start-up, never typed in by hand, so the cubie model the
// search runs on is the same cube the checker replays. Everything the entry runs is in this repository and Node's
// built-ins; nothing is installed and nothing is read outside /input and /output.
//
// Determinism: the search is cut by a count of phase-1 nodes, never by the clock, so two executions on the same set
// write the same bytes. Each cube gets its own fixed budget from the set's total, so a set has one wall of work.
import { mkdirSync, readdirSync, readFileSync, writeFileSync } from 'node:fs';
import { join } from 'node:path';

const FACE_ORDER = 'URFDLB';
const MOVE_NAMES: string[] = [];
for (const f of FACE_ORDER) for (const s of ['', '2', "'"]) MOVE_NAMES.push(f + s);

type Cubie = { cp: number[]; co: number[]; ep: number[]; eo: number[] };

// --- the geometry: a clockwise quarter turn of a face is a real rotation of its stickers ---

const NORMALS: number[][] = [
  [0, 1, 0], // U
  [1, 0, 0], // R
  [0, 0, 1], // F
  [0, -1, 0], // D
  [-1, 0, 0], // L
  [0, 0, -1], // B
];

const faceOfNormal = (n: number[]): number => NORMALS.findIndex((v) => v[0] === n[0] && v[1] === n[1] && v[2] === n[2]);

/** Index 0..53 of the sticker at 3-D position (x to R, y to U, z to F) showing on `face`. */
function faceletIndex(x: number, y: number, z: number, face: number): number {
  let r: number;
  let c: number;
  switch (face) {
    case 0: r = z + 1; c = x + 1; break; // U
    case 1: r = 1 - y; c = 1 - z; break; // R
    case 2: r = 1 - y; c = x + 1; break; // F
    case 3: r = 1 - z; c = x + 1; break; // D
    case 4: r = 1 - y; c = z + 1; break; // L
    default: r = 1 - y; c = 1 - x; break; // B
  }
  return face * 9 + 3 * r + c;
}

type Turn = { rot: (p: number[]) => number[]; layer: (p: number[]) => boolean };

const TURNS: Turn[] = [
  { rot: ([x, y, z]) => [-z, y, x], layer: ([, y]) => y === 1 }, // U
  { rot: ([x, y, z]) => [x, z, -y], layer: ([x]) => x === 1 }, // R
  { rot: ([x, y, z]) => [y, -x, z], layer: ([, , z]) => z === 1 }, // F
  { rot: ([x, y, z]) => [z, y, -x], layer: ([, y]) => y === -1 }, // D
  { rot: ([x, y, z]) => [x, -z, y], layer: ([x]) => x === -1 }, // L
  { rot: ([x, y, z]) => [-y, x, z], layer: ([, , z]) => z === -1 }, // B
];

/** FACE_PERMS[f][newFacelet] = the facelet that moves there on one clockwise quarter turn of face f. */
const FACE_PERMS: number[][] = TURNS.map(({ rot, layer }) => {
  const perm = new Array<number>(54);
  for (let i = 0; i < 54; i++) perm[i] = i;
  for (const x of [-1, 0, 1]) {
    for (const y of [-1, 0, 1]) {
      for (const z of [-1, 0, 1]) {
        const pos = [x, y, z];
        if (!layer(pos)) continue;
        for (let nf = 0; nf < 6; nf++) {
          const nv = NORMALS[nf];
          if (x * nv[0] + y * nv[1] + z * nv[2] !== 1) continue; // no sticker here
          const np = rot(pos);
          const nn = rot(nv);
          perm[faceletIndex(np[0], np[1], np[2], faceOfNormal(nn))] = faceletIndex(x, y, z, nf);
        }
      }
    }
  }
  return perm;
});

function turnFacelets(state: number[], move: number): number[] {
  const perm = FACE_PERMS[(move / 3) | 0];
  let chars = state.slice();
  for (let k = 0; k <= move % 3; k++) {
    const next = new Array<number>(54);
    for (let i = 0; i < 54; i++) next[i] = chars[perm[i]];
    chars = next;
  }
  return chars;
}

// --- the cubie model the search runs on ---

const CORNER_FACES = ['URF', 'UFL', 'ULB', 'UBR', 'DFR', 'DLF', 'DBL', 'DRB'];
const EDGE_FACES = ['UR', 'UF', 'UL', 'UB', 'DR', 'DF', 'DL', 'DB', 'FR', 'FL', 'BL', 'BR'];

function slotFacelets(faces: string): number[] {
  const idx = [...faces].map((ch) => FACE_ORDER.indexOf(ch));
  const pos = [0, 1, 2].map((k) => idx.reduce((s, f) => s + NORMALS[f][k], 0));
  return idx.map((f) => faceletIndex(pos[0], pos[1], pos[2], f));
}

const CORNER_FACELETS = CORNER_FACES.map(slotFacelets);
const EDGE_FACELETS = EDGE_FACES.map(slotFacelets);

const SOLVED: number[] = [];
for (let f = 0; f < 6; f++) for (let i = 0; i < 9; i++) SOLVED.push(f * 9 + i);

const identity = (): Cubie => ({
  cp: [0, 1, 2, 3, 4, 5, 6, 7],
  co: [0, 0, 0, 0, 0, 0, 0, 0],
  ep: [0, 1, 2, 3, 4, 5, 6, 7, 8, 9, 10, 11],
  eo: [0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0],
});

/** The cube after `a`, then `b` applied. */
function multiply(a: Cubie, b: Cubie): Cubie {
  const cp = new Array<number>(8);
  const co = new Array<number>(8);
  const ep = new Array<number>(12);
  const eo = new Array<number>(12);
  for (let c = 0; c < 8; c++) {
    cp[c] = a.cp[b.cp[c]];
    co[c] = (a.co[b.cp[c]] + b.co[c]) % 3;
  }
  for (let e = 0; e < 12; e++) {
    ep[e] = a.ep[b.ep[e]];
    eo[e] = (a.eo[b.ep[e]] + b.eo[e]) % 2;
  }
  return { cp, co, ep, eo };
}

const isSolved = (c: Cubie): boolean => {
  for (let i = 0; i < 8; i++) if (c.cp[i] !== i || c.co[i] !== 0) return false;
  for (let i = 0; i < 12; i++) if (c.ep[i] !== i || c.eo[i] !== 0) return false;
  return true;
};

/** The cubie cube a facelet string names, or null when it names none a cube can be in. */
function fromFacelets(text: string): Cubie | null {
  const s = text.trim().toUpperCase();
  if (!/^[URFDLB]{54}$/.test(s)) return null;
  const c = identity();
  const seenC = new Set<number>();
  const seenE = new Set<number>();
  for (let i = 0; i < 8; i++) {
    const fl = CORNER_FACELETS[i];
    let ori = -1;
    for (let o = 0; o < 3; o++) if (s[fl[o]] === 'U' || s[fl[o]] === 'D') { ori = o; break; }
    if (ori < 0) return null;
    const c0 = s[fl[ori]];
    const c1 = s[fl[(ori + 1) % 3]];
    const c2 = s[fl[(ori + 2) % 3]];
    const j = CORNER_FACES.findIndex((fs) => fs[0] === c0 && fs[1] === c1 && fs[2] === c2);
    if (j < 0 || seenC.has(j)) return null;
    seenC.add(j);
    c.cp[i] = j;
    c.co[i] = ori;
  }
  for (let i = 0; i < 12; i++) {
    const fl = EDGE_FACELETS[i];
    const a = s[fl[0]];
    const b = s[fl[1]];
    let j = EDGE_FACES.findIndex((fs) => fs[0] === a && fs[1] === b);
    let o = 0;
    if (j < 0) {
      j = EDGE_FACES.findIndex((fs) => fs[0] === b && fs[1] === a);
      o = 1;
    }
    if (j < 0 || seenE.has(j)) return null;
    seenE.add(j);
    c.ep[i] = j;
    c.eo[i] = o;
  }
  return c;
}

/** The 18 moves: face * 3 + power, power 0 clockwise, 1 half turn, 2 counter-clockwise. */
const MOVES: Cubie[] = (() => {
  const basic: Cubie[] = [];
  for (let f = 0; f < 6; f++) {
    const cube = fromFacelets(turnFacelets(SOLVED, f * 3).map((v) => FACE_ORDER[(v / 9) | 0]).join(''));
    if (cube === null) throw new Error('internal error: a face turn names no cube');
    basic.push(cube);
  }
  const out: Cubie[] = [];
  for (const b of basic) {
    const half = multiply(b, b);
    out.push(b, half, multiply(half, b));
  }
  return out;
})();

// --- coordinates, move tables and pruning tables ---

const N_TWIST = 2187;
const N_FLIP = 2048;
const N_SLICE = 495;
const N_PERM8 = 40320;
const N_SP = 24;

const P2_MOVES = [0, 1, 2, 9, 10, 11, 4, 13, 7, 16];
const P2_FACE = [0, 0, 0, 3, 3, 3, 1, 4, 2, 5];

const FACT = [1, 1, 2, 6, 24, 120, 720, 5040, 40320];
const COMB: number[][] = (() => {
  const t: number[][] = [];
  for (let n = 0; n <= 12; n++) {
    t.push([]);
    for (let k = 0; k <= 12; k++) {
      if (k > n) t[n].push(0);
      else if (k === 0 || k === n) t[n].push(1);
      else t[n].push(t[n - 1][k - 1] + t[n - 1][k]);
    }
  }
  return t;
})();

const encTwist = (co: number[]): number => {
  let t = 0;
  for (let i = 0; i < 7; i++) t = 3 * t + co[i];
  return t;
};
const decTwist = (t0: number): number[] => {
  const co = new Array<number>(8).fill(0);
  let t = t0;
  let sum = 0;
  for (let i = 6; i >= 0; i--) {
    co[i] = t % 3;
    sum += co[i];
    t = (t - co[i]) / 3;
  }
  co[7] = (3 - (sum % 3)) % 3;
  return co;
};
const encFlip = (eo: number[]): number => {
  let f = 0;
  for (let i = 0; i < 11; i++) f = 2 * f + eo[i];
  return f;
};
const decFlip = (f0: number): number[] => {
  const eo = new Array<number>(12).fill(0);
  let f = f0;
  let sum = 0;
  for (let i = 10; i >= 0; i--) {
    eo[i] = f & 1;
    sum += eo[i];
    f >>= 1;
  }
  eo[11] = sum & 1;
  return eo;
};
const encSlice = (ep: number[]): number => {
  let n = 0;
  let k = 0;
  for (let i = 0; i < 12; i++) {
    if (ep[i] >= 8) {
      n += COMB[i][k + 1];
      k++;
    }
  }
  return n;
};
const decSlice = (n0: number): number[] => {
  const pos: number[] = [];
  let n = n0;
  let k = 4;
  let p = 11;
  while (k > 0) {
    while (COMB[p][k] > n) p--;
    pos.push(p);
    n -= COMB[p][k];
    k--;
    p--;
  }
  const onSlice = new Array<boolean>(12).fill(false);
  for (const q of pos) onSlice[q] = true;
  const arr = new Array<number>(12);
  let low = 0;
  let high = 8;
  for (let i = 0; i < 12; i++) arr[i] = onSlice[i] ? high++ : low++;
  return arr;
};

/** Lexicographic rank of a permutation of 0..n-1, read from p[offset .. offset+n-1]. */
function rankPerm(p: ArrayLike<number>, n: number = p.length, offset: number = 0): number {
  let r = 0;
  for (let i = 0; i < n - 1; i++) {
    const v = p[offset + i];
    let smaller = 0;
    for (let j = i + 1; j < n; j++) if (p[offset + j] < v) smaller++;
    r += smaller * FACT[n - 1 - i];
  }
  return r;
}

type Tables = {
  tw: Int16Array;
  fl: Int16Array;
  sl: Int16Array;
  cp2: Int32Array;
  ep2: Int32Array;
  sp2: Int8Array;
  pa1: Uint8Array;
  pb1: Uint8Array;
  pa2: Uint8Array;
  pb2: Uint8Array;
};

/** Breadth-first distances over the pairs (a, b), from (goalA, goalB). */
function bfs(aMove: Int16Array, aSize: number, bMove: Int16Array, bSize: number, nm: number, goalA: number, goalB: number): Uint8Array {
  const total = aSize * bSize;
  const dist = new Uint8Array(total).fill(255);
  const queue = new Int32Array(total);
  let head = 0;
  let tail = 0;
  const start = goalA * bSize + goalB;
  dist[start] = 0;
  queue[tail++] = start;
  while (head < tail) {
    const s = queue[head++];
    const d = dist[s] + 1;
    const a = (s / bSize) | 0;
    const b = s - a * bSize;
    const ao = a * nm;
    const bo = b * nm;
    for (let m = 0; m < nm; m++) {
      const t = aMove[ao + m] * bSize + bMove[bo + m];
      if (dist[t] === 255) {
        dist[t] = d;
        queue[tail++] = t;
      }
    }
  }
  return dist;
}

/** Every permutation of 0..n-1, packed n bytes a row, row k the k-th in lexicographic order (its rank). */
function permsByRank(n: number): Uint8Array {
  const count = FACT[n];
  const out = new Uint8Array(count * n);
  const cur = [...Array(n).keys()];
  let row = 0;
  for (;;) {
    out.set(cur, row * n);
    row++;
    let i = n - 2;
    while (i >= 0 && cur[i] > cur[i + 1]) i--;
    if (i < 0) break;
    let j = n - 1;
    while (cur[j] < cur[i]) j--;
    const t = cur[i];
    cur[i] = cur[j];
    cur[j] = t;
    for (let a = i + 1, b = n - 1; a < b; a++, b--) {
      const u = cur[a];
      cur[a] = cur[b];
      cur[b] = u;
    }
  }
  if (row !== count) throw new Error(`internal error: ${row} permutations of ${n}, expected ${count}`);
  return out;
}

function buildTables(): Tables {
  const tw = new Int16Array(N_TWIST * 18);
  for (let t = 0; t < N_TWIST; t++) {
    const co = decTwist(t);
    for (let m = 0; m < 18; m++) {
      const mv = MOVES[m];
      const next = new Array<number>(8);
      for (let c = 0; c < 8; c++) next[c] = (co[mv.cp[c]] + mv.co[c]) % 3;
      tw[t * 18 + m] = encTwist(next);
    }
  }
  const fl = new Int16Array(N_FLIP * 18);
  for (let f = 0; f < N_FLIP; f++) {
    const eo = decFlip(f);
    for (let m = 0; m < 18; m++) {
      const mv = MOVES[m];
      const next = new Array<number>(12);
      for (let e = 0; e < 12; e++) next[e] = (eo[mv.ep[e]] + mv.eo[e]) % 2;
      fl[f * 18 + m] = encFlip(next);
    }
  }
  const sl = new Int16Array(N_SLICE * 18);
  for (let s = 0; s < N_SLICE; s++) {
    const ep = decSlice(s);
    for (let m = 0; m < 18; m++) {
      const mv = MOVES[m];
      const next = new Array<number>(12);
      for (let e = 0; e < 12; e++) next[e] = ep[mv.ep[e]];
      sl[s * 18 + m] = encSlice(next);
    }
  }

  const perms8 = permsByRank(8);
  const cp2 = new Int32Array(N_PERM8 * 10);
  const ep2 = new Int32Array(N_PERM8 * 10);
  const row = new Array<number>(8);
  const next = new Array<number>(8);
  for (let r = 0; r < N_PERM8; r++) {
    for (let i = 0; i < 8; i++) row[i] = perms8[r * 8 + i];
    for (let k = 0; k < 10; k++) {
      const mv = MOVES[P2_MOVES[k]];
      for (let i = 0; i < 8; i++) next[i] = row[mv.cp[i]];
      cp2[r * 10 + k] = rankPerm(next);
      for (let i = 0; i < 8; i++) next[i] = row[mv.ep[i]];
      ep2[r * 10 + k] = rankPerm(next);
    }
  }

  const sp2 = new Int8Array(N_SP * 10);
  const perms4 = permsByRank(4);
  const s4 = new Array<number>(4);
  for (let r = 0; r < N_SP; r++) {
    for (let i = 0; i < 4; i++) s4[i] = perms4[r * 4 + i];
    for (let k = 0; k < 10; k++) {
      const mv = MOVES[P2_MOVES[k]];
      const moved = new Array<number>(4);
      for (let i = 0; i < 4; i++) moved[i] = s4[mv.ep[8 + i] - 8];
      sp2[r * 10 + k] = rankPerm(moved);
    }
  }

  const SLICE_SOLVED = encSlice([0, 1, 2, 3, 4, 5, 6, 7, 10, 11, 8, 9]);
  return {
    tw, fl, sl, cp2, ep2, sp2,
    pa1: bfs(tw, N_TWIST, sl, N_SLICE, 18, 0, SLICE_SOLVED),
    pb1: bfs(fl, N_FLIP, sl, N_SLICE, 18, 0, SLICE_SOLVED),
    pa2: bfs(cp2, N_PERM8, sp2, N_SP, 10, 0, 0),
    pb2: bfs(ep2, N_PERM8, sp2, N_SP, 10, 0, 0),
  };
}

// --- the search ---

const ALLOWED1: number[][] = [];
const ALLOWED2: number[][] = [];
for (let last = -1; last <= 5; last++) {
  ALLOWED1.push([...Array(18).keys()].filter((m) => {
    const face = (m / 3) | 0;
    return !(face === last || (face < 3 && last === face + 3));
  }));
  ALLOWED2.push([...Array(10).keys()].filter((k) => !(P2_FACE[k] === last || (P2_FACE[k] < 3 && last === P2_FACE[k] + 3))));
}

/**
 * A fixed count of phase-1 nodes a cube may search, so the answer never depends on the clock: about 12 s for a full
 * 10-cube set here, well inside the harness's 60 s wall, and the same bytes on every execution.
 */
const NODES_PER_CUBE = Number(process.env.CUBESOLVER_NODES ?? 1_200_000);
const MAX_LENGTH = 30;

type Solution = { moves: number[]; nodes: number };

function solve(cube: Cubie, T: Tables, nodeBudget: number): Solution {
  const { tw, fl, sl, cp2, ep2, sp2, pa1, pb1, pa2, pb2 } = T;
  let best: number[] | null = null;
  let nodes = 0;
  let outOfNodes = false;

  const p2Path = new Array<number>(MAX_LENGTH).fill(0);
  const p1Path = new Array<number>(MAX_LENGTH).fill(0);

  // One preallocated cubie state per phase-1 level, so a leaf applies its path without allocating.
  const levelCp: number[][] = [];
  const levelCo: number[][] = [];
  const levelEp: number[][] = [];
  const levelEo: number[][] = [];
  for (let i = 0; i <= MAX_LENGTH; i++) {
    levelCp.push(new Array<number>(8).fill(0));
    levelCo.push(new Array<number>(8).fill(0));
    levelEp.push(new Array<number>(12).fill(0));
    levelEo.push(new Array<number>(12).fill(0));
  }
  const tail = new Array<number>(4).fill(0);

  const dfs2 = (cp: number, ep: number, sp: number, depth: number, last: number, d2len: number): boolean => {
    if (Math.max(pa2[cp * 24 + sp], pb2[ep * 24 + sp]) > depth) return false;
    if (depth === 0) return true;
    const allowed = ALLOWED2[last + 1];
    for (let i = 0; i < allowed.length; i++) {
      const k = allowed[i];
      p2Path[d2len] = k;
      if (dfs2(cp2[cp * 10 + k], ep2[ep * 10 + k], sp2[sp * 10 + k], depth - 1, P2_FACE[k], d2len + 1)) return true;
    }
    return false;
  };

  const leaf = (depth1: number): boolean => {
    const limit = (best !== null ? best.length - 1 : MAX_LENGTH) - depth1;
    if (limit < 0) return false;
    const cp0 = levelCp[0];
    const co0 = levelCo[0];
    const ep0 = levelEp[0];
    const eo0 = levelEo[0];
    for (let i = 0; i < 8; i++) { cp0[i] = cube.cp[i]; co0[i] = cube.co[i]; }
    for (let i = 0; i < 12; i++) { ep0[i] = cube.ep[i]; eo0[i] = cube.eo[i]; }
    for (let k = 0; k < depth1; k++) {
      const mv = MOVES[p1Path[k]];
      const cpP = levelCp[k];
      const coP = levelCo[k];
      const epP = levelEp[k];
      const eoP = levelEo[k];
      const cpN = levelCp[k + 1];
      const coN = levelCo[k + 1];
      const epN = levelEp[k + 1];
      const eoN = levelEo[k + 1];
      for (let c = 0; c < 8; c++) {
        const f = mv.cp[c];
        cpN[c] = cpP[f];
        coN[c] = (coP[f] + mv.co[c]) % 3;
      }
      for (let e = 0; e < 12; e++) {
        const f = mv.ep[e];
        epN[e] = epP[f];
        eoN[e] = (eoP[f] + mv.eo[e]) % 2;
      }
    }
    const epLeaf = levelEp[depth1];
    const cp = rankPerm(levelCp[depth1], 8);
    const ep = rankPerm(epLeaf, 8);
    tail[0] = epLeaf[8] - 8;
    tail[1] = epLeaf[9] - 8;
    tail[2] = epLeaf[10] - 8;
    tail[3] = epLeaf[11] - 8;
    const sp = rankPerm(tail, 4);
    const last = depth1 > 0 ? (p1Path[depth1 - 1] / 3) | 0 : -1;
    let h = Math.max(pa2[cp * 24 + sp], pb2[ep * 24 + sp]);
    for (let d = h; d <= limit; d++) {
      if (dfs2(cp, ep, sp, d, last, 0)) {
        const sol = new Array<number>(depth1 + d);
        for (let i = 0; i < depth1; i++) sol[i] = p1Path[i];
        for (let i = 0; i < d; i++) sol[depth1 + i] = P2_MOVES[p2Path[i]];
        best = sol;
        return best.length === 0;
      }
    }
    return false;
  };

  const dfs1 = (t: number, f: number, s: number, depth: number, last: number, len: number): boolean => {
    if (Math.max(pa1[t * 495 + s], pb1[f * 495 + s]) > depth) return false;
    if (depth === 0) return leaf(len);
    nodes++;
    if (best !== null && nodes > nodeBudget) {
      outOfNodes = true;
      return true;
    }
    const allowed = ALLOWED1[last + 1];
    for (let i = 0; i < allowed.length; i++) {
      const m = allowed[i];
      p1Path[len] = m;
      if (dfs1(tw[t * 18 + m], fl[f * 18 + m], sl[s * 18 + m], depth - 1, (m / 3) | 0, len + 1)) return true;
    }
    return false;
  };

  const t0 = encTwist(cube.co);
  const f0 = encFlip(cube.eo);
  const s0 = encSlice(cube.ep);
  for (let d1 = 0; d1 <= MAX_LENGTH; d1++) {
    if (best !== null && d1 >= best.length) break;
    if (outOfNodes) break;
    if (dfs1(t0, f0, s0, d1, -1, 0)) break;
  }

  const moves = best as number[] | null;
  if (moves === null) return { moves: [], nodes };
  return { moves, nodes };
}

// --- the run: one process, every instance of the set, answers under /output ---

const INPUT_DIR = process.env.MAKEFUN_INPUT_DIR ?? '/input';
const OUTPUT_DIR = process.env.MAKEFUN_OUTPUT_DIR ?? '/output';

const T = buildTables();

const ids = readdirSync(INPUT_DIR).sort();
for (const id of ids) {
  const text = readFileSync(join(INPUT_DIR, id, 'cube.txt'), 'utf8');
  const cube = fromFacelets(text);
  let answer = '';
  if (cube !== null) {
    const solution = solve(cube, T, NODES_PER_CUBE);
    answer = solution.moves.map((m) => MOVE_NAMES[m]).join(' ');
  }
  mkdirSync(join(OUTPUT_DIR, id), { recursive: true });
  writeFileSync(join(OUTPUT_DIR, id, 'solution.txt'), answer + '\n');
}
