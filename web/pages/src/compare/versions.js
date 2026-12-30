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
    if (!found.has(index)) found.set(index, { id, first: code, ids: new Set(), signed: new Set(), names: new Set(), text: texts[index] });
    const one = found.get(index);
    one.ids.add(id);
    if (code !== id) one.signed.add(code); // something was not committed, perhaps in the settings
    const name = short ?? (title.startsWith("v1.0에 오차") && "v1.0에 오차를 넣음");
    if (name) one.names.add(name);
  }
}

export const versions = [
  ...[...found.values()].map((one) => ({ ...one, name: `${[...one.names].join(", ")} · ${one.first}` })),
  ...(now === null ? [] : [{ id: "now", ids: new Set(["now"]), signed: new Set(), name: "지금의 설정", text: now }]),
];
// Whether the last line has an end. Some editors take it away. A file without a line misses none.
export const isClosed = (text) => /(?:^|[\r\n])$/.test(text);
// Any commit with the same text will do. A clone without the first of them has another one in its links.
export const versionOf = (id) => versions.find(({ ids }) => ids.has(id));
// Two evaluations with the same text have one entry.
export const idOf = (text) => versions.find((one) => one.text === text).id;
// The page opens with what the fixes changed, from the first evaluation to v1.0. A clone without one of them has another pair.
export const first = [versions[0], versions.slice(1).find(({ names }) => names?.has("v1.0")) ?? versions.at(-1)];
