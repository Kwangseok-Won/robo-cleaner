import { lazy, Suspense, useEffect, useRef, useState } from "react";
import { Boundary } from "../boundary.jsx";
import { mount } from "../mount.js";
import { NoSettings } from "../no_settings.jsx";
import { missing, v10, versions } from "./versions.js";

// Monaco Editor does not support phones, and two texts need the width. page.css has the same condition.
const DESKTOP = matchMedia("(min-width: 900px) and (any-pointer: fine)");
const Diff = lazy(() => import("./diff.jsx"));

// The address keeps the choice: #0ff44ad/now
function fromAddress() {
  const [before, after] = location.hash.slice(1).split("/").map((id) => versions.find((one) => one.id === id));
  return before && after ? [before, after] : [versions[0], v10];
}

// Lines that only this side has. The end is 0 where it has none.
const only = (changes, side) => changes.reduce((sum, change) => {
  const [start, end] = ["Start", "End"].map((edge) => change[`${side}${edge}LineNumber`]);
  return end ? sum + end - start + 1 : sum;
}, 0);
function say(changes) {
  if (!changes) return "비교하는 중입니다.";
  if (!changes.length) return "두 설정이 같습니다.";
  return `달라진 곳은 ${changes.length}곳입니다. 앞 설정에만 있는 줄은 ${only(changes, "original")}개, 뒤 설정에만 있는 줄은 ${only(changes, "modified")}개입니다.`;
}

const Choice = ({ id, name, value, onChange }) => (
  <span>
    <label htmlFor={id}>{name}</label>{" "}
    <select id={id} value={value.id} onChange={(event) => onChange(versions.find((one) => one.id === event.target.value))}>
      {versions.map((one) => <option key={one.id} value={one.id}>{one.name}</option>)}
    </select>
  </span>
);

function Compare() {
  const [[before, after], choose] = useState(fromAddress);
  const [changes, setChanges] = useState(null);
  const [fold, setFold] = useState(true);
  const go = useRef(null);
  useEffect(() => { history.replaceState(null, "", `#${before.id}/${after.id}`); }, [before, after]);
  useEffect(() => {
    const follow = () => choose(fromAddress());
    addEventListener("hashchange", follow);
    return () => removeEventListener("hashchange", follow);
  }, []);
  return (
    <>
      <div className="pick">
        <Choice id="before" name="앞 설정" value={before} onChange={(next) => choose([next, after])} />
        <button type="button" onClick={() => choose([after, before])}>서로 바꾸기</button>
        <Choice id="after" name="뒤 설정" value={after} onChange={(next) => choose([before, next])} />
      </div>
      <div className="tools">
        <p role="status">{say(changes)}</p>
        <button type="button" disabled={!changes?.length} onClick={() => go.current("previous")}>이전 달라진 곳</button>
        <button type="button" disabled={!changes?.length} onClick={() => go.current("next")}>다음 달라진 곳</button>
        <label><input type="checkbox" checked={fold} onChange={(event) => setFold(event.target.checked)} /> 같은 부분 접기</label>
      </div>
      <Suspense fallback={<p className="wait">비교 화면을 불러오는 중입니다.</p>}>
        <Diff before={before.text} after={after.text} fold={fold} onChanges={setChanges} go={go} />
      </Suspense>
      {missing.size > 0 && (
        <p className="note">이 복제본에는 평가 때의 커밋 {missing.size}개가 없어 그때의 설정은 고를 수 없습니다. <code>git fetch --unshallow</code>를 실행하고 개발 서버를 다시 켜거나 화면을 다시 빌드하면 나옵니다.</p>
      )}
    </>
  );
}

function Page() {
  const [desktop, setDesktop] = useState(DESKTOP.matches);
  useEffect(() => {
    const follow = () => setDesktop(DESKTOP.matches);
    DESKTOP.addEventListener("change", follow);
    return () => DESKTOP.removeEventListener("change", follow);
  }, []);
  if (desktop) return versions.length ? <Compare /> : <NoSettings />;
  return (
    <p className="only">
      <strong>PC에서 여는 화면입니다.</strong> 두 설정을 나란히 놓을 너비와 마우스가 필요합니다. 여기에 쓴 편집기도 휴대폰을 지원하지 않습니다.
      평가마다 쓴 설정 파일은 <a href="./eval.html">평가 화면</a>에서 볼 수 있습니다.
    </p>
  );
}

mount("#compare",
  <Boundary fallback={<p className="wait" role="alert">비교 화면을 불러오지 못했습니다. 새로 고침을 눌러 다시 시도해 주세요.</p>}><Page /></Boundary>,
);
