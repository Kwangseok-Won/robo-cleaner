// What the program tells, in words for a person.
import { nameOf } from "../log/events.js";

const STATES = {
  __proto__: null, starting: "로봇을 준비하는 중입니다.", ready: "기다리고 있습니다.", looking: "사진을 찍고 빈 수납장을 고르는 중입니다.", stopping: "멈추는 중입니다.",
  turning: "관절을 돌리는 중입니다.", restless: "멈추라고 했지만 관절이 아직 돕니다. 다 멈출 때까지 새로 움직이지 않습니다.", broken: "프로그램에 오류가 나서 멈췄습니다. 터미널에서 다시 실행하세요.",
};
export function stateOf({ state, stage, t }) {
  if (state === "moving") return `움직이는 중입니다. ${t.toFixed(1)}초, ${nameOf(stage)}.`;
  if (state === "paused") return `잠깐 멈췄습니다. ${t.toFixed(1)}초, ${nameOf(stage)}.`;
  return STATES[state] ?? state;
}

// Why the program refuses a command or a joint does not turn any farther. It tells that in English.
const REFUSED = {
  __proto__: null, "The program is about to end": "프로그램이 끝나는 중입니다", "The page has lost its connection": "연결이 끊긴 화면입니다. 새로 고침을 눌러 주세요",
  "Stopped in the meantime": "그 사이에 누가 멈췄습니다. 다시 누르세요", "Another page moves the robot": "다른 화면에서 움직이는 중입니다. 멈추기만 할 수 있습니다",
  "The robot is still busy": "로봇이 아직 움직이는 중입니다", "The robot does not move": "움직이는 중이 아닙니다", "Nothing is paused": "잠깐 멈춘 것이 없습니다",
  "The button was let go": "손을 뗀 단추입니다. 다시 누르세요", "The seed has to be from 0 to 999999": "시드는 0부터 999999까지의 정수입니다",
  "Unknown layout": "모르는 배치입니다", "Unknown bin": "모르는 수납장입니다", "Unknown button": "모르는 단추입니다", "Unknown joint": "모르는 관절입니다",
  "Unknown command": "모르는 명령입니다", "Unreadable command": "읽을 수 없는 명령입니다", "Only for pages of this computer": "이 컴퓨터의 화면에서만 쓸 수 있습니다",
  "End of the joint": "관절이 끝까지 돌았습니다", "End of the workspace": "작업 영역의 끝입니다",
  "Something is in the way": "무언가에 막혀 멈췄습니다", "The arm does not come to rest": "멈추라고 했지만 관절이 제때 멈추지 않았습니다",
  "The camera has not shown what stands there": "카메라로 확인하지 못한 자리입니다. 팔을 올리기만 할 수 있습니다",
};
const THINGS = { __proto__: null, desk: "책상", "bin 6": "6번 수납장", "bin 7": "7번 수납장", "bin 8": "8번 수납장", box: "상자", "lower box": "아래 상자", arm: "팔" };
export function reasonOf(words) {
  const thing = THINGS[/^Touches the (.+)$/.exec(words)?.[1]];
  return thing ? `${thing}에 닿습니다` : REFUSED[words] ?? words;
}

const BY_HAND = {
  __proto__: null, operator_stop: "사람이 멈췄습니다.", operator_lost: "화면과 연결이 끊겨 멈췄습니다.",
  arm_not_at_rest: "멈추라고 했지만 관절이 제때 멈추지 않았습니다.",
};
// How the last episode ended.
export function endOf({ outcome, words, bin }) {
  if (outcome === "success") return `상자를 ${bin}번 수납장에 놓았습니다.`;
  if (words === "operator_pause") return `상자를 ${bin}번 수납장에 놓았습니다. 사람이 잠깐 멈췄으므로 성공으로 세지 않습니다.`;
  if (BY_HAND[words]) return BY_HAND[words]; // also before the grasp
  if (outcome === "stop") return `집기 전에 멈췄습니다: ${words}`;
  if (outcome === "error") return `오류가 났습니다: ${words}`;
  return `놓지 못했습니다: ${words}`;
}

// The joints in the order of the arm, and which way each button turns it. Left and right are those of a person
// behind the robot. The hand turns as seen from above, when it looks down.
export const JOINTS = [
  ["shoulder_pan", "몸통", ["왼쪽", -1], ["오른쪽", 1]],
  ["shoulder_lift", "어깨", ["세우기", -1], ["숙이기", 1]],
  ["elbow_flex", "팔꿈치", ["펴기", -1], ["접기", 1]],
  ["wrist_flex", "손목", ["들기", -1], ["숙이기", 1]],
  ["wrist_roll", "손목 돌리기", ["왼쪽", 1], ["오른쪽", -1]],
  ["gripper", "집게", ["오므리기", -1], ["벌리기", 1]],
];
