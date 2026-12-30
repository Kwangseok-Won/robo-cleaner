import { expect, test } from "@playwright/test";
import { contrast } from "./contrast.mjs";

test("a text that lets its background through is harder to read", () => {
  const [black, white] = ["rgb(0, 0, 0)", "rgb(255, 255, 255)"];
  expect(contrast(black, white)).toBeCloseTo(21, 5);
  expect(contrast(white, black)).toBeCloseTo(21, 5);
  expect(contrast("rgba(0, 0, 0, 0.2)", white)).toBeCloseTo(1.61, 2); // as rgb(204, 204, 204)
  // Nobody knows what is behind the background, and other ways to write a colour have other numbers.
  for (const pair of [[black, "rgba(255, 255, 255, 0.9)"], ["color(srgb 0.8 0.8 0.8)", white]]) expect(() => contrast(...pair)).toThrow();
});
