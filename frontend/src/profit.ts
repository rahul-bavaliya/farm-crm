/** Break-even arithmetic. Every input comes from the farmer; nothing here has a default cost. */
export const COSTS = [
  ["seed", "Seed and treatment"], ["fertilizer", "Fertilizer"], ["protection", "Weed, insect and disease control"], ["fuel", "Fuel"],
  ["machinery", "Machinery, repairs, custom work"], ["labour", "Labour, including your own"], ["rent", "Land rent or land cost"],
  ["insurance", "Crop insurance"], ["drying", "Drying, storage, hauling"], ["interest", "Interest"], ["other", "Other"],
] as const;
export type Unit = "bu" | "t" | "lb" | "cwt";
export type Plan = { area: number; yield_value: number; price: number; costs: Record<string, number> };

/** Pounds in a bushel. Barley and oats are left out: Alberta's insurer and Ohio State publish different weights for them. */
export const BUSHEL_LB: Record<string, number> = {
  canola: 50, chickpeas: 60, corn: 56, flax: 56, lentils: 60, mustard: 50, peas: 60, soybeans: 60,
  "spring wheat": 60, "winter wheat": 60, "durum wheat": 60,
};
const POUNDS = { t: 2204.62262, lb: 1, cwt: 100, ton: 2000 };

const pounds = (unit: string, crop: string): number | undefined =>
  unit === "bu" || unit === "bushel" ? BUSHEL_LB[crop] : unit === "tonne" ? POUNDS.t : unit === "pound" ? POUNDS.lb : POUNDS[unit as "t"];

/** A price "US$ per bushel" or "C$ per tonne" in another unit, or null when no agreed weight exists. */
export function convertPrice(value: number, unit: string, crop: string, to: Unit): number | null {
  const from = unit.split(" per ")[1] ?? unit;
  if (from === to || (from === "bushel" && to === "bu") || (from === "tonne" && to === "t") || (from === "pound" && to === "lb")) return value;
  const a = pounds(from, crop), b = pounds(to, crop);
  return a && b ? (value / a) * b : null;
}

export const costPer = (costs: Record<string, number>) => Object.values(costs).reduce((a, b) => a + b, 0);

export function work(p: Plan) {
  const cost = costPer(p.costs);
  const income = p.yield_value * p.price;
  return {
    cost, income, margin: income - cost, totalCost: cost * p.area, totalIncome: income * p.area, total: (income - cost) * p.area,
    breakEvenPrice: p.yield_value > 0 ? cost / p.yield_value : null,
    breakEvenYield: p.price > 0 ? cost / p.price : null,
  };
}
