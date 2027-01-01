// A handle that gives a part of the page more or less room: somebody drags it, or presses the arrow keys while it has the focus.
// It is the window splitter of the ARIA Authoring Practices, but Enter or a double click brings the first size back.
import { useEffect, useLayoutEffect, useRef, useState } from "react";
import { flushSync } from "react-dom";

// No pane gets higher than the window without a row of buttons and the handle itself, or than it is on its own in a low window.
const LIMIT = "max(260px, 100svh - 96px)";
// What a handle changes. The pane above it has a height in pixels. The columns on its two sides share their width in percent,
// which fits in another window as well. The CSS has the size that they begin with.
const KINDS = {
  height: {
    orientation: "horizontal", axis: "clientY", side: "top", less: "ArrowUp", more: "ArrowDown", step: 40, unit: "픽셀",
    part: (handle) => handle.previousElementSibling, read: (part) => part.offsetHeight, pixels: () => 1,
    property: "height", css: (size) => `min(${size}px, ${LIMIT})`,
    // Let the browser measure the same limit on the handle. With its address bar away innerHeight can be larger than 100svh.
    maxHeight: LIMIT, least: 160, most: (handle) => parseFloat(getComputedStyle(handle).maxHeight), absurd: 5000,
  },
  share: {
    orientation: "vertical", axis: "clientX", side: "left", less: "ArrowLeft", more: "ArrowRight", step: 2, unit: "퍼센트",
    part: (handle) => handle.parentElement, read: (part) => Number(getComputedStyle(part).getPropertyValue("--share")), pixels: (part) => part.clientWidth / 100,
    property: "--share", css: String,
    least: 30, most: () => 70, absurd: 70,
  },
};

// A size stays as long as the page is open, and for the next visit if the browser keeps it. What is found there may be broken.
const fallback = new Map();
function recall(key, { least, absurd }) {
  if (fallback.has(key)) return fallback.get(key);
  try {
    const size = Number(localStorage.getItem(key));
    return size >= least && size <= absurd ? size : null;
  } catch { return null; }
}
function store(key, size) {
  try {
    if (size === null) localStorage.removeItem(key); else localStorage.setItem(key, size);
    fallback.delete(key);
  } catch { fallback.set(key, size); }
}

// pane: the ID of the part whose size it tells. keep: the name of that size in the storage.
export function Handle({ kind = "height", name, pane, keep }) {
  const { orientation, axis, side, less, more, step, unit, part, read, pixels, property, css, maxHeight, least, most } = KINDS[kind], key = `robo-cleaner.${keep}`;
  const handle = useRef(null), drag = useRef({}); // id: the pointer that holds it now
  const [size, setSize] = useState(() => recall(key, KINDS[kind])); // null as long as nobody has chosen one
  const [now, setNow] = useState(least), [high, setHigh] = useState(least);
  const look = () => {
    setNow(read(part(handle.current)));
    setHigh(most(handle.current));
  };
  const inSight = () => { if (kind === "height") handle.current?.scrollIntoView({ block: "nearest" }); };
  useLayoutEffect(() => {
    part(handle.current).style.setProperty(property, size === null ? "" : css(size));
    look();
    // Whoever moves it down with the keys must not lose it below the window.
    if (drag.current.id === undefined && document.activeElement === handle.current) inSight();
  }, [size]);
  const change = (wish) => { // only a person's choice may replace the size from another tab
    const next = wish === null ? null : Math.round(10 * Math.min(Math.max(wish, least), most(handle.current))) / 10;
    store(key, next);
    setSize(next);
  };
  // The size that brings the handle to a place in the window, wherever the page has gone in the meantime.
  const sizeAt = (at) => (at - part(handle.current).getBoundingClientRect()[side]) / pixels(part(handle.current));
  const pull = () => {
    const own = drag.current;
    // The page would slide down as soon as it got shorter at its end. So that has to wait until the hand lets go.
    document.body.style.minHeight = `${document.body.offsetHeight}px`;
    change(sizeAt(own.at) + own.off);
  };
  // No hand gets below a window that fills the screen. At its lower edge the page moves on, as for somebody who marks a text.
  const goOn = () => {
    const { from, at } = drag.current, edge = innerHeight - 4;
    if (at <= Math.max(from, edge) || handle.current.getBoundingClientRect().bottom <= edge) return;
    scrollBy(0, 4);
    flushSync(pull); // in the same picture, or the handle would tremble
  };
  const letGo = () => {
    clearInterval(drag.current.timer);
    drag.current.id = undefined;
    document.body.style.minHeight = "";
  };
  useEffect(() => { // the window changes the size as well, and so does what stands above
    const observer = new ResizeObserver(look);
    observer.observe(part(handle.current));
    addEventListener("resize", look);
    return () => { observer.disconnect(); removeEventListener("resize", look); letGo(); };
  }, []);
  const events = {
    onPointerDown({ isPrimary, button, pointerId, [axis]: at }) {
      if (!isPrimary || button) return;
      letGo(); // of the mouse, if a finger takes it as well
      handle.current.setPointerCapture(pointerId); // it may be faster than the handle
      drag.current = { id: pointerId, from: at, at, off: read(part(handle.current)) - sizeAt(at), timer: kind === "height" && setInterval(goOn, 16) };
    },
    onPointerMove({ pointerId, [axis]: at }) {
      const own = drag.current;
      if (pointerId !== own.id || at === own.at) return; // a press alone chooses nothing
      own.at = at;
      own.pulled ||= Math.abs(at - own.from) > 4; // and not only trembled
      pull();
    },
    onLostPointerCapture({ pointerId }) {
      if (pointerId !== drag.current.id) return;
      letGo();
      if (drag.current.pulled) inSight();
    },
    onDragStart(event) { event.preventDefault(); }, // the browser would take what is marked on the page along
    onDoubleClick() { if (!drag.current.pulled) change(null); }, // a click may come right before a pull
    onKeyDown(event) {
      // A key can arrive before the resize observer. Read the pane now and let change clamp End to its current limit.
      const here = read(part(handle.current));
      const wish = { __proto__: null, [less]: here - step, [more]: here + step, Home: least, End: Infinity, Enter: null }[event.key];
      if (wish === undefined || event.ctrlKey || event.altKey || event.metaKey) return; // those keys belong to the browser
      event.preventDefault(); // the page stays where it is
      change(wish);
    },
  };
  return (
    <div
      className="handle" ref={handle} style={{ maxHeight }} role="separator" tabIndex="0" aria-orientation={orientation} aria-label={name} aria-controls={pane}
      aria-valuenow={Math.round(now)} aria-valuemin={Math.round(Math.min(least, now))} aria-valuemax={Math.round(Math.max(high, now))} aria-valuetext={`${Math.round(now)}${unit}`}
      title="끌거나 방향키로 크기를 바꿉니다. 두 번 누르거나 Enter를 누르면 처음 크기로 돌아갑니다." {...events}
    />
  );
}
