// Deterministic GitHub-style identicon fallback for event covers.
//
// GitHub identicons are a 5x5 grid mirrored on the vertical axis, with the
// foreground colour derived from the same hash as the pattern. The hash here
// is FNV-1a so rendering stays synchronous and identical on every device.

import identiconStyles from "./identicon.css?raw";

const GRID = 5;
const HALF_COLUMNS = Math.ceil(GRID / 2);
const CELL = 1.35;
const COVER_WIDTH = 16;
const COVER_HEIGHT = 9;

function hashSeed(seed: string): number {
  let hash = 0x811c9dc5;
  for (let index = 0; index < seed.length; index += 1) {
    hash ^= seed.charCodeAt(index);
    hash = Math.imul(hash, 0x01000193);
  }
  return hash >>> 0;
}

function nextState(state: number): number {
  // xorshift32 keeps the pattern cheap and stable for a given seed.
  state ^= state << 13;
  state ^= state >>> 17;
  state ^= state << 5;
  return state >>> 0;
}

function cell(column: number, row: number): string {
  return `<rect x="${column * CELL}" y="${row * CELL}" width="${CELL}" height="${CELL}"/>`;
}

// 16:9 SVG data URL with the identicon centred, so the fallback shares the
// fixed aspect ratio of uploaded covers and cards never shift.
export function identiconCoverDataUrl(seed: string): string {
  let state = hashSeed(seed) || 0x811c9dc5;
  const hue = state % 360;
  const cells: string[] = [];
  for (let column = 0; column < HALF_COLUMNS; column += 1) {
    for (let row = 0; row < GRID; row += 1) {
      state = nextState(state);
      if ((state & 1) === 0) {
        continue;
      }
      cells.push(cell(column, row));
      const mirror = GRID - 1 - column;
      if (mirror !== column) {
        cells.push(cell(mirror, row));
      }
    }
  }
  // An all-zero pattern is possible; keep the centre column so the cover is
  // never blank.
  if (cells.length === 0) {
    for (let row = 0; row < GRID; row += 1) {
      cells.push(cell(2, row));
    }
  }
  const patternSize = GRID * CELL;
  const offsetX = (COVER_WIDTH - patternSize) / 2;
  const offsetY = (COVER_HEIGHT - patternSize) / 2;
  // The standalone image has its own stylesheet and receives only the hue.
  const svg =
    `<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 ${COVER_WIDTH} ${COVER_HEIGHT}" style="--identicon-hue:${hue}">` +
    `<style>${identiconStyles}</style>` +
    `<rect width="${COVER_WIDTH}" height="${COVER_HEIGHT}" fill="var(--identicon-background)"/>` +
    `<g fill="var(--identicon-foreground)" transform="translate(${offsetX} ${offsetY})">${cells.join("")}</g>` +
    `</svg>`;
  return `data:image/svg+xml,${encodeURIComponent(svg)}`;
}
