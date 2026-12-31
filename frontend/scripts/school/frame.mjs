/** The frame around every page (src/school/kit/Frame.tsx) for the checks of the modules: one place that knows where the person's panel and the menu are. */
export const MENU = ".sf-side nav a", INSIDE = ".sf-app", OUTSIDE = ".si, .ks-app--plain";

/** Opens the panel of the person at the top: my account, accessibility, languages, sign out. */
export async function openMe(page) {
  if (await page.locator(".sf-drop--me").isHidden()) await page.locator(".sf-tool--me").click();
}
/** The button "Accessibility" (module 8): in the panel of the person, for a visitor in the header. */
export async function helpButton(page) {
  await page.locator(".sf-tool--me, .ks-header .ac-button, .si .ac-button").first().waitFor(); // after a reload the page is not there at once
  if (await page.locator(".sf-tool--me").count()) await openMe(page);
  return page.locator(".sf-drop--me .ac-button, .ks-header .ac-button, .si .ac-button").first();
}
export async function signOut(page, name = /Sign out/) {
  const button = page.locator(".sf-drop--me").getByRole("button", { name });
  for (let i = 0; i < 4; i++) { // the panel may just be closing by itself, after a dialog of it
    await openMe(page);
    if (await button.click({ timeout: 3000 }).then(() => true, () => false)) return;
  }
  throw new Error("the button to sign out cannot be pressed");
}
/** Goes to a page by its address, as a link does. */
export const goTo = (page, path) => page.evaluate((p) => { location.hash = p; }, path);
