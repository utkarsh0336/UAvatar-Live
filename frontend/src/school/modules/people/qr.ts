// QR code encoder (ISO/IEC 18004), without any dependency.
//
// The text is written in byte mode as its UTF-8 bytes. The smallest version
// (1 to 40) that holds it at the chosen error correction level is used, all
// eight masks are tried, and the one with the lowest penalty is kept.
//
// qrMatrix() gives the modules without the quiet zone (true = dark).
// qrPath() gives one SVG path with a quiet zone of 4 modules on each side.

type Level = "L" | "M" | "Q" | "H";

// Row of a level in the two tables below.
const LEVEL_ROW: Record<Level, number> = { L: 0, M: 1, Q: 2, H: 3 };

// The two bits of a level in the format information.
const LEVEL_FORMAT_BITS: Record<Level, number> = { L: 1, M: 0, Q: 3, H: 2 };

// Error correction codewords in each block, by level (L, M, Q, H) and
// version (index 1 to 40; index 0 is unused).
const ECC_PER_BLOCK: readonly (readonly number[])[] = [
  [0, 7, 10, 15, 20, 26, 18, 20, 24, 30, 18, 20, 24, 26, 30, 22, 24, 28, 30, 28, 28, 28, 28, 30, 30, 26, 28, 30, 30, 30, 30, 30, 30, 30, 30, 30, 30, 30, 30, 30, 30],
  [0, 10, 16, 26, 18, 24, 16, 18, 22, 22, 26, 30, 22, 22, 24, 24, 28, 28, 26, 26, 26, 26, 28, 28, 28, 28, 28, 28, 28, 28, 28, 28, 28, 28, 28, 28, 28, 28, 28, 28, 28],
  [0, 13, 22, 18, 26, 18, 24, 18, 22, 20, 24, 28, 26, 24, 20, 30, 24, 28, 28, 26, 30, 28, 30, 30, 30, 30, 28, 30, 30, 30, 30, 30, 30, 30, 30, 30, 30, 30, 30, 30, 30],
  [0, 17, 28, 22, 16, 22, 28, 26, 26, 24, 28, 24, 28, 22, 24, 24, 30, 28, 28, 26, 28, 30, 24, 30, 30, 30, 30, 30, 30, 30, 30, 30, 30, 30, 30, 30, 30, 30, 30, 30, 30],
];

// Number of error correction blocks, by level (L, M, Q, H) and version.
const BLOCK_COUNT: readonly (readonly number[])[] = [
  [0, 1, 1, 1, 1, 1, 2, 2, 2, 2, 4, 4, 4, 4, 4, 6, 6, 6, 6, 7, 8, 8, 9, 9, 10, 12, 12, 12, 13, 14, 15, 16, 17, 18, 19, 19, 20, 21, 22, 24, 25],
  [0, 1, 1, 1, 2, 2, 4, 4, 4, 5, 5, 5, 8, 9, 9, 10, 10, 11, 13, 14, 16, 17, 17, 18, 20, 21, 23, 25, 26, 28, 29, 31, 33, 35, 37, 38, 40, 43, 45, 47, 49],
  [0, 1, 1, 2, 2, 4, 4, 6, 6, 8, 8, 8, 10, 12, 16, 12, 17, 16, 18, 21, 20, 23, 23, 25, 27, 29, 34, 34, 35, 38, 40, 43, 45, 48, 51, 53, 56, 59, 62, 65, 68],
  [0, 1, 1, 2, 4, 4, 4, 5, 6, 8, 8, 11, 11, 16, 16, 18, 16, 19, 21, 25, 25, 25, 34, 30, 32, 35, 37, 40, 42, 45, 48, 51, 54, 57, 60, 63, 66, 70, 74, 77, 81],
];

const QUIET_ZONE = 4;

// ---------------------------------------------------------------- capacity

// Modules left for data and error correction once all function patterns
// are drawn (the remainder bits included).
function rawDataModules(version: number): number {
  let result = (16 * version + 128) * version + 64;
  if (version >= 2) {
    const align = Math.floor(version / 7) + 2;
    result -= (25 * align - 10) * align - 55;
    if (version >= 7) result -= 36; // the two version information blocks
  }
  return result;
}

