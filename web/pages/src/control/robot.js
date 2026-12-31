// The connection to scripts/web_control.py. That program decides and moves the robot. This page only asks.
import { useEffect, useRef, useState } from "react";
import { reasonOf } from "./words.js";

const HERE = 500; // ms at least from one sign of life to the next. The robot stops when it has heard of none for 3 s.
const QUIET = 4000; // ms. The program tells something once a second, so after that it does not run any more.
const AGAIN = 1000; // ms until the page looks for the program once more
const ANSWER = 3000; // ms for the program to answer a command

// view: the newest that the program has told, or nothing without a connection.
export function useRobot() {
  const [view, setView] = useState(null), newest = useRef(null);
  const ask = async (command) => {
    // Whatever the page knows of the stops until now goes along. What was sent before a stop does nothing after it.
    const { page, stops } = newest.current ?? {};
    let answer;
    try {
      answer = await fetch("./robot/command", {
        method: "POST", headers: { "content-type": "application/json" }, body: JSON.stringify({ page, stops, ...command }), keepalive: true,
        signal: AbortSignal.timeout(ANSWER),
      });
    } catch ({ name }) {
      if (name !== "TimeoutError") return { ok: false, words: "개발 서버에 닿지 않았습니다." };
      // The program may only be slow, and begin to move when nobody expects it any more.
      const late = ["start", "go on"].includes(command.do);
      if (late) ask({ do: "stop" });
      return { ok: false, words: `로봇 프로그램이 제때 답하지 않았습니다.${late ? " 늦게 움직이지 않도록 멈춤을 보냈습니다." : ""}` };
    }
    const told = await answer.json().catch(() => ({}));
    if (!answer.ok) return { ok: false, words: told.words ? `${reasonOf(told.words)}.` : "로봇 프로그램에 닿지 않았습니다." };
    if (page && newest.current?.page === page) newest.current.stops = Math.max(newest.current.stops, told.stops ?? 0);
    return { ok: true };
  };
  useEffect(() => {
    let stream, later, heard = 0, told = 0;
    const connect = () => {
      stream = new EventSource("./robot/state");
      stream.onmessage = ({ data }) => {
        const next = JSON.parse(data), before = newest.current;
        // The answer to a stop may have come before this, although it is newer.
        if (before?.page === next.page) next.stops = Math.max(next.stops, before.stops);
        newest.current = next;
        setView(next);
        // A sign of life answers the program and waits for no timer. A browser runs those of a hidden page once a minute.
        heard = performance.now();
        if (heard - told < HERE) return;
        told = heard;
        ask({ do: "here" });
      };
      stream.onerror = lose;
    };
    const leave = () => {
      stream.close();
      clearTimeout(later);
      newest.current = null;
      setView(null);
    };
    // The program has ended, or nobody has started it. A new connection is another page for it, so it takes nothing
    // over from this one: whoever wants to move the robot presses again.
    const lose = () => { leave(); later = setTimeout(connect, AGAIN); };
    connect();
    const watch = setInterval(() => { if (newest.current && performance.now() - heard > QUIET) lose(); }, AGAIN);
    // A browser may keep a page that somebody has left, for the way back. Its connection must not stay as well.
    const back = ({ persisted }) => { if (persisted) connect(); };
    addEventListener("pagehide", leave);
    addEventListener("pageshow", back);
    return () => {
      removeEventListener("pagehide", leave);
      removeEventListener("pageshow", back);
      clearInterval(watch);
      leave();
    };
  }, []);
  return { view, ask };
}

// The stop button and Esc. They work as soon as they are pressed. While a list or a menu of the browser is open, that
// one takes the beginning of the press to close itself, and the page only gets the end. Then the end stops the robot.
export function useStop(stop) {
  const pressed = useRef(false);
  useEffect(() => {
    let held = false;
    const listeners = {
      keydown: ({ key, repeat }) => { if (key === "Escape" && !repeat) { held = true; stop(); } },
      keyup: ({ key }) => { if (key === "Escape") { if (!held) stop(); held = false; } },
      blur: () => { held = pressed.current = false; },
      pointerup: () => { pressed.current = false; }, // behind the button
    };
    for (const [name, act] of Object.entries(listeners)) addEventListener(name, act);
    return () => { for (const [name, act] of Object.entries(listeners)) removeEventListener(name, act); };
  }, []);
  return {
    onPointerDown: () => { pressed.current = true; stop(); },
    onPointerUp: () => { if (!pressed.current) stop(); },
    onClick: ({ detail }) => { if (!detail) stop(); }, // of a keyboard or a screen reader
  };
}

const PRESS = 100; // ms. The arm turns for 0.3 s after it has heard that a button is held.

// The button that is held. Only one joint turns at a time. Every press has a number, and the robot forgets none that
// is over: what comes late from an earlier press turns nothing. It also belongs to one connection, and to the time
// before the next stop. When either is over, the joint stays until somebody presses again.
export function useHold(ask, tell) {
  const held = useRef(null), count = useRef(0);
  const letGo = () => {
    const { press, timer } = held.current ?? {};
    held.current = null;
    clearInterval(timer);
    if (press) ask({ do: "let go", press });
  };
  const hold = async (words, asked) => { // asked: what to turn, and the page and the stops that were known then
    letGo();
    const press = ++count.current, again = { do: "press", press, ...asked }, still = () => held.current?.press === press;
    held.current = { press, timer: setInterval(async () => { if (!(await ask(again)).ok && still()) letGo(); }, PRESS) };
    if (!(await tell(words, again)).ok && still()) letGo();
  };
  // The finger may be let go anywhere, and a page that nobody sees must not turn a joint. A menu that opens, or a second
  // button of the mouse, keeps the end of a press from the page. So whatever else is pressed ends it too. That comes
  // before a button hears of its own press, and begins a new one.
  useEffect(() => {
    const ends = ["pointerup", "pointercancel", "blur", "keyup"];
    const starts = { pointerdown: letGo, keydown: ({ repeat }) => { if (!repeat) letGo(); }, mousedown: ({ button }) => { if (button) letGo(); } };
    const hidden = () => { if (document.hidden) letGo(); };
    for (const name of ends) addEventListener(name, letGo);
    for (const [name, act] of Object.entries(starts)) addEventListener(name, act, true);
    document.addEventListener("visibilitychange", hidden);
    return () => {
      for (const name of ends) removeEventListener(name, letGo);
      for (const [name, act] of Object.entries(starts)) removeEventListener(name, act, true);
      document.removeEventListener("visibilitychange", hidden);
      letGo();
    };
  }, []);
  return hold;
}
