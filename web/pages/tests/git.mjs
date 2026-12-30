// What Git tells about the repository, whatever the settings of this computer say.
import { execFileSync } from "node:child_process";

export const root = new URL("../../../", import.meta.url);
export const git = (...words) => execFileSync("git", words, { cwd: root, encoding: "utf8" });
const PLAIN = ["-U0", "--inter-hunk-context=0", "--diff-algorithm=myers", "--indent-heuristic", "--no-ext-diff", "--no-color"];
export const diff = (before, after, file) => git("diff", ...PLAIN, before, after, "--", file);
