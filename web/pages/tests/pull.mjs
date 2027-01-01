// Takes a handle in its middle and pulls it to one place after another, as a hand with a mouse does. Every place is told by
// the way from there, to the right and down, and by what is to be true as long as the hand stays there.
export async function pull(page, handle, ...places) {
  const { x, y, width, height } = await handle.boundingBox(), [left, top] = [x + width / 2, y + height / 2];
  await page.mouse.move(left, top);
  await page.mouse.down();
  for (const [right, down, check] of places) {
    await page.mouse.move(left + right, top + down, { steps: 5 });
    await check?.();
  }
  await page.mouse.up();
}
