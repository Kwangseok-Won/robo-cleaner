// The settings to choose from: every different text that the evaluations used, oldest first,
// and the present one. While developing, that is the file with what is not committed yet.
// Pages that were built without Git have none of them.
import settings from "virtual:settings";
import { nameOf, versions as order } from "../eval/runs.js";

const { at, now, texts } = settings;
const found = new Map();
export const missing = new Set(); // commits that are not in this clone
for (const { code, version } of order.flatMap(({ runs }) => runs)) {
  const text = texts[at[code]], id = nameOf(code), sign = code.endsWith("+") ? "+" : "";
  if (text === undefined) { missing.add(id); continue; }
  if (!found.has(text)) found.set(text, { id, first: id + sign, ids: new Set(), signed: new Set(), names: new Set(), text });
  const one = found.get(text);
  one.ids.add(id);
  one.names.add(version);
  if (sign) one.signed.add(id + sign); // something was not committed, perhaps in the settings
}

export const versions = [
  ...[...found.values()].map((one) => ({ ...one, name: `${[...one.names].join(", ")} · ${one.first}` })),
  ...(now === null ? [] : [{ id: "now", ids: new Set(["now"]), signed: new Set(), name: "지금의 설정", text: now }]),
];
// Whether the last line has an end. Some editors take it away. A file without a line misses none.
export const isClosed = (text) => /(?:^|[\r\n])$/.test(text);
// Any commit with the same text will do. A clone without the first of them has another one in its links.
const ID = /^(?:now|[0-9a-f]{7,40}\+?)$/;
export const versionOf = (id) => (ID.test(id) ? versions.find(({ ids }) => ids.has(nameOf(id))) : undefined);
// Two evaluations with the same text have one entry.
export const idOf = (text) => versions.find((one) => one.text === text).id;
// The page opens with what the fixes changed, from the first evaluation to v1.0. A clone without one of them has another pair.
export const first = [versions[0], versions.slice(1).find(({ names }) => names?.has("v1.0")) ?? versions.at(-1)];