function totalCodewords(version: number): number {
  return Math.floor(rawDataModules(version) / 8);
}

function dataCodewords(version: number, level: Level): number {
  const row = LEVEL_ROW[level];
  return totalCodewords(version) - ECC_PER_BLOCK[row][version] * BLOCK_COUNT[row][version];
}

// Bits of the character count in byte mode.
function countBits(version: number): number {
  return version <= 9 ? 8 : 16;
}

function fits(byteCount: number, version: number, level: Level): boolean {
  return 4 + countBits(version) + 8 * byteCount <= 8 * dataCodewords(version, level);
}

// --------------------------------------------------------------- data bits

// Mode, count, bytes, terminator and pad codewords, packed into codewords.
function dataStream(bytes: Uint8Array, version: number, level: Level): number[] {
  const capacity = 8 * dataCodewords(version, level);
  const bits: number[] = [];
  const put = (value: number, length: number): void => {
    for (let i = length - 1; i >= 0; i--) bits.push((value >>> i) & 1);
  };
  put(0b0100, 4); // byte mode
  put(bytes.length, countBits(version));
  for (const b of bytes) put(b, 8);
  put(0, Math.min(4, capacity - bits.length)); // terminator
  put(0, (8 - (bits.length % 8)) % 8); // up to a whole codeword
  for (let pad = 0xec; bits.length < capacity; pad ^= 0xec ^ 0x11) put(pad, 8);

  const codewords = new Array<number>(bits.length / 8).fill(0);
  bits.forEach((bit, i) => {
    codewords[i >>> 3] |= bit << (7 - (i & 7));
  });
  return codewords;
}

// ---------------------------------------------------------- Reed-Solomon

// Exponent and logarithm tables of GF(256) with x^8 + x^4 + x^3 + x^2 + 1.
const GF_EXP: number[] = new Array<number>(510);
const GF_LOG: number[] = new Array<number>(256).fill(0);
for (let i = 0, x = 1; i < 255; i++) {
  GF_EXP[i] = x;
  GF_EXP[i + 255] = x;
  GF_LOG[x] = i;
  x <<= 1;
  if (x & 0x100) x ^= 0x11d;
}

function gfMultiply(a: number, b: number): number {
  return a === 0 || b === 0 ? 0 : GF_EXP[GF_LOG[a] + GF_LOG[b]];
}

// Generator polynomial (x - a^0)(x - a^1)...(x - a^(degree-1)),
// coefficients from the highest power down, the leading 1 included.
function generator(degree: number): number[] {
  let poly = [1];
  for (let i = 0; i < degree; i++) {
    const next = new Array<number>(poly.length + 1).fill(0);
    for (let j = 0; j < poly.length; j++) {
      next[j] ^= poly[j];
      next[j + 1] ^= gfMultiply(poly[j], GF_EXP[i]);
    }
    poly = next;
  }
  return poly;
}

// Error correction codewords: remainder of data * x^degree by the generator.
function errorCorrection(data: readonly number[], degree: number): number[] {
  const gen = generator(degree);
  const rest = new Array<number>(degree).fill(0);
  for (const byte of data) {
    const factor = byte ^ (rest.shift() ?? 0);
    rest.push(0);
    for (let i = 0; i < degree; i++) rest[i] ^= gfMultiply(gen[i + 1], factor);
  }
  return rest;
}

