import { lazy, Suspense, useEffect, useRef, useState } from "react";
import { Boundary } from "../boundary.jsx";
import { mount } from "../mount.js";
import { HowToGetThem, NoSettings } from "../no_settings.jsx";
import { first, isClosed, missing, versionOf, versions } from "./versions.js";

// Monaco Editor does not support phones, and two texts need the width. page.css has the same condition.
// A pen that works only by touching is as exact as a mouse, but it cannot hover.
const DESKTOP = matchMedia("(min-width: 900px) and (any-pointer: fine) and (any-hover: hover)");
const Diff = lazy(() => import("./diff.jsx"));

// The address keeps the choice: #0ff44ad/now. What it asks for may not be here, or it does not name two of them.
function fromAddress() {
  const asked = location.hash.slice(1), ids = asked.split("/"), found = ids.map(versionOf);
  if (ids.length === 2 && found.every(Boolean)) return { before: found[0], after: found[1], lost: null };
  const those = (what) => ids.filter((id, i) => id && found[i] === what).join(", ");
  return { before: first[0], after: first[1], lost: asked ? { unknown: those(undefined), shared: those(null) } : null };
}

// Lines that only this side has. The end is 0 where it has none, and the row behind the last end of a line is no line.
function only(changes, side, text) {
  const lines = text.split(/\r\n?|\n/).length - (isClosed(text) ? 1 : 0);
  return changes.reduce((sum, change) => {
    const [start, end] = ["Start", "End"].map((edge) => change[`${side}${edge}LineNumber`]);
    return end ? sum + Math.min(end, lines) - start + 1 : sum;
  }, 0);
}
// What is not in the lines that Monaco compares: a mark in front of the first one (BOM), and the characters behind each.
const ENDS = { "\r\n": "CRLF", "\n": "LF", "\r": "CR" };
// Whether equal lines have different ones. The changes tell which lines are equal, and the last line may have none.
function endsDiffer([before, after], changes) {
  let i = 0, j = 0; // the lines so far
  for (const change of [...changes, null]) {
    // Where a side has no line, the end is 0 and the start is the line in front.
    const [start, end] = change ? [change.originalStartLineNumber, change.originalEndLineNumber] : [before.length];
    for (const stop = end ? start - 1 : start; i < stop; i++, j++) if (before[i] && after[j] && before[i] !== after[j]) return true;
    if (change) [i, j] = [end || start, change.modifiedEndLineNumber || change.modifiedStartLineNumber];
  }
  return false;
}
function beside(before, after, changes) {
  const marks = [before, after].map((text) => text.startsWith("\ufeff")), closed = [before, after].map(isClosed);
  const ends = [before, after].map((text) => text.match(/\r\n?|\n/g) ?? []);
  const kinds = ends.map((all) => [...new Set(all)].map((end) => ENDS[end]).sort().join("와 "));
  return [
    marks[0] !== marks[1] && `파일 맨 앞의 BOM은 ${marks[0] ? "앞" : "뒤"} 설정에만 있습니다.`,
    kinds[0] && kinds[1] && kinds[0] !== kinds[1] && `줄바꿈 문자는 앞 설정이 ${kinds[0]}, 뒤 설정이 ${kinds[1]}입니다.`,
    kinds[0] === kinds[1] && endsDiffer(ends, changes) && "줄바꿈 문자가 서로 다른 줄이 있습니다.",
    before && after && closed[0] !== closed[1] && `파일 끝의 줄바꿈은 ${closed[0] ? "앞" : "뒤"} 설정에만 있습니다.`,
  ];
}
function say(changes, before, after) {
  if (!changes) return "비교하는 중입니다.";
  if (before === after) return "두 설정이 같습니다.";
  const lines = changes.length
    ? `달라진 곳은 ${changes.length}곳입니다. 앞 설정에만 있는 줄은 ${only(changes, "original", before)}개, 뒤 설정에만 있는 줄은 ${only(changes, "modified", after)}개입니다.`
    : "줄의 내용은 같습니다.";
  return [lines, ...beside(before, after, changes)].filter(Boolean).join(" ");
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
  const [{ before, after, lost }, setPair] = useState(fromAddress);
  const choose = (pair) => setPair({ before, after, lost: null, ...pair });
  const [found, setFound] = useState({});
  // What the editor found in the pair before says nothing about this one.
  const changes = found.before === before.text && found.after === after.text ? found.changes : null;
  const [fold, setFold] = useState(true);
  const go = useRef(null);
  const signed = [...new Set([before, after].flatMap((one) => [...one.signed]))];
  // An address that cannot be followed stays, for a clone that has more.
  useEffect(() => { if (!lost) history.replaceState(null, "", `#${before.id}/${after.id}`); }, [before, after, lost]);
  useEffect(() => {
    const follow = () => setPair(fromAddress());
    addEventListener("hashchange", follow);
    return () => removeEventListener("hashchange", follow);
  }, []);
  return (
    <>
      <div className="pick">
        <Choice id="before" name="앞 설정" value={before} onChange={(next) => choose({ before: next })} />
        <button type="button" onClick={() => choose({ before: after, after: before })}>서로 바꾸기</button>
        <Choice id="after" name="뒤 설정" value={after} onChange={(next) => choose({ after: next })} />
      </div>
      {lost && (
        <p className="note" role="alert">
          {lost.unknown && <>주소에 적힌 설정 <code>{lost.unknown}</code>는 여기에 없습니다. </>}
          {lost.shared && <>주소에 적힌 <code>{lost.shared}</code>로 시작하는 커밋이 둘 이상이라 더 긴 번호가 필요합니다. </>}
          {!lost.unknown && !lost.shared && "주소에는 비교할 설정 두 개를 적어야 합니다. "}
          대신 처음의 두 설정을 보여 줍니다.
        </p>
      )}
      <div className="tools">
        <p role="status">{say(changes, before.text, after.text)}</p>
        <button type="button" disabled={!changes?.length} onClick={() => go.current("previous")}>이전 달라진 곳</button>
        <button type="button" disabled={!changes?.length} onClick={() => go.current("next")}>다음 달라진 곳</button>
        <label><input type="checkbox" checked={fold} onChange={(event) => setFold(event.target.checked)} /> 같은 부분 접기</label>
      </div>
      <Suspense fallback={<p className="wait">비교 화면을 불러오는 중입니다.</p>}>
        <Diff before={before.text} after={after.text} fold={fold} onFound={setFound} go={go} />
      </Suspense>
      {signed.length > 0 && (
        <p className="note">고른 설정으로 돌린 평가 가운데 <code>{signed.join(", ")}</code>에는 커밋하지 않은 변경도 있었습니다. 여기에는 커밋에 든 설정이 나오므로 그때 쓴 값과 다를 수 있습니다.</p>
      )}
      {missing.size > 0 && (
        <p className="note">평가 때의 커밋 {missing.size}개가 없어 그때의 설정은 고를 수 없습니다. <HowToGetThem /></p>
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
  if (!versions.length) return <NoSettings />; // the other page has none either
  if (desktop) return <Compare />;
  return (
    <p className="only">
      <strong>PC에서 여는 화면입니다.</strong> 두 설정을 나란히 놓을 너비와 마우스가 필요합니다. 여기에 쓴 편집기도 휴대폰을 지원하지 않습니다.
      설정 파일을 하나씩 읽는 일은 <a href="./eval.html">평가 화면</a>에서 할 수 있습니다.
    </p>
  );
}

mount("#compare",
  <Boundary fallback={<p className="wait" role="alert">비교 화면을 불러오지 못했습니다. 새로 고침을 눌러 다시 시도해 주세요.</p>}><Page /></Boundary>,
);
