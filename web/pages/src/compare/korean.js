// The Korean words of Monaco Editor. They must be there before the editor starts.
import "monaco-editor/nls/lang/ko";

// It says 선 for the lines of a text, but that is a line that somebody draws.
const words = globalThis._VSCODE_NLS_MESSAGES;
words.forEach((text, i) => { if (text === "숨겨진 선 {0}개") words[i] = "같은 줄 {0}개를 접음"; });
