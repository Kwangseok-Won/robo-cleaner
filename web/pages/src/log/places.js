// From a reason in the log to the lines of code that write it. plugins.js reads the code.
import reasons from "virtual:reasons";

// In the words of the code, {…} stands for what differs from episode to episode.
const PLACES = Object.entries(reasons).map(([words, places]) => {
  const fixed = words.split(/\{[^}]*\}/);
  return { places, length: fixed.join("").length, form: new RegExp(`^${fixed.map((part) => part.replace(/[\\^$.*+?()[\]{}|]/g, "\\$&")).join(".+")}$`, "s") };
}).sort((a, b) => b.length - a.length); // the one that says the most
export const placesOf = (reason) => PLACES.find(({ form }) => form.test(reason))?.places ?? [];
