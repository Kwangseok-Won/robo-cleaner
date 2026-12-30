import { expect, test } from "@playwright/test";
import { namesOf } from "../src/commit_names.js";

test("a commit has seven signs, or as many as tell it from the others", () => {
  const whole = (id) => id.padEnd(40, "0");
  const name = namesOf(["0ff44ad", whole("0ff44ad"), "1234567a", "1234567b+", whole("1234567b")]);
  for (const code of ["0ff44ad", "0ff44ad+", whole("0ff44ad")]) expect(name(code)).toBe("0ff44ad");
  expect(["1234567a", "1234567b+", whole("1234567b"), "abcdef0"].map(name)).toEqual(["1234567a", "1234567b", "1234567b", "abcdef0"]);
  expect(name("0ff+44ad")).not.toBe("0ff44ad"); // only at the end it is the sign of a change
});
