// The settings to choose from: every different text that the evaluations used, oldest first,
// and the present one. While developing, that is the file with what is not committed yet.
// Pages that were built without Git have none of them.
import { at, now, texts } from "virtual:settings";
import { groups } from "../eval/runs.js";

const found = new Map();
export const missing = new Set(); // commits that are not in this clone
for (const { title, runs } of groups) {
  for (const { code, short } of runs) {
    const index = at[code], id = code.replace("+", "");
    if (index === undefined) { missing.add(id); continue; }
    if (!found.has(index)) found.set(index, { id, names: new Set(), text: texts[index] });
    const name = short ?? (title.startsWith("v1.0에 오차") && "v1.0에 오차를 넣음");
    if (name) found.get(index).names.add(name);
  }
}

export const versions = [
  ...[...found.values()].map(({ id, names, text }) => ({ id, name: `${[...names].join(", ")} · ${id}`, text })),
  ...(now === null ? [] : [{ id: "now", name: "지금의 설정", text: now }]),
];
// Two evaluations with the same text have one entry.
export const idOf = (text) => versions.find((one) => one.text === text).id;
export const v10 = versions.find(({ name }) => name.includes("v1.0")) ?? versions.at(-1);
