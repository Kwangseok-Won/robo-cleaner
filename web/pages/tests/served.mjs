// The built pages keep the settings in a file of their own: { texts, at, now, history }, see plugins.js.
// A test changes that value, as if the pages had been built in another clone.
export async function serve(page, change) {
  await page.unrouteAll();
  await page.route("**/settings_data-*.js", async (route) => {
    const answer = await route.fetch();
    const [[name, value]] = Object.entries(await import(`data:text/javascript,${encodeURIComponent(await answer.text())}`));
    await route.fulfill({ response: answer, body: `const value = ${JSON.stringify(change(value))};\nexport { value as ${name} };` });
  });
}
