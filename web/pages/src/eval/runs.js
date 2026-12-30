// The stored evaluations, one table each, and what a row of them means. docs/eval.md
import { csvParse } from "d3";
import settings from "virtual:settings";
import errors from "../../../../docs/demo/day14/figure.json";
import { namesOf } from "../commit_names.js";

const TABLES = import.meta.glob("../../../../docs/demo/day{12,13,14}/*.csv", { query: "?raw", import: "default", eager: true });
const PLACE = "../../../../docs/demo/";

const camera = [["camera", "카메라를 건드림"], ["warm", "따뜻한 빛"], ["cold", "차가운 빛"], ["dim", "빛 25%"]];
const with100 = (folder) => camera.map(([file, name]) => [`${folder}${file}`, `${name} · 시드 100–129`]);

// In the order in which the code changed. docs/fixes.md
const GROUPS = {
  "배치만 바꿈 · 시드 100–129": [
    ["day12/layout", "고치기 전(v0.9)", "v0.9"],
    ["day13/fix1_layout", "수납장의 각도를 읽음(D-01)", "D-01"],
    ["day13/fix2_layout", "밀리는 만큼 미리 옮김(D-06)", "D-06"],
    ["day13/fix3_layout", "작은 마커를 다시 찾음(D-02)", "D-02"],
    ["day13/fix4_layout", "손목이 한계면 기울임(D-03)", "D-03"],
    ["day13/v10_same_layout", "v1.0", "v1.0"],
  ],
  "배치만 바꿈 · 시드 200–229": [
    ["day13/v09_new_layout", "고치기 전(v0.9)", "v0.9"],
    ["day13/v10_new_layout", "v1.0", "v1.0"],
  ],
  "카메라나 빛도 바꿈 · v0.9": [...with100("day12/"), ["day13/v09_new_camera", "카메라를 건드림 · 시드 200–229"]],
  "카메라나 빛도 바꿈 · v1.0": [
    ...with100("day13/v10_same_"),
    ...camera.map(([file, name]) => [`day13/v10_new_${file}`, `${name} · 시드 200–229`]),
  ],
  "v1.0에 오차를 넣음 · 시드 200–229": errors.rows.map(({ name, table }) => [`day14/${table.replace(/\.csv$/, "")}`, name]),
};

// The same five states as in scripts/draw_eval.py. A stop is right only when no bin is empty.
export const STATES = {
  pass: "안착", right_stop: "모두 차서 멈춤(맞음)", wrong_stop: "빈 곳이 있는데 멈춤",
  farther: "더 먼 곳에 놓음", fail: "안착 기준을 어김",
};
function stateOf(row) {
  if (row.outcome === "stop") return row.all === "1" ? "right_stop" : "wrong_stop";
  if (row.outcome === "success" && row.chosen === "0") return "farther";
  return row.all === "1" ? "pass" : "fail";
}

// Millimetres from the middle of the bin. A box that is too far away has it in the reason.
function offCentre(row) {
  const text = row.center_error_mm || row.reason.match(/^Off centre ([\d.]+) mm$/)?.[1];
  return text ? Number(text) : null;
}

const WHERE = { carry: "옮기다가", lower: "내리다가" };
// docs/runbook.md has the same reasons, with what to do.
function why({ outcome, reason, stage, bin, asked, chosen, state, off }) {
  const missing = reason.match(/^Missing marker IDs: \[([\d, ]+)\]$/)?.[1];
  const lost = reason.match(/^Lost grip at (\w+)$/)?.[1];
  if (state === "farther") return `더 가까운 ${asked}번이 비어 있는데 ${bin}번에 놓았습니다.`;
  if (outcome === "success") return `${bin}번에 놓았습니다. 가운데에서 ${off}mm 벗어났습니다.`;
  if (state === "right_stop") return "세 곳에 모두 상자가 있어 집기 전에 멈췄습니다.";
  if (reason === "No empty bin") return "빈 곳을 찾지 못해 집기 전에 멈췄습니다.";
  if (reason === "No reachable empty bin") return "빈 곳까지 가는 길을 만들지 못해 집기 전에 멈췄습니다.";
  if (missing) return `${missing}번 마커를 읽지 못해 집기 전에 멈췄습니다.`;
  if (off !== null) {
    const place = chosen === "1" ? `${bin}번 안에 놓았지만` : `더 가까운 ${asked}번이 비어 있는데 ${bin}번에 놓았고,`;
    return `${place} 가운데에서 ${off}mm 벗어났습니다. 기준은 5mm입니다.`;
  }
  if (lost && WHERE[lost]) return `${WHERE[lost]} 상자를 놓쳤습니다.`;
  if (reason === "Not a vertical lift") return "집거나 들 때 위 상자가 옆으로 밀렸습니다.";
  if (reason === "Disturbed lower box") return "집으려다 아래 상자를 밀었습니다.";
  if (reason === "Upper box turned") {
    if (["approach", "descend"].includes(stage)) return "다가가던 집게가 위 상자를 쳤습니다.";
    if (["release", "retreat"].includes(stage)) return "놓는 순간 상자가 기울었습니다.";
    if (stage === "retry") return "집지 못하고 물러나다가 상자를 건드렸습니다.";
    return "집게 안에서 상자가 기울었습니다.";
  }
  return reason;
}

function read(file, name, short, version) {
  const rows = csvParse(TABLES[`${PLACE}${file}.csv`]).map((row) => {
    const more = { ...row, state: stateOf(row), off: offCentre(row) };
    return { ...more, why: why(more) };
  });
  const good = rows.filter((row) => row.all === "1").length;
  return { file, name, short, version, rows, good, code: rows[0].code, first: rows[0].seed };
}

// The version of the code that a run had. An old one that ran again with other seeds is no newer version.
const versionIn = (title) => title.match(/^v1\.0에 오차를 넣음|v\d+\.\d+$/)?.[0];
export const groups = Object.entries(GROUPS).map(([title, runs]) => ({
  title, runs: runs.map(([file, name, short]) => read(file, name, short, short ?? versionIn(title) ?? file)),
}));
export const all = groups.flatMap((group) => group.runs);
// A commit that is in this clone is known with all its signs, whatever the table says of it.
const whole = (code) => (Object.hasOwn(settings.ids, code) ? settings.ids[code] : code);
const names = namesOf(all.map(({ code }) => whole(code)));
export const nameOf = (code) => names(whole(code));
// The versions with their runs, oldest version first.
export const versions = [...new Set(all.map(({ version }) => version))].map((name) => ({ name, runs: all.filter(({ version }) => version === name) }));

// What the same seeds gave each time the code changed, and the chosen run if it is another one.
export function history(run) {
  const { runs } = groups.slice(0, 2).find((group) => group.runs[0].first === run.first);
  return runs.includes(run) ? runs : [...runs, { ...run, short: "선택" }];
}
