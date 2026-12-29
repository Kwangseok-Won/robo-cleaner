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
        // The same py for all: only the time decides which sample is the nearest, as in seek().
        Plot.tip(success.frames, Plot.pointerX({
          x: "t", y, py: () => 0, maxRadius: Infinity, title, fontSize: 13, lineHeight: 1.45 })),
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
    const room = Math.floor(frame.getBoundingClientRect().width); // rounded up, it would be scaled down again
    if (!room || room === width) return;
    width = room;
    frame.querySelectorAll("svg").forEach(old => old.remove());
    frame.prepend(plot("상자 높이 · 상판 위 mm", height, 95, [0, 40, 80], 150, false),
                  plot("상자에 닿은 턱 · 개", "jaws", 2.2, [0, 1, 2], 124, true));
    show(time);
  }
  draw(); // an error here ends in the refusal of the page
  new ResizeObserver(draw).observe(frame);

  // Press or drag anywhere to go to the nearest sample, the one that the tip tells.
  function seek({ clientX }) {
    const time = (clientX - frame.getBoundingClientRect().left - GUTTER) / (width - 2 * GUTTER) * end;
    const off = ({ t }) => Math.abs(t - time);
    jump(success.frames.reduce((best, next) => off(next) <= off(best) ? next : best).t);
  }
  // One finger may only want to scroll the page. Chromium needs 15 pixels to see that and then
  // takes the finger away, so wait longer before a way to the side moves the time.
  // A tap does so at once. Two fingers zoom the page.
  let press = null, dragging = false;
  frame.addEventListener("pointerdown", event => {
    if (event.button) return;
    event.stopPropagation(); // or Plot pins its tip
    press = event.isPrimary ? event : null;
    dragging = event.pointerType !== "touch";
    if (!dragging) return; // the chart keeps a finger by itself, so its tip can follow
    frame.setPointerCapture(event.pointerId);
    seek(event);
  }, true);
  frame.addEventListener("pointermove", event => {
    const held = event.pointerType === "touch" || frame.hasPointerCapture(event.pointerId);
    if (!held || event.pointerId !== press?.pointerId) return;
    const right = Math.abs(event.clientX - press.clientX), down = Math.abs(event.clientY - press.clientY);
    dragging ||= right > down && Math.hypot(right, down) >= 16;
    if (dragging) seek(event);
  });
  // A click has whole pixels only, so take the place of the press.
  frame.addEventListener("click", () => {
    if (press && !dragging) seek(press);
  });
  return show;
}
