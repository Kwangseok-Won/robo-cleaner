import { useEffect, useMemo, useState } from "react";
import settings from "virtual:settings";
import { idOf } from "../compare/versions.js";
import { mount } from "../mount.js";
import { HowToGetThem, NoSettings } from "../no_settings.jsx";
import { changedLines, Settings } from "../settings_file.jsx";
import { History } from "./history_chart.jsx";
import { FRAME, Plan } from "./layout_plan.jsx";
import { all, groups, history, nameOf, STATES, versions } from "./runs.js";

// The address keeps the choice, so a link can lead to one episode: #day13/fix2_layout/107
function fromAddress() {
  const [day, name, seed] = location.hash.slice(1).split("/");
  // An address from before December 31 has the name that v0.9.1 had until then.
  const file = `${day}/${name}`.replace("/v10_", "/v091_"), run = all.find((one) => one.file === file) ?? all[0];
  return [run, (run.rows.find((row) => row.seed === seed) ?? first(run)).seed];
}
// Open with an episode that has something to tell.
const first = (run) => run.rows.find((row) => row.all !== "1") ?? run.rows[0];

const { at, now, texts } = settings;
// The settings of every version, oldest first. One that is not in this clone keeps its place,
// so nobody takes older settings for those just before.
const stored = versions.map(({ name, runs }) => {
  const { code } = runs.find((run) => texts[at[run.code]] !== undefined) ?? runs[0];
  return { name, commit: nameOf(code), text: texts[at[code]] };
});
// The settings of a run, and the lines that the settings before it did not have.
function settingsOf(run) {
  const text = texts[at[run.code]];
  if (text === undefined) return { text: now, changed: [], known: false };
  const others = stored.slice(0, versions.findIndex(({ name }) => name === run.version)).filter((one) => one.text !== text);
  const older = others.findLast((one) => one.text !== undefined), last = others.at(-1);
  return { text, changed: older ? changedLines(older.text, text) : [], known: true, older, lost: last !== older && last };
}
const Version = ({ name, commit }) => <>{name}(<code>{commit}</code>)</>;
const Compared = ({ changed, older, lost }) => {
  const count = changed.length ? `없던 줄 ${changed.length}개를 칠했습니다.` : "없던 줄은 없고 빠진 줄만 있습니다.";
  if (!lost) return older ? `앞 설정에 ${count}` : "비교할 앞 설정이 없습니다.";
  return <>앞 버전 <Version {...lost} />은 여기에 없어 {older ? <><Version {...older} />의 설정과 비교했습니다. 거기에 {count}</> : "비교하지 않았습니다."} <HowToGetThem /></>;
};

const RUNBOOK = "https://github.com/Kwangseok-Won/robo-cleaner/blob/main/docs/runbook.md";
// The words of the log, to look for in the runbook and in logs/events.jsonl.
const Reason = ({ row: { reason, stage, outcome } }) => (
  <>
    <code>{[reason, stage].filter(Boolean).join(" · ")}</code>{" "}
    <a href={`${RUNBOOK}#${outcome === "stop" ? "집기-전에-멈췄을-때" : "움직이다가-실패했을-때"}`}>할 일</a>
  </>
);

const Facts = ({ run, row }) => (
  <dl>
    {[
      ["이미 찬 곳", row.full_bins ? row.full_bins.split(" ").map((bin) => `${bin}번`).join(", ") : "없음"],
      ["골라야 할 곳", row.asked ? row.asked.split(" ").map((bin) => `${bin}번`).join(" 또는 ") : "없음. 멈춰야 함"],
      ["고른 곳", row.bin ? `${row.bin}번` : "없음"],
      ["벗어난 거리", row.off === null ? "없음" : <>{row.off}mm <span className="whole">(기준 5mm)</span></>],
      ["걸린 시간", Number(row.elapsed_s) ? `${row.elapsed_s}초` : "움직이지 않음"],
      ["기록된 까닭", row.reason ? <Reason row={row} /> : "없음"],
      // The log of one evaluation is stored too. A row of its own would move the chart below.
      ["코드", run.file === "day12/layout" ? <>{row.code} · <a href={`./log.html#day12/${row.episode_id.slice(0, 8)}`}>실행 로그</a></> : row.code],
    ].map(([name, value]) => <div key={name}><dt>{name}</dt><dd>{value}</dd></div>)}
  </dl>
);

