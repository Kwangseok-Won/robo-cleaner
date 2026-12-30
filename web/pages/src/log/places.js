// From a reason in the log to the lines of code that write it. plugins.js reads the code.
import reasons from "virtual:reasons";

const { commit, found } = reasons;
// A link shows the code of the commit whose lines were counted. Code that only this computer has gets none.
const placeOf = ({ name, shared }) => ({ name, link: shared && `https://github.com/Kwangseok-Won/robo-cleaner/blob/${commit}/${name.replace(":", "#L")}` });
// In the words of the code, {…} stands for what differs from episode to episode.
const PLACES = Object.entries(found).map(([words, places]) => {
  const fixed = words.split(/\{[^}]*\}/);
  return { places: places.map(placeOf), length: fixed.join("").length, form: new RegExp(`^${fixed.map((part) => part.replace(/[\\^$.*+?()[\]{}|]/g, "\\$&")).join(".+")}$`, "s") };
}).sort((a, b) => b.length - a.length); // the one that says the most
export const placesOf = (reason) => PLACES.find(({ form }) => form.test(reason))?.places ?? [];
