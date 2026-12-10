/** Straight-line projection for the Weekly Progress chart.
 *  Fits a least-squares line through the weekly values and extends it `ahead` weeks, with a 95% prediction range
 *  (wider the further out, and wider when the weeks are uneven). Needs at least MIN_WEEKS weeks and some activity. */
export const MIN_WEEKS = 5;
const clamp = (v) => Math.max(0, Math.min(100, v));

export function project(values, ahead = 8) {
  const y = (values ?? []).map(Number).filter((v) => Number.isFinite(v));
  const n = y.length;
  if (n < MIN_WEEKS || !y.some((v) => v !== 0)) return null;
  const xm = (n - 1) / 2, ym = y.reduce((a, b) => a + b, 0) / n;
  let sxx = 0, sxy = 0;
  y.forEach((v, i) => { sxx += (i - xm) ** 2; sxy += (i - xm) * (v - ym); });
  const slope = sxy / sxx, icpt = ym - slope * xm;
  const sse = y.reduce((a, v, i) => a + (v - (icpt + slope * i)) ** 2, 0);
  const s = Math.max(Math.sqrt(sse / (n - 2)), 3);            // never claim a razor-thin range from a flat or tiny series
  const t = n <= 5 ? 3.18 : n === 6 ? 2.78 : n === 7 ? 2.57 : 2.45;   // Student t, 95%, n-2 degrees of freedom (n = 5..8)
  const out = [];
  for (let k = 1; k <= ahead; k++) {
    const x = n - 1 + k;
    const mid = icpt + slope * x;
    const half = t * s * Math.sqrt(1 + 1 / n + (x - xm) ** 2 / sxx);
    out.push({ mid: clamp(mid), lo: clamp(mid - half), hi: clamp(mid + half) });
  }
  return { slope, points: out };
}
