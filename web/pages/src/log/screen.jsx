// A terminal that only shows: xterm.js without its input.
import { FitAddon } from "@xterm/addon-fit";
import { SearchAddon } from "@xterm/addon-search";
import { Terminal } from "@xterm/xterm";
import "@xterm/xterm/css/xterm.css";
import { useEffect, useRef } from "react";
import { Handle } from "../handle.jsx";

Terminal.strings.promptLabel = "실행 로그, 읽기 전용";

// xterm.js does not scroll with a finger. Without a mouse it gets as high as the log, and the page scrolls.
const FINGER = matchMedia("not (any-pointer: fine)");
// The current match is selected as well, so it has the colour of a selection.
const MARKS = { matchBackground: "#5c4a00", matchOverviewRuler: "#c79a00", activeMatchColorOverviewRuler: "#c79a00" };
const MANY = 1000; // matches are enough. The search stops counting there.
// Room for all rows of these lines, so that the first one can always be found: a letter takes up to two of the
// twenty or more columns.
const roomFor = (lines) => lines.reduce((sum, { length }) => sum + 1 + Math.ceil(length / 10), 0);

export default function Screen({ id, lines, follow, find, onFound }) {
  const place = useRef(null), terminal = useRef(null), written = useRef(0), room = useRef(0);
  const begins = useRef([]); // for each row of the text as it was written: the number of the line that begins there, or nothing
  const fit = useRef(null), running = useRef(follow), shown = useRef(id);
  running.current = follow;
  shown.current = id;
  useEffect(() => {
    const fontFamily = "ui-monospace, Consolas, monospace", fontSize = matchMedia("(max-width: 560px)").matches ? 12 : 13;
    Object.assign(place.current.style, { fontFamily, fontSize: `${fontSize}px` }); // log.css measures the numbers of the lines in it
    const term = terminal.current = new Terminal({
      disableStdin: true, minimumContrastRatio: 4.5,
      screenReaderMode: !FINGER.matches, // a second tree of all rows would stop a phone for seconds
      reflowCursorLine: true, // the last line as well, because nobody types there
      allowProposedApi: true, // for the marks of the search
      fontFamily, fontSize, lineHeight: 1.25,
      theme: { background: "#10263a", foreground: "#dfe9f1", selectionBackground: "#3f6d95" },
    });
    const size = new FitAddon(), search = new SearchAddon({ highlightLimit: MANY });
    term.loadAddon(size);
    term.loadAddon(search);
    term.open(place.current);
    if (FINGER.matches) place.current.querySelector(".xterm-rows").removeAttribute("aria-hidden"); // a reader gets the rows themselves
    else place.current.querySelector(".live-region").setAttribute("aria-live", "off"); // it stops after 21 lines. The page tells the newest one
    // What `begins` tells, but for each row of the terminal: there a long line goes on in the rows below its first one.
    // It is known until the terminal is emptied, or breaks the lines at another width.
    let numbers = [], next = 0;
    const forget = () => { numbers = []; next = 0; };
    term.parser.registerEscHandler({ final: "c" }, () => { forget(); return false; });
    const numberUntil = (row) => {
      const { active } = term.buffer, last = written.current ? active.baseY + active.cursorY : -1; // nothing is written below it
      while (numbers.length <= Math.min(row, last)) numbers.push(active.getLine(numbers.length).isWrapped ? "" : begins.current[next++]);
    };
    term.onRender(({ start, end }) => { // in the same picture as the rows. log.css draws them
      const rows = place.current.querySelector(".xterm-rows").children, { viewportY } = term.buffer.active;
      numberUntil(viewportY + end);
      for (let i = start; i <= end && rows[i]; i++) rows[i].dataset.line = numbers[viewportY + i] ?? "";
    });
    // A place in the text, to find it again when the lines are broken at another width. It counts the letters before it in
    // its line, because a wide one that does not fit in a row leaves the last column empty.
    const hold = ({ x, y }) => {
      const { active } = term.buffer, allIn = (row) => active.getLine(row).translateToString(true).length;
      const before = (x, row) => active.getLine(row).translateToString(false, 0, x).length;
      let first = y, letters = before(x, y);
      while (active.getLine(first).isWrapped) letters += allIn(--first);
      const line = term.registerMarker(first - active.baseY - active.cursorY);
      return () => {
        let row = line.line, column = 0;
        line.dispose();
        for (; letters >= allIn(row) && active.getLine(row + 1)?.isWrapped; row++) letters -= allIn(row);
        while (column < term.cols && (before(column, row) < letters || !active.getLine(row).getCell(column).getWidth())) column++; // the second half of a wide one is no place
        return { x: column, y: row };
      };
    };
    // In a lower window xterm.js would keep the last line. A reader keeps the first one, except at the end of a run.
    // What is marked would be lost, or be another text, and the search would go on from there.
    fit.current = () => {
      // There is always room for three digits. So the text of a run does not move before its thousandth line.
      place.current.style.setProperty("--digits", Math.max(3, `${written.current}`.length));
      const { cols, rows } = size.proposeDimensions() ?? {};
      if (!cols || (!FINGER.matches && cols === term.cols && rows === term.rows)) return;
      const now = term.buffer.active, atEnd = running.current && now.viewportY === now.baseY, { start, end } = term.getSelectionPosition() ?? {};
      const [top, ...marked] = [{ x: 0, y: now.viewportY }, ...(start ? [start, end] : [])].map(hold);
      if (cols !== term.cols) forget();
      term.resize(cols, term.rows);
      term.resize(cols, FINGER.matches ? now.baseY + now.cursorY + 1 : rows);
      // xterm.js 6 scrolls from where it was in the old size. Far above the top it finds its place again.
      const first = top().y, [from, until] = marked.map((find) => find());
      term.scrollLines(-1e6);
      term.scrollLines(atEnd ? now.baseY : first);
      if (from) term.select(from.x, from.y, (until.y - from.y) * cols + until.x - from.x);
    };
    const keys = {
      ArrowUp: () => term.scrollLines(-1), ArrowDown: () => term.scrollLines(1),
      PageUp: () => term.scrollPages(-1), PageDown: () => term.scrollPages(1),
      Home: () => term.scrollToTop(), End: () => term.scrollToBottom(),
    };
    // Every other key stays with the browser, so Tab leaves the terminal and Ctrl+C copies.
    term.attachCustomKeyEventHandler((event) => {
      if (event.type === "keydown" && keys[event.key] && !FINGER.matches) {
        keys[event.key]();
        event.preventDefault();
      }
      return false;
    });
    // A finger beside a mouse, as on many laptops. As in every box that scrolls, its first move decides
    // between the lines and the page. That move is shorter than a line.
    let from = 0, own;
    const touch = {
      touchstart({ touches: [{ clientY }] }) { from = clientY; own = undefined; },
      touchmove(event) {
        if (event.touches.length > 1) own = false; // two fingers zoom
        const up = from - event.touches[0].clientY, { active } = term.buffer;
        own ??= active.viewportY !== (up > 0 ? active.baseY : 0);
        if (!own) return;
        event.preventDefault();
        const { height } = place.current.querySelector(".xterm-rows").firstElementChild.getBoundingClientRect();
        const count = Math.trunc(up / height);
        term.scrollLines(count);
        from -= count * height;
      },
    };
    if (!FINGER.matches) for (const [name, act] of Object.entries(touch)) place.current.addEventListener(name, act, { passive: false });
    const rowOf = (line) => { // or the one behind the last line
      numberUntil(Infinity);
      const row = numbers.indexOf(line + 1);
      return row < 0 ? numbers.length : row;
    };
    // The index is -1 behind the last one that it counts.
    search.onDidChangeResults(({ resultIndex, resultCount }) => {
      const count = `${resultCount}곳${resultCount === MANY ? " 이상" : ""}`;
      onFound(!resultCount ? "없음" : resultIndex < 0 ? count : `${count} 가운데 ${resultIndex + 1}번째`);
    });
    // Behind the text that is still on its way. Otherwise it would go on in the old one, and end at the last match.
    // With the lines of an event it goes there, wherever the match before was and even if the text stands there in another way.
    // Those lines are only on the screen where somebody asked for them. By now it may show another record.
    const early = find.current;
    find.current = (text, back, typing, lines, on) => term.write("", () => {
      if (lines && on !== shown.current) return;
      const [first, end] = lines?.map(rowOf) ?? [];
      if (lines) term.select(0, first, 1);
      if (!text) { search.clearDecorations(); onFound(""); return; }
      search[back ? "findPrevious" : "findNext"](text, { decorations: MARKS, incremental: typing });
      let row = term.getSelectionPosition()?.start.y;
      if (lines && !(row >= first && row < end)) {
        row = first;
        term.selectLines(first, end - 1);
        term.scrollToLine(first);
      }
      if (FINGER.matches && row !== undefined) place.current.querySelector(".xterm-rows").children[row].scrollIntoView({ block: "center" });
    });
    if (early) setTimeout(() => find.current(...early)); // the next effect writes the lines first
    // The browser calls it when a picture is nearly finished. The rows would stand in it as xterm.js leaves them, a line too
    // high or too low, and jump back in the next one.
    let late;
    const observer = new ResizeObserver(() => { clearTimeout(late); late = setTimeout(() => fit.current()); });
    observer.observe(place.current);
    return () => { observer.disconnect(); clearTimeout(late); term.dispose(); };
  }, []);
  useEffect(() => {
    terminal.current.write("\x1bc", () => fit.current()); // behind the text that is still on its way. reset() would come before it
    written.current = room.current = 0;
    begins.current = [];
  }, [id]);
  useEffect(() => {
    const more = lines.slice(written.current);
    if (!more.length) return;
    const start = written.current ? "\r\n" : "\x1b[?25l"; // no cursor, because nobody types here
    // Without a mouse the page scrolls, and not the terminal. It goes on with the newest line if that one was in sight.
    const last = () => place.current.querySelector(".xterm-rows").lastElementChild;
    const goesOn = FINGER.matches && follow && written.current > 0 && last().getBoundingClientRect().bottom < innerHeight + 4;
    for (const line of more) begins.current.push(++written.current, ...line.split("\r\n").slice(1).fill("")); // the details of an event
    room.current += roomFor(more);
    terminal.current.options.scrollback = Math.max(terminal.current.options.scrollback, room.current);
    terminal.current.write(start + more.join("\r\n"), () => {
      fit.current();
      if (!follow) terminal.current.scrollToTop();
      if (goesOn) last().scrollIntoView({ block: "nearest" });
    });
  }, [id, lines]);
  return (
    <>
      <div className="screen" id="terminal" ref={place} />
      <Handle name="터미널 높이" pane="terminal" keep="log.height" />
    </>
  );
}
