// US trading costs of one order, the same schedule as USCostModel in futu_algo.market.costs (a test
// runs both on the same orders): Futu's per-share plan plus the fees on sales. Dates are
// 'YYYY-MM-DD' strings.

// effective, SEC fee per dollar sold
const SEC = [
  ['1990-01-01', 22.9e-6], ['2023-05-22', 8e-6], ['2024-05-22', 27.8e-6], ['2025-05-14', 0], ['2026-04-04', 20.6e-6],
];
// effective, FINRA trading activity fee per share sold, min, max
const TAF = [
  ['1990-01-01', 0.000166, 0.01, 8.3], ['2026-01-01', 0.000195, 0.01, 9.79], ['2026-10-01', 0, 0, 0], ['2027-01-01', 0.000195, 0.01, 9.79],
];

export const FUTU_US = {
  commission: 0.0049, commissionMin: 0.99, platform: 0.005, platformMin: 1, cap: 0.005, settlement: 0.003,
};

const dated = (schedule, day) => schedule.findLast((r) => r[0] <= day) ?? schedule[0];

/** To the cent as Python rounds: on the number's exact value, and halves to the even cent. */
export function round2(x) {
  const c = x * 100;
  if (c % 1 === 0.5 && (x * 8) % 1 === 0) return (Math.floor(c) + (Math.floor(c) % 2)) / 100;
  return Number(x.toFixed(2));
}

// A regulatory fee to the cent, with a one-cent floor for any charge.
const cents = (v) => (v <= 0 ? 0 : Math.max(0.01, Math.floor(Math.round(v * 100 * 1e6) / 1e6 + 0.5) / 100));

export function usFees(side, qty, value, day, plan = FUTU_US) {
  if (!(qty > 0)) return { commission: 0, platform: 0, levies: 0, settlement: 0, total: 0 };
  const cap = value * plan.cap;
  const commission = round2(Math.min(Math.max(qty * plan.commission, plan.commissionMin), cap));
  const platform = round2(Math.min(Math.max(qty * plan.platform, plan.platformMin), cap));
  const settlement = round2(qty * plan.settlement);
  let levies = 0;
  if (side < 0) {
    const [, sec] = dated(SEC, day);
    const [, rate, min, max] = dated(TAF, day);
    levies = cents(value * sec) + (rate ? round2(Math.min(Math.max(qty * rate, min), max)) : 0);
  }
  return { commission, platform, levies, settlement, total: commission + platform + levies + settlement };
}
