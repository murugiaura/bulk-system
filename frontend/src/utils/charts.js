export const INTERVALS = 4; // the axis has 4 gaps, so 5 lines: 0, 1/4, 2/4, 3/4 and the top

// Rounds the highest value up to a "round" axis maximum, so the axis reads
// 0, 200, 400, 600, 800 instead of 0, 140, 280, 420, 560.
export function niceAxis(max) {
  const rough = Math.max(max, 1) / INTERVALS;
  const magnitude = 10 ** Math.floor(Math.log10(rough));
  const normalized = rough / magnitude;
  const nice = normalized <= 1 ? 1 : normalized <= 2 ? 2 : normalized <= 5 ? 5 : 10;
  const step = Math.max(1, nice * magnitude); // counts of people are whole numbers
  return { step, top: step * INTERVALS };
}