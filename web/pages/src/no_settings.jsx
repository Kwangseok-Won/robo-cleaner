// What to do when there are no settings, or not those of the old commits. See plugins.js.
import settings from "virtual:settings";

export const NoSettings = () => (
  <p className="note">이 화면을 만들 때 Git 기록을 읽지 못해 설정을 넣지 않았습니다. Git으로 받은 저장소에서 다시 빌드하면 나옵니다.</p>
);

const then = "실행하고 개발 서버를 다시 켜거나 화면을 다시 빌드하면 그때의 설정이 나옵니다.";
const WAYS = {
  "shallow clone": <><code>git fetch --unshallow</code>를 {then}</>,
  "whole clone": <>커밋이 원격에 있을 때는 <code>git fetch --all</code>을 {then}</>,
  "no repository": <>이 폴더에는 Git 이력이 없습니다. <code>git clone</code>으로 받은 저장소에서 열면 그때의 설정이 나옵니다.</>,
};
export const HowToGetThem = () => WAYS[settings.history];
