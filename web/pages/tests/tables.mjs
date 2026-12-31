// The tables that the pages show, written down once more, so the pages are compared with the files and not
// with their own list.
import { readFile } from "node:fs/promises";
import { root } from "./git.mjs";

export const day14 = JSON.parse(await readFile(new URL("docs/demo/day14/figure.json", root), "utf8"));
export const main = ["day12/layout", ...[1, 2, 3, 4].map((n) => `day13/fix${n}_layout`), "day13/v091_same_layout"];
export const fresh = ["day13/v09_new_layout", "day13/v091_new_layout"];
export const fixes = ["v0.9", "D-01", "D-06", "D-02", "D-03", "v0.9.1"]; // docs/fixes.md has them in this order
const lights = ["camera", "warm", "cold", "dim"];
export const files = [
  ...main, ...fresh, ...lights.map((name) => `day12/${name}`), "day13/v09_new_camera",
  ...["same", "new"].flatMap((seeds) => lights.map((name) => `day13/v091_${seeds}_${name}`)),
  ...day14.rows.map(({ table }) => `day14/${table.replace(".csv", "")}`),
];
