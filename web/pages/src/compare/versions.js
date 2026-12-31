// The settings to choose from: every different text that the evaluations used, oldest first,
// and the present one. While developing, that is the file with what is not committed yet.
// Pages that were built without Git have none of them.
import settings from "virtual:settings";
import { nameOf, versions as order } from "../eval/runs.js";

const { at, ids, now, texts } = settings;
const found = new Map();
export const missing = new Set(); // commits that are not in this clone
for (const { code, version } of order.flatMap(({ runs }) => runs)) {
  const text = texts[at[code]], id = nameOf(code), sign = code.endsWith("+") ? "+" : "";
  if (text === undefined) { missing.add(id); continue; }
  if (!found.has(text)) found.set(text, { id, commits: new Set(), signed: new Set(), names: new Set(), text });
  const one = found.get(text);
  one.commits.add(ids[code]);
  one.names.add(version);
  if (sign) one.signed.add(id + sign); // something was not committed, perhaps in the settings
}

export const versions = [
  ...[...found.values()].map((one) => ({ ...one, name: `${[...one.names].join(", ")} · ${one.id}${one.signed.has(`${one.id}+`) ? "+" : ""}` })),
  ...(now === null ? [] : [{ id: "now", commits: new Set(["now"]), signed: new Set(), name: "지금의 설정", text: now }]),
];
// Whether the last line has an end. Some editors take it away. A file without a line misses none.
export const isClosed = (text) => /(?:^|[\r\n])$/.test(text);
// Any commit with the same text will do. A clone without the first of them has another one in its links.
// It is null when two commits begin alike, also when they have the same text or one is not in this clone.
const ID = /^(?:now|[0-9a-f]{7,40}\+?)$/;
export function versionOf(id) {
  if (!ID.test(id)) return undefined;
  const wanted = id.replace(/\+$/, ""), fits = (commit) => commit.startsWith(wanted);
  const all = [...versions.flatMap((one) => [...one.commits].filter(fits).map(() => one)), ...[...missing].filter(fits)];
  return all.length > 1 ? null : versions.find((one) => one === all[0]);
}
// Two evaluations with the same text have one entry.
export const idOf = (text) => versions.find((one) => one.text === text).id;
// The page opens with what the fixes changed, from the first evaluation to v0.9.1. A clone without one of them has another
// pair, of two texts if there are two. The present one may be the first one again.
const other = versions.slice(1).find(({ names }) => names?.has("v0.9.1")) ?? versions.findLast(({ text }) => text !== versions[0].text);
export const first = [versions[0], other ?? versions[0]];
