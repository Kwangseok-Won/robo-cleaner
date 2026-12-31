import { makeChart } from "/chart.js";

const $ = selector => document.querySelector(selector);
const label = {
  standby: "대기", unfold: "팔 펴기", prepare: "준비", approach: "접근",
  descend: "하강", close: "집기", hold: "유지", lift: "들기", carry: "운반",
  lower: "내리기", release: "놓기", retreat: "후퇴", settle: "안착 확인",
  SELECT: "수납장 선택", FINISH: "종료",
};
const result = { success: "성공", failure: "실패" };
const safety = { clear: "위반 없음", violation: "위반", unknown: "미확인" };
const seconds = time => time.toFixed(3);
const stageName = stage => label[stage] ?? stage;

async function load(path) {
  const response = await fetch("/data/" + path, {cache: "no-store"});
  if (!response.ok) throw Error(path + " HTTP " + response.status);
  return path.endsWith(".json") ? response.json() : response.arrayBuffer();
}

async function loadModel(mj, record, bytes) {
  if (record.version !== mj.mj_versionString()) throw Error("MuJoCo version mismatch");
  if (crypto.subtle) {
    const digest = new Uint8Array(await crypto.subtle.digest("SHA-256", bytes));
    const hex = Array.from(digest, x => x.toString(16).padStart(2, "0")).join("");
    if (hex !== record.model_sha256) throw Error("Model checksum mismatch");
  }
  // MjVFS.addBuffer() would take the 70 MB byte by byte, for many seconds.
  const file = "/model.mjb", none = new mj.MjVFS();
  mj.FS.writeFile(file, new Uint8Array(bytes), {canOwn: true});
  try {
    const model = mj.MjModel.mj_loadModel(file, none);
    if (model.nq !== record.nq) throw Error("Model qpos dimension mismatch");
    return model;
  } finally {
    none.delete();
    mj.FS.unlink(file);
  }
}

function makePanel(episode) {
  const panel = $("#panel").content.firstElementChild.cloneNode(true);
  const {outcome, episode_id, elapsed_s, metrics, reason} = episode;
  panel.className = outcome;
  panel.querySelector("strong").textContent = outcome === "success" ? "안착 성공" : "운반 실패";
  panel.querySelector(".episode").textContent = episode_id;
  panel.querySelector("canvas").setAttribute("aria-label", result[outcome] + " 에피소드의 SO-101 자세");
  const detail = [];
  if (outcome === "success" && metrics) {
    detail.push("최대 중심 오차 " + metrics.max_error_mm.toFixed(3) + " mm");
    detail.push("벽 위 최소 여유 " + metrics.min_gap_mm.toFixed(3) + " mm");
  } else if (reason) {
    if (reason === "Lost grip at carry") detail.push("운반 중 집게를 미리 열어 상자를 놓침");
    detail.push(reason);
  }
  panel.querySelector(".result p").textContent = detail.join(" · ");
  panel.querySelector("small").textContent =
    "종료 " + seconds(elapsed_s) + " s  ·  R-05 " + safety[episode.safety] + "  ·  " + episode.environment;
  $("#panels").append(panel);
  return panel;
}

function makeLog(episode, jump) {
  const log = $("#log").content.firstElementChild.cloneNode(true);
  log.className = episode.outcome;
  log.querySelector("summary").textContent =
    result[episode.outcome] + " 에피소드 · 사건 " + episode.events.length + "건";
  const buttons = episode.events.map(event => {
    const item = document.createElement("li");
    const button = document.createElement("button");
    const time = document.createElement("span");
    time.className = "mono";
    time.textContent = "#" + event.seq + " · " + seconds(event.sim_time_s) + " s";
    const text = [stageName(event.stage), event.event, event.reason].filter(Boolean);
    button.append(time, text.join(" · "));
    button.onclick = () => jump(event.sim_time_s);
    item.append(button);
    log.querySelector("ol").append(item);
    return button;
  });
  $("#logs").append(log);
  return buttons;
}

// Select the most recent recorded sample. Never extrapolate a stopped arm.
function frameIndex(frames, time) {
  let lo = 0, hi = frames.length;
  while (lo + 1 < hi) {
    const mid = Math.floor((hi + lo) / 2);
    if (frames[mid].t <= time + 1e-9) lo = mid;
    else hi = mid;
  }
  return lo;
}

