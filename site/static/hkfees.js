// Hong Kong trading costs per fill, the same schedule as futu_algo.market.costs (a test runs
// both on the same trades). Dates are 'YYYY-MM-DD' strings.

const SCHEDULE = [
  // effective, stamp duty, trading fee, per-trade tariff, SFC levy, AFRC levy, settlement rate, min, max
  ['1990-01-01', 0.001, 0.00005, 0.5, 0.000027, 0, 0.00002, 2, 100],
  ['2021-08-01', 0.0013, 0.00005, 0.5, 0.000027, 0, 0.00002, 2, 100],
  ['2022-01-01', 0.0013, 0.00005, 0.5, 0.000027, 0.0000015, 0.00002, 2, 100],
  ['2023-01-01', 0.0013, 0.0000565, 0, 0.000027, 0.0000015, 0.00002, 2, 100],
  ['2023-11-17', 0.001, 0.0000565, 0, 0.000027, 0.0000015, 0.00002, 2, 100],
  ['2025-06-30', 0.001, 0.0000565, 0, 0.000027, 0.0000015, 0.000042, 0, null],
];
const ETF_EXEMPT_FROM = '2015-02-13';

export const FUTU = { rate: 0.0003, min: 3, platform: 15 };

function rates(day) {
  let row = SCHEDULE[0];
  for (const r of SCHEDULE) if (r[0] <= day) row = r;
  const [, stamp, trading, tariff, sfc, afrc, settle, smin, smax] = row;
  return { stamp, trading, tariff, sfc, afrc, settle, smin, smax };
}

// A regulatory fee to the cent, with a one-cent floor for any charge.
function cents(v) {
  if (v <= 0) return 0;
  return Math.max(0.01, Math.floor(Math.round(v * 100 * 1e6) / 1e6 + 0.5) / 100);
}

// Exchange-traded funds by HKEX's code ranges (stock codes are allocated by product type).
export function isFund(code) {
  const n = Number(code);
  return (n >= 2800 && n <= 2849) || (n >= 3000 && n <= 3199) || (n >= 7200 && n <= 7399)
    || (n >= 7500 && n <= 7599) || (n >= 9000 && n <= 9199) || (n >= 9800 && n <= 9849)
    || (n >= 82800 && n <= 82849) || (n >= 83000 && n <= 83199);
}

/** Warrants, CBBCs and inline warrants, by HKEX's code ranges. */
export function isWarrant(code) {
  const n = Number(code);
  return n >= 10000 && n <= 79999;
}

/** The statutory lines of one fill: stamp duty, exchange (trading fee and levies), settlement. */
export function statutory(value, day, { fund = false, warrant = false } = {}) {
  const r = rates(day);
  const exempt = warrant || (fund && day >= ETF_EXEMPT_FROM);
  const stamp = exempt ? 0 : Math.ceil(value * r.stamp - 1e-9);
  const exchange = cents(value * r.trading) + r.tariff;
  const sfc = cents(value * r.sfc);
  const afrc = cents(value * r.afrc);
  let settlement = Math.max(value * r.settle, r.smin);
  if (r.smax != null) settlement = Math.min(settlement, r.smax);
  return { stamp, exchange, sfc, afrc, levies: sfc + afrc, settlement: cents(settlement) };
}

export function broker(value, plan = FUTU) {
  const commission = plan.rate ? Math.round(Math.max(value * plan.rate, plan.min) * 100) / 100 : 0;
  return { commission, platform: plan.platform };
}
