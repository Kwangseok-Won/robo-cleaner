// The desk from above, as the camera sees it: +x to the right, +y up. In millimetres.
import scene from "../intro/scene.json";
import layouts from "./layouts.json";

const mm = (metres) => 1000 * metres;
const [LEFT, TOP, WIDE, HIGH] = [-62, -262, 372, 524];
export const FRAME = `${LEFT} ${TOP} ${WIDE} ${HIGH}`;
const outer = mm(scene.bins[6].parts[0].half[0]) + 5; // half of a bin with its walls
const [long, short] = scene.boxes[1].half.map((half) => 2 * mm(half));
const place = ([x, y, turn]) => `translate(${mm(x)} ${-mm(y)}) rotate(${-turn})`;

// The long side of the tower lies along y when it is not turned. A stored box lies along x.
const Box = ({ at, className, upright = false }) => {
  const [width, height] = upright ? [short, long] : [long, short];
  return <rect className={className} transform={place(at)} x={-width / 2} y={-height / 2} width={width} height={height} rx="4" />;
};

export function Plan({ row, big = false }) {
  const { tower, bins, stored } = layouts[row.seed];
  const answers = row.asked.split(" ").filter(Boolean);
  const [x, y] = [mm(tower[0]), -mm(tower[1])];
  const goal = row.bin && bins[row.bin];
  return (
    <>
      {Object.entries(bins).map(([number, at]) => (
        <g key={number} className="bin" data-answer={answers.includes(number) || undefined}>
          <g transform={place(at)}>
            <rect className="tab" x={-outer - 40} y="-20" width="42" height="40" />
            <rect className="walls" x={-outer} y={-outer} width={2 * outer} height={2 * outer} rx="5" />
          </g>
          {stored[number] && <Box at={stored[number]} className="stored" />}
          {big && <text x={mm(at[0]) + 40} y={-mm(at[1]) + 50}>{number}</text>}
        </g>
      ))}
      <Box at={tower} className="tower" upright />
      {goal && (
        // From the tower to where the box went, a little bent so it does not hide the tower.
        <path className="way" markerEnd="url(#arrow)" d={`M${x} ${y}Q${(x + mm(goal[0])) / 2 + 26} ${(y - mm(goal[1])) / 2} ${mm(goal[0])} ${-mm(goal[1])}`} />
      )}
      {!goal && <path className="halt" transform={`translate(${x} ${y})`} d="M-13-30h26l17 17v26l-17 17h-26l-17-17v-26z" />}
      {big && <circle className="base" r="16" />}
      {big && <text className="note" x="0" y="42">로봇</text>}
    </>
  );
}
