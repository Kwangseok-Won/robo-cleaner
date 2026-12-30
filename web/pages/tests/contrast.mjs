// How well a text can be read on its background. WCAG asks for 4.5.
function parts(colour) {
  if (!/^rgba?\(/.test(colour)) throw new Error(`other numbers than those of rgb: ${colour}`);
  const [red, green, blue, opacity = 1] = colour.match(/[\d.]+/g).map(Number);
  return { rgb: [red, green, blue], opacity };
}
const light = (rgb) => rgb.map((value) => value / 255)
  .map((value) => (value <= 0.04045 ? value / 12.92 : ((value + 0.055) / 1.055) ** 2.4))
  .reduce((sum, value, i) => sum + value * [0.2126, 0.7152, 0.0722][i], 0);
export function contrast(front, back) {
  const [text, paper] = [front, back].map(parts);
  if (paper.opacity !== 1) throw new Error(`something shines through ${back}`);
  const seen = text.rgb.map((value, i) => value * text.opacity + paper.rgb[i] * (1 - text.opacity));
  const [low, high] = [light(seen), light(paper.rgb)].sort((a, b) => a - b);
  return (high + 0.05) / (low + 0.05);
}
