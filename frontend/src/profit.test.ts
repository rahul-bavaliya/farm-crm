import assert from "node:assert/strict";
import { test } from "node:test";
import { convertPrice, work } from "./profit.ts";

test("break-even price and yield give a margin of zero", () => {
  const p = { area: 160, yield_value: 40, price: 15, costs: { seed: 80, rent: 100, fuel: 220 } };
  const r = work(p);
  assert.deepEqual([r.cost, r.margin, r.total, r.breakEvenPrice], [400, 200, 32000, 10]);
  assert.equal(work({ ...p, price: r.breakEvenPrice! }).margin, 0);
  assert.ok(Math.abs(work({ ...p, yield_value: r.breakEvenYield! }).margin) < 1e-9);
});

test("prices convert between tonnes and bushels only where the weight is agreed", () => {
  assert.equal(convertPrice(727.76, "C$ per tonne", "canola", "bu")!.toFixed(2), "16.51");
  assert.equal(convertPrice(4.49, "US$ per bushel", "corn", "bu"), 4.49);
  assert.equal(convertPrice(251.71, "C$ per tonne", "barley", "bu"), null);
  assert.equal(convertPrice(3, "US$ per bushel", "oats", "bu"), 3);
  assert.equal(convertPrice(20, "US$ per cwt", "sunflower", "lb"), 0.2);
});
