// Two texts side by side: the diff editor of VS Code, to read only.
import "./korean.js"; // before the editor
import * as monaco from "monaco-editor/editor";
import EditorWorker from "monaco-editor/editor/editor.worker?worker";
import "monaco-editor/features/codicon/register";
import "monaco-editor/features/diffEditor/register";
import "monaco-editor/features/find/register";
import { useEffect, useRef } from "react";
import { isClosed } from "./versions.js";

self.MonacoEnvironment = { getWorker: () => new EditorWorker() }; // compares the texts

// Monaco has no TOML. This is enough for config/robo_cleaner.toml.
monaco.languages.register({ id: "toml" });
monaco.languages.setMonarchTokensProvider("toml", {
  tokenizer: {
    root: [
      [/#.*$/, "comment"],
      [/^\s*\[[^\]]*\]+/, "type"],
      [/^\s*[\w.-]+(?=\s*=)/, "variable"],
      [/"(?:[^"\\]|\\.)*"|'[^']*'/, "string"],
      [/\b(?:true|false)\b/, "keyword"],
      [/[-+]?\b\d[\d_]*(?:\.\d+)?(?:e[-+]?\d+)?/i, "number"],
    ],
  },
});
// The colours of src/settings_file.jsx
monaco.editor.defineTheme("robo", {
  base: "vs", inherit: true,
  rules: [
    { token: "comment", foreground: "4a6072" }, { token: "type", foreground: "162f44", fontStyle: "bold" },
    { token: "variable", foreground: "155cb3" }, { token: "string", foreground: "006a50" },
    { token: "keyword", foreground: "8a3b12" }, { token: "number", foreground: "8a3b12" },
  ],
  colors: {
    "editorLineNumber.foreground": "#4a6072", "focusBorder": "#4c93d8",
    // Both lie behind the text of a line that is gone. As dark as in VS Code they would hide it.
    "diffEditor.removedLineBackground": "#ff00001a", "diffEditor.removedTextBackground": "#ff00001a",
  },
});

// For a screen reader, which Monaco does not tell that nothing can be typed.
// Every update without the names would take them away.
const NAMES = { originalAriaLabel: "앞 설정, 읽기 전용", modifiedAriaLabel: "뒤 설정, 읽기 전용" };

export default function Diff({ before, after, fold, onFound, go }) {
  const place = useRef(null), diff = useRef(null), texts = useRef({});
  useEffect(() => {
    const box = place.current; // the last events come when React has already emptied the reference
    const editor = diff.current = monaco.editor.createDiffEditor(box, {
      ...NAMES, theme: "robo", readOnly: true, automaticLayout: true, wordWrap: "on",
      useInlineViewWhenSpaceIsLimited: false, renderOverviewRuler: false, scrollBeyondLastLine: false,
      ignoreTrimWhitespace: false, // Git does not ignore it either
      scrollbar: { alwaysConsumeMouseWheel: false }, // at its ends the page scrolls on
      fontFamily: "ui-monospace, Consolas, monospace", fontSize: 13,
    });
    editor.onDidUpdateDiff(() => onFound({ ...texts.current, changes: editor.getLineChanges() }));
    // As high as the text. The other side has the same height, and compare.css has the limit.
    const side = editor.getModifiedEditor();
    side.onDidContentSizeChange(() => { box.style.height = `${side.getContentHeight() + 2}px`; });
    go.current = (way) => {
      editor.goToDiff(way);
      box.scrollIntoView({ block: "nearest" }); // a low window may show only a part of the editor
    };
    return () => { editor.dispose(); diff.current = null; };
  }, []);
  useEffect(() => {
    // Monaco would call the empty row behind the last end of a line a line that the other side does not have.
    const [original, modified] = [before, after].map((text) => monaco.editor.createModel(isClosed(text) ? text : `${text}\n`, "toml"));
    texts.current = { before, after };
    diff.current.setModel({ original, modified });
    return () => {
      diff.current?.setModel(null);
      original.dispose();
      modified.dispose();
    };
  }, [before, after]);
  useEffect(() => {
    diff.current.updateOptions({ ...NAMES, hideUnchangedRegions: { enabled: fold, contextLineCount: 3, minimumLineCount: 3 } });
  }, [fold]);
  return <div className="diff" ref={place} />;
}
