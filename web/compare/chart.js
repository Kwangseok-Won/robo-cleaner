// Both episodes from start to end: how high the box is and how many jaws touch it.
// index.html loads D3 and Observable Plot as plain scripts, so there is no build step.
const { Plot } = globalThis;
const GUTTER = 8; // half the thumb of the slider, so that the line of now stays above it
const seconds = time => time.toFixed(3);

export function makeChart(parent, success, failure, end, stageName, jump) {
  const height = ({ box }) => 1000 * (box[2] - success.desk);
  // The first sample without both jaws, after the last one with them.
  const held = ({ frames }) => seconds(frames[frames.findLastIndex(frame => frame.jaws === 2) + 1].t);
  parent.querySelector("p").textContent =
    `두 턱이 함께 상자에 닿아 있던 때는 성공이 ${held(success)}초, 실패가 ${held(failure)}초까지입니다.`;

  const named = [success, failure].map(({ frames, outcome }) =>
    ({ ...frames.at(-1), name: parent.querySelector(".key." + outcome).textContent }));
  const told = frame => frame ? `${height(frame).toFixed(1)} mm · 턱 ${frame.jaws}개` : "이미 끝남";

  function plot(name, y, top, ticks, size, axis) {
    const line = (episode, options) =>
      Plot.lineY(episode.frames, { x: "t", y, stroke: `var(--${episode.outcome})`, ...options });
    return Plot.plot({
      width, height: size, marginTop: 34, marginRight: GUTTER, marginBottom: axis ? 24 : 4, marginLeft: GUTTER,
      style: { fontSize: "12px" },
      x: { domain: [0, end], axis: null }, y: { domain: [0, top], axis: null },
      marks: [
        Plot.text([name], { frameAnchor: "top-left", dy: -26, dx: -GUTTER, fontWeight: 600 }),
        Plot.gridY(ticks, { strokeOpacity: 0.14 }),
        Plot.text(ticks, { x: 0, y: tick => tick, text: String, textAnchor: "start", dy: -8 }),
        axis ? Plot.axisX({ ticks: 8, tickSize: 0, label: null, tickFormat: tick => tick + "초" }) : null,
        // Both take the same way at first, so the failure lies as a wide band under the success.
        line(failure, { strokeWidth: 7, strokeOpacity: 0.5 }),
        line(success, { strokeWidth: 2 }),
        Plot.dot([failure.frames.at(-1)], { x: "t", y, r: 5, fill: "var(--failure)", stroke: "white", strokeWidth: 2 }),
        // Named on the lines too, for eyes and prints that do not tell the colours apart.
        Plot.text(named, { x: "t", y, text: "name", textAnchor: "end", dx: -8, dy: -13 }),
      ],
    });
  }

  const frame = parent.querySelector(".frame"), now = parent.querySelector(".now"), tip = parent.querySelector(".tip");
  const across = time => GUTTER + time / end * (width - 2 * GUTTER) + "px";
  let width = 0, time = 0, left = null; // the time of a tip that a finger has left behind
  function show(value) {
    time = value;
    now.style.translate = across(time);
    if (left !== null && left !== time) hide();
  }
  function hide() {
    tip.hidden = true;
    left = null;
  }
  function draw() {
    const room = Math.floor(frame.getBoundingClientRect().width); // rounded up, it would be scaled down again
    if (!room || room === width) return;
    width = room;
    frame.querySelectorAll("svg").forEach(old => old.remove());
    frame.prepend(plot("상자 높이 · 상판 위 mm", height, 95, [0, 40, 80], 150, false),
                  plot("상자에 닿은 턱 · 개", "jaws", 2.2, [0, 1, 2], 124, true));
    hide();
    show(time);
  }
  draw(); // an error here ends in the refusal of the page
  new ResizeObserver(draw).observe(frame);

  // The tip tells the sample nearest in time. A press or a drag anywhere goes to the same one.
  function tell({ clientX, pointerType }) {
    const at = (clientX - frame.getBoundingClientRect().left - GUTTER) / (width - 2 * GUTTER) * end;
    const off = i => Math.abs(success.frames[i].t - at);
    const i = success.frames.reduce((best, _, next) => off(next) < off(best) ? next : best, 0);
    const sample = success.frames[i];
    tip.firstElementChild.textContent = `${seconds(sample.t)}초 · ${stageName(sample.stage)}\n` +
      `성공  ${told(sample)}\n실패  ${told(failure.frames[i])}`;
    tip.style.translate = across(sample.t);
    tip.classList.toggle("late", sample.t > end / 2);
    tip.hidden = false;
    left = pointerType === "touch" ? sample.t : null;
    return sample.t;
  }
  const seek = event => jump(tell(event));

  // One finger may only want to scroll the page. Chromium needs 15 pixels to see that and then
  // takes the finger away, so wait longer before a way to the side moves the time.
  // A tap does so at once. Two fingers zoom the page.
  let press = null, place = null, dragging = false;
  frame.addEventListener("pointerdown", event => {
    if (event.button) return;
    press = place = event.isPrimary ? event : null;
    dragging = event.pointerType !== "touch";
    if (!dragging) return;
    frame.setPointerCapture(event.pointerId);
    seek(event);
  });
  frame.addEventListener("pointermove", event => {
    if (event.pointerType !== "touch" && !frame.hasPointerCapture(event.pointerId)) return void tell(event);
    if (event.pointerId !== press?.pointerId) return;
    place = event;
    const right = Math.abs(event.clientX - press.clientX), down = Math.abs(event.clientY - press.clientY);
    dragging ||= right > down && Math.hypot(right, down) >= 16;
    if (dragging) seek(event);
  });
  frame.addEventListener("pointerleave", event => {
    if (event.pointerType !== "touch") hide();
  });
  // A click has whole pixels only, so take the last place of the finger.
  frame.addEventListener("click", () => {
    if (press && !dragging) seek(place);
  });
  return show;
}
