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
  const title = (frame, i) => `${seconds(frame.t)}초 · ${stageName(frame.stage)}\n` +
    `성공  ${told(frame)}\n실패  ${told(failure.frames[i])}`;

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
        Plot.tip(success.frames, Plot.pointerX({ x: "t", y, title, fontSize: 13, lineHeight: 1.45 })),
      ],
    });
  }

  const frame = parent.querySelector(".frame"), now = parent.querySelector(".now");
  let width = 0, time = 0;
  function show(value) {
    time = value;
    now.style.translate = GUTTER + time / end * (width - 2 * GUTTER) + "px";
  }
  function draw() {
    if (!frame.clientWidth || frame.clientWidth === width) return;
    width = frame.clientWidth;
    frame.querySelectorAll("svg").forEach(old => old.remove());
    frame.prepend(plot("상자 높이 · 상판 위 mm", height, 95, [0, 40, 80], 150, false),
                  plot("상자에 닿은 턱 · 개", "jaws", 2.2, [0, 1, 2], 124, true));
    show(time);
  }
  draw(); // an error here ends in the refusal of the page
  new ResizeObserver(draw).observe(frame);

  // Press or drag anywhere to go to the nearest sample, the one that the tip tells.
  function seek(event) {
    const x = event.clientX - frame.getBoundingClientRect().left - GUTTER;
    const off = ({ t }) => Math.abs(t - x / (width - 2 * GUTTER) * end);
    jump(success.frames.reduce((best, next) => off(next) < off(best) ? next : best).t);
  }
  // One finger may only want to scroll the page, so it has to tap or to go more sideways than
  // up or down. Two fingers zoom the page.
  let press = null, dragging = false;
  frame.addEventListener("pointerdown", event => {
    if (event.button) return;
    event.stopPropagation(); // or Plot pins its tip
    frame.setPointerCapture(event.pointerId);
    press = event.isPrimary ? event : null;
    dragging = event.pointerType !== "touch";
    if (dragging) seek(event);
  }, true);
  frame.addEventListener("pointermove", event => {
    if (event.pointerId !== press?.pointerId || !frame.hasPointerCapture(event.pointerId)) return;
    const [right, down] = ["clientX", "clientY"].map(side => Math.abs(event[side] - press[side]));
    dragging ||= right >= 10 && right > down;
    if (dragging) seek(event);
  });
  frame.addEventListener("click", seek);
  return show;
}
