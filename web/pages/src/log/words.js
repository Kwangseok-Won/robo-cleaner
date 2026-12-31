// The server for development and this page tell in English what is wrong. A person reads it in Korean.
const KOREAN = [
  [/^Not a file$/, "파일이 아님"],
  [/^A link to another folder$/, "다른 폴더의 파일로 가는 링크"],
  [/^No episode\.json$/, "episode.json 없음"],
  [/^Record of another episode$/, "다른 에피소드의 기록"],
  [/^(\S+) is not as it was stored$/, "$1 파일이 저장한 그대로가 아님"],
  [/^(\S+) belongs to another episode$/, "$1은 다른 에피소드의 것"],
  [/^Pose at (\S+) s does not fit the model$/, "$1초의 자세가 모델과 맞지 않음"],
];
// Whatever else there is stays as it is, such as a reason of the robot.
export const said = (message) => KOREAN.reduce((text, [english, korean]) => text.replace(english, korean), String(message));
