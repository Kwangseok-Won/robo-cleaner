// Every dot is an episode. D3 turns numbers into places, and React draws them.
import { Delaunay, line, scaleBand, scaleLinear, scalePoint } from "d3";
import { useEffect, useMemo, useRef, useState } from "react";

const LIMIT = 5; // millimetres, docs/requirements.md
const [TOP, BOTTOM, SIDE, HIGH] = [58, 46, 34, 300];

// Episodes without a distance: stopped before gripping, or failed on the way.
const lane = (row) => (row.off !== null ? null : row.outcome === "stop" ? "stop" : "lost");

export function History({ runs, run, seed, onChoose }) {
  const frame = useRef(null), pressed = useRef(null);
  const [width, setWidth] = useState(0);
  const [near, setNear] = useState(null);
  useEffect(() => {
    const watch = new ResizeObserver(([entry]) => setWidth(Math.floor(entry.contentRect.width)));
    watch.observe(frame.current);
    return () => watch.disconnect();
  }, []);

  const { columns, y, ticks, dots, delaunay, way } = useMemo(() => {
    const columns = scaleBand(runs.map((one) => one.file), [SIDE, width]).padding(0.12);
    const highest = Math.max(6, ...runs.flatMap((one) => one.rows.map((row) => row.off ?? 0)));
    const y = scaleLinear([0, highest], [HIGH - BOTTOM, TOP]);
    const seeds = scalePoint(runs[0].rows.map((row) => row.seed), [0, columns.bandwidth()]).padding(1);
    const dots = runs.flatMap((one) => one.rows.map((row) => {
      const at = { stop: 14, lost: 34 }[lane(row)] ?? y(row.off);
      return { run: one, row, x: columns(one.file) + seeds(row.seed), y: at };
    }));
    const delaunay = Delaunay.from(dots, (dot) => dot.x, (dot) => dot.y);
    const way = line((dot) => dot.x, (dot) => dot.y).defined((dot) => lane(dot.row) === null);
    return { columns, y, ticks: y.ticks(4), dots, delaunay, way };
  }, [runs, width]);

  const point = (event) => {
    const { left, top } = event.currentTarget.getBoundingClientRect();
    const dot = dots[delaunay.find(event.clientX - left, event.clientY - top)];
    return Math.hypot(dot.x - event.clientX + left, dot.y - event.clientY + top) < 24 ? dot : null;
  };
  const chosen = dots.filter((dot) => dot.row.seed === seed);
  // A dot of an older chart is not under the pointer any more.
  const shown = dots.includes(near) ? near : chosen.find((dot) => dot.run.file === run.file);
  return (
    <div className="history" ref={frame}>
      {width > 0 && (
        <svg
          width={width} height={HIGH} role="img"
          aria-label={`시드 ${seed}가 가운데에서 벗어난 거리. ${chosen.map((dot) => `${dot.run.name} ${dot.row.off === null ? "거리 없음" : `${dot.row.off}mm`}`).join(", ")}`}
          onPointerMove={(event) => { if (event.pointerType === "mouse") setNear(point(event)); }}
          onPointerLeave={() => setNear(null)}
          // A click has whole pixels only. Between two near dots that would be the other one.
          onPointerDown={(event) => { pressed.current = [point(event), event.clientX, event.clientY]; }}
          onClick={(event) => {
            const [dot, x, y] = pressed.current;
            if (dot && Math.hypot(event.clientX - x, event.clientY - y) < 5) onChoose(dot.run, dot.row.seed);
          }}
        >
          {runs.map((one) => (
            <rect key={one.file} className="column" data-here={one.file === run.file || undefined} x={columns(one.file)} y="0" width={columns.bandwidth()} height={HIGH - BOTTOM + 6} rx="6" />
          ))}
          {ticks.map((tick) => (
            <g key={tick} className="tick" transform={`translate(0 ${y(tick)})`}>
              <line x1={SIDE} x2={width} />
              <text x={SIDE - 7} dy=".32em">{tick}</text>
            </g>
          ))}
          <line className="limit" x1={SIDE} x2={width} y1={y(LIMIT)} y2={y(LIMIT)} />
          <text className="lane" x={SIDE - 7} y="14" dy=".32em">멈춤</text>
          <text className="lane" x={SIDE - 7} y="34" dy=".32em">실패</text>
          <path className="way" d={way(chosen)} />
          {dots.map((dot) => (
            <circle
              key={`${dot.run.file}${dot.row.seed}`} className="dot" data-state={dot.row.state}
              data-chosen={dot.row.seed === seed || undefined} cx={dot.x} cy={dot.y} r={dot.row.seed === seed ? 5 : 2.6}
            />
          ))}
          {shown && <circle className="ring" cx={shown.x} cy={shown.y} r="9" />}
          {runs.map((one) => {
            const middle = columns(one.file) + columns.bandwidth() / 2;
            return (
              <text key={one.file} className="name" x={middle} y={HIGH - 24}>
                {one.short}<tspan x={middle} dy="1.4em">{one.good}/{one.rows.length}</tspan>
              </text>
            );
          })}
        </svg>
      )}
      <p className="told">{shown && <><b>{shown.run.name}</b> · 시드 {shown.row.seed} · {shown.row.why}</>}</p>
    </div>
  );
}