function player(mj, model, episodes, replay) {
  const success = episodes.find(e => e.outcome === "success");
  const failure = episodes.find(e => e.outcome === "failure");
  if (!success || !failure || episodes.length !== 2) throw Error("Expected one success and one failure");
  const end = Math.max(success.elapsed_s, failure.elapsed_s);
  const entries = [success, failure].map(episode => {
    if (!episode.frames.length || episode.frames.some((f, i) =>
        f.qpos.length !== model.nq || !Number.isFinite(f.t) || (i && f.t < episode.frames[i-1].t))) {
      throw Error("Invalid samples for " + episode.episode_id);
    }
    return {episode, panel: makePanel(episode), log: makeLog(episode, jump)};
  });
  const scene = replay(mj, model, entries, $("#path"));
  const stages = new Map();
  for (const {stage, t} of success.frames) {
    if (stage === "standby" || stages.has(stage)) continue;
    const button = document.createElement("button");
    button.textContent = stageName(stage);
    button.title = seconds(t) + " s";
    button.onclick = () => jump(t);
    $("#stages").append(button);
    stages.set(stage, button);
  }
  let current = 0, exact = 0, running = false, last, animation;
  const seek = $("#seek");
  seek.max = end;
  $("#end").textContent = seconds(end);
  $("#viewer").hidden = false;
  const chart = makeChart($("#chart"), success, failure, end, stageName, jump);

  function show(t) {
    exact = Math.min(t, end);
    current = Number(seconds(exact)); // what the clock says, or a card could stay one sample behind it
    seek.value = current;
    $("#time").textContent = seconds(current);
    const indices = entries.map(({episode, panel, log}) => {
      const index = frameIndex(episode.frames, current);
      const frame = episode.frames[index];
      panel.querySelector(".stamp b").textContent = stageName(frame.stage)
        + (current >= episode.elapsed_s ? " · 종료" : "");
      panel.querySelector(".stamp span").textContent = seconds(frame.t) + " s";
      panel.querySelector(".grip").textContent = "집게 턱 접촉  " + frame.jaws + " / 2";
      // A stop and its judgement share a clock tick but have distinct sequence numbers.
      const active = episode.events.findLast(e => e.sim_time_s <= current);
      log.forEach((button, i) => setCurrent(button, episode.events[i].sim_time_s === active?.sim_time_s));
      return index;
    });
    const stage = success.frames[indices[0]].stage;
    stages.forEach((button, key) => setCurrent(button, stage === key));
    scene.show(indices);
    chart(current);
  }

  function setPlaying(play) {
    running = play;
    cancelAnimationFrame(animation);
    $("#play span").textContent = play ? "일시 정지" : "재생";
    $("#play path").setAttribute("d", play ? "M7 5h3v14H7zM14 5h3v14h-3z" : "M6 4v16l13-8z");
    if (play) {
      if (current >= end) show(0);
      last = performance.now();
      animation = requestAnimationFrame(tick);
    }
  }

  function tick(now) {
    try {
      show(exact + Math.max(0, now - last) * Number($("#rate").value) / 1000);
      last = now;
      if (current >= end) setPlaying(false);
      else animation = requestAnimationFrame(tick);
    } catch (error) {
      setPlaying(false);
      report(error);
    }
  }

  function jump(t) {
    setPlaying(false);
    try { show(t); } catch (error) { report(error); }
  }

  $("#play").onclick = () => setPlaying(!running);
  $("#reset").onclick = () => scene.reset();
  $("#start").onclick = () => jump(0);
  $("#finish").onclick = () => jump(end);
  $("#failure").onclick = () => jump(failure.events.find(e => e.event === "stopped")?.sim_time_s ?? failure.elapsed_s);
  seek.oninput = () => jump(Number(seek.value));
  document.addEventListener("visibilitychange", () => {
    if (document.hidden) setPlaying(false);
  });
  show(end);
}

function setCurrent(button, current) {
  if (current !== button.hasAttribute("aria-current")) {
    if (current) button.setAttribute("aria-current", "step");
    else button.removeAttribute("aria-current");
  }
}

function report(error) {
  console.error(error);
  $("#viewer").hidden = true;
  $("#loading").hidden = false;
  $("#loading").textContent = "재생할 수 없습니다. " + error.message;
  $("#engine").classList.remove("ready");
}

async function start() {
  const [{default: init}, {replay}, record, bytes] = await Promise.all([
    import("/vendor/mujoco.js"), import("/scene.js"), load("compare.json"), load("model.mjb"),
  ]);
  const mj = await init();
  const model = await loadModel(mj, record, bytes);
  player(mj, model, record.episodes, replay);
  $("#loading").hidden = true;
  $("#engine").textContent = "MuJoCo " + record.version + " · WASM";
  $("#engine").classList.add("ready");
}
start().catch(report);