// Splits the data into blocks, adds error correction to each and
// interleaves them into the final sequence of codewords.
function finalCodewords(data: readonly number[], version: number, level: Level): number[] {
  const row = LEVEL_ROW[level];
  const blockCount = BLOCK_COUNT[row][version];
  const eccLength = ECC_PER_BLOCK[row][version];
  const total = totalCodewords(version);
  const shortBlocks = blockCount - (total % blockCount);
  const shortData = Math.floor(total / blockCount) - eccLength;

  const blocks: number[][] = [];
  const eccs: number[][] = [];
  let start = 0;
  for (let i = 0; i < blockCount; i++) {
    const length = shortData + (i < shortBlocks ? 0 : 1); // short blocks first
    const block = data.slice(start, start + length);
    start += length;
    blocks.push(block);
    eccs.push(errorCorrection(block, eccLength));
  }

  const result: number[] = [];
  for (let i = 0; i <= shortData; i++) {
    for (const block of blocks) if (i < block.length) result.push(block[i]);
  }
  for (let i = 0; i < eccLength; i++) {
    for (const ecc of eccs) result.push(ecc[i]);
  }
  return result;
}

// ------------------------------------------------------------------ matrix

interface Grid {
  size: number;
  dark: boolean[][]; // [row][column]
  fixed: boolean[][]; // true for function patterns, which are never masked
}

function newGrid(size: number): Grid {
  const make = (): boolean[][] => Array.from({ length: size }, () => new Array<boolean>(size).fill(false));
  return { size, dark: make(), fixed: make() };
}

function setFixed(grid: Grid, row: number, col: number, dark: boolean): void {
  grid.dark[row][col] = dark;
  grid.fixed[row][col] = true;
}

// Centres of the alignment patterns on each axis (6, ..., size - 7).
function alignmentPositions(version: number): number[] {
  if (version === 1) return [];
  const count = Math.floor(version / 7) + 2;
  const step = Math.floor((version * 8 + count * 3 + 5) / (count * 4 - 4)) * 2;
  const result = [6];
  for (let pos = 17 + 4 * version - 7; result.length < count; pos -= step) result.splice(1, 0, pos);
  return result;
}

// Finder pattern (7x7) with its light separator, centred on (row, col).
function drawFinder(grid: Grid, row: number, col: number): void {
  for (let dr = -4; dr <= 4; dr++) {
    for (let dc = -4; dc <= 4; dc++) {
      const r = row + dr;
      const c = col + dc;
      if (r < 0 || r >= grid.size || c < 0 || c >= grid.size) continue;
      const ring = Math.max(Math.abs(dr), Math.abs(dc));
      setFixed(grid, r, c, ring !== 2 && ring !== 4);
    }
  }
}

// Alignment pattern (5x5) centred on (row, col).
function drawAlignment(grid: Grid, row: number, col: number): void {
  for (let dr = -2; dr <= 2; dr++) {
    for (let dc = -2; dc <= 2; dc++) {
      setFixed(grid, row + dr, col + dc, Math.max(Math.abs(dr), Math.abs(dc)) !== 1);
    }
  }
}

// Format information (level and mask, BCH code, mask 0x5412) in both
// places, and the dark module.
function drawFormat(grid: Grid, level: Level, mask: number): void {
  const data = (LEVEL_FORMAT_BITS[level] << 3) | mask;
  let rest = data;
  for (let i = 0; i < 10; i++) rest = (rest << 1) ^ ((rest >>> 9) * 0x537);
  const bits = ((data << 10) | rest) ^ 0x5412;
  const bit = (i: number): boolean => ((bits >>> i) & 1) === 1;
  const size = grid.size;

  // Around the top left finder: up column 8, then along row 8 to the left.
  for (let i = 0; i <= 5; i++) setFixed(grid, i, 8, bit(i));
  setFixed(grid, 7, 8, bit(6));
  setFixed(grid, 8, 8, bit(7));
  setFixed(grid, 8, 7, bit(8));
  for (let i = 9; i < 15; i++) setFixed(grid, 8, 14 - i, bit(i));

  // Second copy: row 8 under the top right finder, column 8 beside the bottom left one.
  for (let i = 0; i < 8; i++) setFixed(grid, 8, size - 1 - i, bit(i));
  for (let i = 8; i < 15; i++) setFixed(grid, size - 15 + i, 8, bit(i));
  setFixed(grid, size - 8, 8, true); // the dark module
}

