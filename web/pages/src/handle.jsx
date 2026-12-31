// A handle that gives a part of the page more or less room: somebody drags it, or presses the arrow keys while it has the focus.
// It is the window splitter of the ARIA Authoring Practices, but Enter or a double click brings the first size back.
import { useEffect, useLayoutEffect, useRef, useState } from "react";

// No pane gets higher than the window without a row of buttons and the handle itself, or than it is on its own in a low window.
const [REST, LOW] = [96, 260]; // px
// What a handle changes. The pane above it has a height in pixels. The columns on its two sides share their width in percent,
// which fits in another window as well. The CSS has the size that they begin with.
const KINDS = {
  height: {
    orientation: "horizontal", axis: "clientY", less: "ArrowUp", more: "ArrowDown", step: 40, unit: "픽셀",
    part: (handle) => handle.previousElementSibling, read: (part) => part.offsetHeight, pixels: () => 1,
    property: "height", css: (size) => `min(${size}px, max(${LOW}px, 100svh - ${REST}px))`,
    least: 160, most: () => Math.max(LOW, innerHeight - REST), absurd: 5000,
  },
  share: {
    orientation: "vertical", axis: "clientX", less: "ArrowLeft", more: "ArrowRight", step: 2, unit: "퍼센트",
    part: (handle) => handle.parentElement, read: (part) => Number(getComputedStyle(part).getPropertyValue("--share")), pixels: (part) => part.clientWidth / 100,
    property: "--share", css: String,
    least: 30, most: () => 70, absurd: 70,
  },
};

// A size stays for the next visit if the browser keeps it. What is found there may be broken.
function recall(key, { least, absurd }) {
  try {
    const size = Number(localStorage.getItem(key));
    return size >= least && size <= absurd ? size : null;
  } catch { return null; }
}
function store(key, size) {
  try {
    if (size === null) localStorage.removeItem(key); else localStorage.setItem(key, size);
  } catch { /* the next visit begins with the first size */ }
}

// pane: the ID of the part whose size it tells. keep: the name of that size in the storage.
export function Handle({ kind = "height", name, pane, keep }) {
  const { orientation, axis, less, more, step, unit, part, read, pixels, property, css, least, most } = KINDS[kind], key = `robo-cleaner.${keep}`;
  const handle = useRef(null), drag = useRef(null);
  const [size, setSize] = useState(() => recall(key, KINDS[kind])); // null as long as nobody has chosen one
  const [now, setNow] = useState(least), [high, setHigh] = useState(most);
  const look = () => {
    setNow(read(part(handle.current)));
    setHigh(most());
  };
  useLayoutEffect(() => {
    part(handle.current).style.setProperty(property, size === null ? "" : css(size));
    store(key, size);
    look();
    // Whoever moves it down must not lose it below the window.
    if (kind === "height" && document.activeElement === handle.current) handle.current.scrollIntoView({ block: "nearest" });
  }, [size]);
  useEffect(() => { // the window changes the size as well, and so does what stands above
    const observer = new ResizeObserver(look);
    observer.observe(part(handle.current));
    addEventListener("resize", look);
    return () => { observer.disconnect(); removeEventListener("resize", look); };
  }, []);
  const change = (wish) => setSize(Math.round(10 * Math.min(Math.max(wish, least), most())) / 10);
  const events = {
    onPointerDown(event) {
      if (!event.isPrimary || event.button) return;
      handle.current.setPointerCapture(event.pointerId); // it may be faster than the handle
      drag.current = { id: event.pointerId, from: event[axis], last: event[axis], size: now };
    },
    onPointerMove({ pointerId, [axis]: at }) {
      const own = drag.current;
      if (pointerId !== own?.id || at === own.last) return; // a press alone chooses nothing
      own.last = at;
      change(own.size + (at - own.from) / pixels(part(handle.current)));
    },
    onLostPointerCapture() { drag.current = null; },
    onDoubleClick() { setSize(null); },
    onKeyDown(event) {
      const wish = { __proto__: null, [less]: now - step, [more]: now + step, Home: least, End: most(), Enter: null }[event.key];
      if (wish === undefined || event.ctrlKey || event.altKey || event.metaKey) return; // those keys belong to the browser
      event.preventDefault(); // the page stays where it is
      if (wish === null) setSize(null); else change(wish);
    },
  };
  return (
    <div
      className="handle" ref={handle} role="separator" tabIndex="0" aria-orientation={orientation} aria-label={name} aria-controls={pane}
      aria-valuenow={Math.round(now)} aria-valuemin={Math.round(Math.min(least, now))} aria-valuemax={Math.round(Math.max(high, now))} aria-valuetext={`${Math.round(now)}${unit}`}
      title="끌거나 방향키로 크기를 바꿉니다. 두 번 누르거나 Enter를 누르면 처음 크기로 돌아갑니다." {...events}
    />
  );
}
