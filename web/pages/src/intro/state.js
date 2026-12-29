// What stands where, and which bin the robot chooses. The rule is in docs/multi_bin.md.
import scene from "./scene.json";

export const BINS = Object.keys(scene.bins).map(Number);
const [towerX, towerY] = scene.boxes[1].at;

export const distance = (bin) =>
  Math.hypot(scene.bins[bin].at[0] - towerX, scene.bins[bin].at[1] - towerY);

export const isFull = (state, bin) => state.boxes.some((box) => box.place === bin);

// The nearest empty bin, seen from the box. The smaller number first when two are as near.
export function nextBin(state) {
  const empty = BINS.filter((bin) => !isFull(state, bin));
  return empty.sort((a, b) => distance(a) - distance(b) || a - b)[0] ?? null;
}

export const start = (round = 0) => ({
  round, // a new number builds the whole scene again
  boxes: [{ id: 1, place: "lower" }, { id: 2, place: "top" }],
  marked: 2, // there is one paper marker with the number 5, on the box to take
  count: 2,
  order: null, // the bin of the running move. The bin is null when all are full
  step: null, // the part of the move, from look to home
  result: null,
});

export function reduce(state, action) {
  switch (action.type) {
    case "toggle": {
      if (state.order) return state;
      const { bin } = action;
      if (isFull(state, bin)) {
        return { ...state, result: null, boxes: state.boxes.filter((box) => box.place !== bin) };
      }
      const id = state.count + 1;
      return { ...state, result: null, count: id, boxes: [...state.boxes, { id, place: bin, falls: true }] };
    }
    case "ask":
      return state.order ? state : { ...state, result: null, order: { bin: nextBin(state) }, step: "look" };
    case "step":
      return { ...state, step: action.step };
    case "stopped": // before gripping, because no bin is empty
      return { ...state, order: null, step: null, result: { stopped: true } };
    case "placed": { // or not. Then someone takes the box away
      const { bin } = state.order;
      const boxes = action.inside
        ? state.boxes.map((box) => (box.place === "top" ? { ...box, place: bin } : box))
        : state.boxes.filter((box) => box.place !== "top");
      return { ...state, boxes, result: { bin, inside: action.inside } };
    }
    case "home": {
      const id = state.count + 1;
      const boxes = [...state.boxes, { id, place: "top", falls: true }];
      return { ...state, boxes, count: id, marked: id, order: null, step: null };
    }
    case "reset":
      return start(state.round + 1);
  }
}

const millimetres = (bin) => `${Math.round(1000 * distance(bin))}mm`;

export function say(state) {
  const { order, step, result } = state;
  const next = nextBin(state);
  if (order && step === "look") return "사진을 찍어 수납장 번호와 빈 곳을 확인합니다.";
  if (order && !result) return `빈 곳 가운데 ${order.bin}번이 ${millimetres(order.bin)}로 가장 가깝습니다. ${order.bin}번으로 옮깁니다.`;
  if (result?.stopped) return "빈 수납장이 없습니다. 상자를 집기 전에 멈췄습니다.";
  const done = result && (result.inside
    ? `${result.bin}번 수납장에 넣었습니다.`
    : `상자가 ${result.bin}번 수납장 안에 놓이지 않았습니다.`);
  if (order) return done;
  const then = next
    ? `지금 맡기면 ${next}번에 넣습니다.`
    : "세 곳이 모두 찼습니다. 지금 맡기면 집지 않고 멈춥니다.";
  return done ? `${done} ${then}` : then;
}