// Version information (versions 7 and up, BCH code 0x1F25) in both corners.
function drawVersion(grid: Grid, version: number): void {
  let rest = version;
  for (let i = 0; i < 12; i++) rest = (rest << 1) ^ ((rest >>> 11) * 0x1f25);
  const bits = (version << 12) | rest;
  for (let i = 0; i < 18; i++) {
    const dark = ((bits >>> i) & 1) === 1;
    const a = grid.size - 11 + (i % 3);
    const b = Math.floor(i / 3);
    setFixed(grid, b, a, dark); // top right
    setFixed(grid, a, b, dark); // bottom left
  }
}

function drawFunctionPatterns(grid: Grid, version: number, level: Level): void {
  const size = grid.size;
  for (let i = 0; i < size; i++) {
    setFixed(grid, 6, i, i % 2 === 0);
    setFixed(grid, i, 6, i % 2 === 0);
  }
  drawFinder(grid, 3, 3);
  drawFinder(grid, 3, size - 4);
  drawFinder(grid, size - 4, 3);
  const pos = alignmentPositions(version);
  const last = pos.length - 1;
  for (let i = 0; i <= last; i++) {
    for (let j = 0; j <= last; j++) {
      const onFinder = (i === 0 && j === 0) || (i === 0 && j === last) || (i === last && j === 0);
      if (!onFinder) drawAlignment(grid, pos[i], pos[j]);
    }
  }
  drawFormat(grid, level, 0); // reserves the area; drawn again for each mask
  if (version >= 7) drawVersion(grid, version);
}

// Places the codewords in the zigzag order: pairs of columns from the
// right, alternately upwards and downwards, skipping the timing column.
function placeCodewords(grid: Grid, codewords: readonly number[]): void {
  const size = grid.size;
  const totalBits = codewords.length * 8;
  let i = 0;
  for (let right = size - 1; right >= 1; right -= 2) {
    if (right === 6) right = 5;
    const upwards = ((right + 1) & 2) === 0;
    for (let step = 0; step < size; step++) {
      const row = upwards ? size - 1 - step : step;
      for (let j = 0; j < 2; j++) {
        const col = right - j;
        if (grid.fixed[row][col]) continue;
        // Remainder bits, after the last codeword, stay light.
        if (i < totalBits) grid.dark[row][col] = ((codewords[i >>> 3] >>> (7 - (i & 7))) & 1) === 1;
        i++;
      }
    }
  }
}

function maskBit(mask: number, row: number, col: number): boolean {
  switch (mask) {
    case 0: return (row + col) % 2 === 0;
    case 1: return row % 2 === 0;
    case 2: return col % 3 === 0;
    case 3: return (row + col) % 3 === 0;
    case 4: return (Math.floor(row / 2) + Math.floor(col / 3)) % 2 === 0;
    case 5: return ((row * col) % 2) + ((row * col) % 3) === 0;
    case 6: return (((row * col) % 2) + ((row * col) % 3)) % 2 === 0;
    default: return (((row + col) % 2) + ((row * col) % 3)) % 2 === 0;
  }
}

// Flips every data module where the mask says so (applying it twice undoes it).
function applyMask(grid: Grid, mask: number): void {
  for (let r = 0; r < grid.size; r++) {
    for (let c = 0; c < grid.size; c++) {
      if (!grid.fixed[r][c] && maskBit(mask, r, c)) grid.dark[r][c] = !grid.dark[r][c];
    }
  }
}

// ----------------------------------------------------------------- penalty

// Finder-like pattern 1:1:3:1:1 with four light modules after or before it.
const FINDER_THEN_LIGHT = [true, false, true, true, true, false, true, false, false, false, false];
const LIGHT_THEN_FINDER = [...FINDER_THEN_LIGHT].reverse();

function matchesAt(line: readonly boolean[], start: number, pattern: readonly boolean[]): boolean {
  for (let k = 0; k < pattern.length; k++) if (line[start + k] !== pattern[k]) return false;
  return true;
}

