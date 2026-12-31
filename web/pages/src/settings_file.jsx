// The settings file, to read only: CodeMirror with line numbers, colours and a search.
import { HighlightStyle, StreamLanguage, syntaxHighlighting } from "@codemirror/language";
import { toml } from "@codemirror/legacy-modes/mode/toml";
import { openSearchPanel, search, searchKeymap } from "@codemirror/search";
import { EditorState } from "@codemirror/state";
import { Decoration, EditorView, keymap, lineNumbers } from "@codemirror/view";
import { tags } from "@lezer/highlight";
import { useEffect, useMemo, useRef, useState } from "react";
import { Handle } from "./handle.jsx";

const colours = HighlightStyle.define([
  { tag: tags.comment, color: "#4a6072" },
  { tag: [tags.propertyName, tags.definition(tags.variableName)], color: "#155cb3" },
  { tag: [tags.number, tags.atom, tags.bool], color: "#8a3b12" },
  { tag: tags.string, color: "#006a50" },
  { tag: tags.bracket, color: "#162f44" },
]);
const words = {
  Find: "찾을 말", next: "다음", previous: "이전", all: "모두", "match case": "대소문자 구분",
  regexp: "정규식", "by word": "단어 단위", close: "닫기", "current match": "지금 찾은 곳",
  "on line": "줄", "Control character": "제어 문자",
  "Go to line": "줄 번호", go: "이동",
};
const fixed = [
  EditorState.readOnly.of(true),
  // Without this a phone would open its keyboard. The focus still gets here, for the search.
  EditorView.editable.of(false),
  EditorView.contentAttributes.of({ tabindex: "0", "aria-label": "설정 파일 내용", "aria-readonly": "true" }),
  EditorView.lineWrapping,
  EditorState.phrases.of(words),
  lineNumbers(),
  StreamLanguage.define(toml),
  syntaxHighlighting(colours),
  // CodeMirror would scroll the whole page to a line. Only the search may do that.
  EditorView.scrollHandler.of((view, { head }, { y, yMargin }) => {
    if (y === "nearest") return false;
    const { scrollDOM } = view, { node } = view.domAtPos(head);
    const [line, box] = [(node.closest ? node : node.parentElement).closest(".cm-line"), scrollDOM].map((one) => one.getBoundingClientRect());
    scrollDOM.scrollTop += y === "start" ? line.top - box.top - yMargin : (line.top + line.bottom - box.top - box.bottom) / 2;
    return true;
  }),
  search({ top: true }),
  keymap.of(searchKeymap),
];
const mark = Decoration.line({ class: "changed" });

// The numbers of the lines that the older text does not have, by the longest common part.
// Like for Git, a line has its end, and nothing behind the last end is a line.
export function changedLines(older, text) {
  const [a, b] = [older, text].map((all) => all.match(/[^\n]*\n|[^\n]+$/g) ?? []);
  const best = Array.from({ length: a.length + 1 }, () => new Uint16Array(b.length + 1));
  for (let i = a.length - 1; i >= 0; i--) {
    for (let j = b.length - 1; j >= 0; j--) {
      best[i][j] = a[i] === b[j] ? best[i + 1][j + 1] + 1 : Math.max(best[i + 1][j], best[i][j + 1]);
    }
  }
  const found = [];
  for (let i = 0, j = 0; j < b.length;) {
    if (i < a.length && a[i] === b[j]) { i++; j++; }
    else if (i < a.length && best[i + 1][j] >= best[i][j + 1]) i++;
    else found.push(++j);
  }
  return found;
}

export function Settings({ text, changed, children }) {
  const place = useRef(null), view = useRef(null);
  const [section, setSection] = useState("");
  const sections = useMemo(() => text.split("\n").flatMap((line, i) => {
    const name = line.match(/^\[([\w.]+)\]/)?.[1];
    return name ? [[name, i + 1]] : [];
  }), [text]);

  useEffect(() => {
    view.current = new EditorView({ parent: place.current });
    return () => view.current.destroy();
  }, []);
  const go = (line, y = "start") => {
    const at = view.current.state.doc.line(line).from;
    view.current.dispatch({ effects: EditorView.scrollIntoView(at, { y, yMargin: 4 }) });
  };
  useEffect(() => {
    const doc = EditorState.create({ doc: text }).doc;
    const marks = Decoration.set(changed.map((line) => mark.range(doc.line(line).from)));
    view.current.setState(EditorState.create({ doc, extensions: [...fixed, EditorView.decorations.of(marks)] }));
    if (changed.length) go(changed[0], "center");
    setSection("");
  }, [text, changed]);

  return (
    <>
      <div className="tools">
        <label>
          절 <select value={section} onChange={(event) => { setSection(event.target.value); go(Number(event.target.value)); }}>
            <option value="" disabled>골라서 이동</option>
            {sections.map(([name, line]) => <option key={name} value={line}>{name}</option>)}
          </select>
        </label>
        <button type="button" onClick={() => openSearchPanel(view.current)}>찾기</button>
        {children}
      </div>
      <div className="settings" id="settings" ref={place} />
      <Handle name="설정 파일 높이" pane="settings" keep="settings.height" />
    </>
  );
}