function Evaluation() {
  const [[run, seed], choose] = useState(fromAddress);
  const row = run.rows.find((one) => one.seed === seed);
  const runs = useMemo(() => history(run), [run]);
  const { text, changed, known, older, lost } = useMemo(() => settingsOf(run), [run]);
  useEffect(() => { window.history.replaceState(null, "", `#${run.file}/${seed}`); }, [run, seed]);
  useEffect(() => {
    const follow = () => choose(fromAddress());
    window.addEventListener("hashchange", follow);
    return () => window.removeEventListener("hashchange", follow);
  }, []);
  // The same layout again when the other run has it.
  const change = (next) => choose([next, (next.rows.find((one) => one.seed === seed) ?? first(next)).seed]);
  return (
    <>
      <svg width="0" height="0" aria-hidden="true">
        <marker id="arrow" viewBox="0 0 10 10" refX="7" refY="5" markerWidth="4" markerHeight="4" orient="auto">
          <path d="M0 0 10 5 0 10z" fill="context-stroke" />
        </marker>
      </svg>
      <div className="pick">
        <label htmlFor="run">평가</label>
        <select id="run" value={run.file} onChange={(event) => change(all.find((one) => one.file === event.target.value))}>
          {groups.map(({ title, runs }) => (
            <optgroup key={title} label={title}>
              {runs.map((one) => <option key={one.file} value={one.file}>{one.name} · {one.good}/{one.rows.length}</option>)}
            </optgroup>
          ))}
        </select>
        <p role="status"><b>{run.rows.length}회 가운데 {run.good}회</b> 요구사항을 모두 지켰습니다.</p>
      </div>

      <div className="episodes">
        <fieldset className="cards">
          <legend>배치 {run.rows.length}개</legend>
          {run.rows.map((one) => (
            <label key={one.seed} className="card" data-state={one.state}>
              <input type="radio" name="seed" value={one.seed} checked={one.seed === seed} onChange={() => choose([run, one.seed])} aria-label={`시드 ${one.seed}, ${STATES[one.state]}`} />
              <svg viewBox={FRAME} aria-hidden="true"><Plan row={one} /></svg>
              <span aria-hidden="true">{one.seed}</span>
            </label>
          ))}
        </fieldset>
        <section className="one" data-state={row.state} aria-label="고른 배치">
          <svg viewBox={FRAME} role="img" aria-label={`시드 ${seed}의 배치를 위에서 본 그림`}><Plan row={row} big /></svg>
          <div>
            <h2>시드 {seed}</h2>
            <p className="state">{STATES[row.state]}</p>
            <p>{row.why}</p>
            <Facts run={run} row={row} />
          </div>
        </section>
        <ul className="key" aria-label="색의 뜻">
          {Object.entries(STATES).map(([state, name]) => <li key={state} data-state={state}>{name}</li>)}
        </ul>
      </div>

      <section>
        <h2>고칠 때마다 같은 배치는 어떻게 달라졌나</h2>
        <p className="lead">점 하나가 한 에피소드이고 세로는 수납장 가운데에서 벗어난 거리(mm)입니다. 점선은 안착 기준 5mm입니다. 큰 점과 선은 고른 시드 {seed}입니다. 점을 누르면 그 에피소드로 바뀝니다.</p>
        <History runs={runs} run={run} seed={seed} onChoose={(next, other) => choose([all.find((one) => one.file === next.file), other])} />
      </section>

      <section>
        <h2>이 평가에 쓴 설정 파일</h2>
        {text === null ? <NoSettings /> : (
          <>
            <p className="lead">
              {known
                ? <><code>config/robo_cleaner.toml</code> · 커밋 <code>{run.code}</code>. {run.code.endsWith("+") && "+는 커밋하지 않은 변경도 있던 실행이라는 뜻입니다. 여기에는 커밋에 든 설정이 나옵니다. "}<Compared {...{ changed, older, lost }} /></>
                : <>커밋 <code>{run.code}</code>가 여기에 없어 <b>지금의 설정</b>을 보여 줍니다. <HowToGetThem /></>}
              {" "}읽기만 할 수 있습니다.
            </p>
            <Settings text={text} changed={changed}>
              {older && <a className="desktop" href={`./settings.html#${idOf(older.text)}/${idOf(text)}`}>{lost ? `${older.name}의` : "앞"} 설정과 나란히 비교</a>}
            </Settings>
          </>
        )}
      </section>
    </>
  );
}

mount("#eval", <Evaluation />);