// Rules 1 and 3 for one row or column.
function lineScore(line: readonly boolean[]): number {
  let score = 0;
  // Rule 1: five or more modules of one colour in a row: 3 + (length - 5).
  let run = 1;
  for (let i = 1; i <= line.length; i++) {
    if (i < line.length && line[i] === line[i - 1]) {
      run++;
    } else {
      if (run >= 5) score += run - 2;
      run = 1;
    }
  }
  // Rule 3: each finder-like pattern with its light area inside the symbol: 40.
  for (let i = 0; i + FINDER_THEN_LIGHT.length <= line.length; i++) {
    if (matchesAt(line, i, FINDER_THEN_LIGHT)) score += 40;
    if (matchesAt(line, i, LIGHT_THEN_FINDER)) score += 40;
  }
  return score;
}

function penalty(dark: readonly (readonly boolean[])[]): number {
  const size = dark.length;
  let score = 0;
  for (let i = 0; i < size; i++) {
    score += lineScore(dark[i]);
    score += lineScore(dark.map((row) => row[i]));
  }
  // Rule 2: each 2x2 block of one colour: 3.
  for (let r = 0; r + 1 < size; r++) {
    for (let c = 0; c + 1 < size; c++) {
      const v = dark[r][c];
      if (v === dark[r][c + 1] && v === dark[r + 1][c] && v === dark[r + 1][c + 1]) score += 3;
    }
  }
  // Rule 4: 10 for every full 5% that the share of dark modules is away from 50%.
  let darkCount = 0;
  for (const row of dark) for (const v of row) if (v) darkCount++;
  const total = size * size;
  score += 10 * Math.floor(Math.abs(darkCount * 20 - total * 10) / total);
  return score;
}

// ------------------------------------------------------------------ public

// The whole symbol for the given codewords, version, level and mask.
function drawSymbol(codewords: readonly number[], version: number, level: Level, mask: number): Grid {
  const grid = newGrid(17 + 4 * version);
  drawFunctionPatterns(grid, version, level);
  placeCodewords(grid, codewords);
  applyMask(grid, mask);
  drawFormat(grid, level, mask);
  return grid;
}

/** QR code of the text (UTF-8, byte mode) without quiet zone; true = dark. */
export function qrMatrix(text: string, level: "L" | "M" | "Q" | "H" = "M"): boolean[][] {
  if (!["L", "M", "Q", "H"].includes(level)) throw new Error(`The error correction level must be L, M, Q or H, not "${String(level)}".`);
  const bytes = new TextEncoder().encode(text);
  let version = 1;
  while (version <= 40 && !fits(bytes.length, version, level)) version++;
  if (version > 40) {
    let most = 0;
    while (fits(most + 1, 40, level)) most++;
    throw new Error(
      `The text is too long for a QR code: it has ${bytes.length} bytes, and at most ${most} fit at level ${level}.`,
    );
  }

  const codewords = finalCodewords(dataStream(bytes, version, level), version, level);
  const grid = drawSymbol(codewords, version, level, 0);
  let best = grid.dark.map((row) => row.slice());
  let bestScore = penalty(best);
  for (let mask = 1; mask < 8; mask++) {
    applyMask(grid, mask - 1); // undo the previous mask
    applyMask(grid, mask);
    drawFormat(grid, level, mask);
    const score = penalty(grid.dark);
    if (score < bestScore) {
      bestScore = score;
      best = grid.dark.map((row) => row.slice());
    }
  }
  return best;
}

/**
 * One SVG path of the QR code with a quiet zone of 4 modules on each side:
 * draw it as <svg viewBox={`0 0 ${size} ${size}`}><path d={d} /></svg>.
 */
export function qrPath(text: string, level: "L" | "M" | "Q" | "H" = "M"): { size: number; d: string } {
  const matrix = qrMatrix(text, level);
  const parts: string[] = [];
  matrix.forEach((row, r) => {
    let c = 0;
    while (c < row.length) {
      if (!row[c]) {
        c++;
        continue;
      }
      let end = c;
      while (end < row.length && row[end]) end++;
      const width = end - c;
      parts.push(`M${c + QUIET_ZONE} ${r + QUIET_ZONE}h${width}v1h-${width}z`);
      c = end;
    }
  });
  return { size: matrix.length + 2 * QUIET_ZONE, d: parts.join("") };
}
