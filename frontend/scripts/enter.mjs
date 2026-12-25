// The way of a visitor from the first page to Nancy's microphone check, for the checks in this folder.
// The first page asks for no name and no code. Only a private server asks for its access code, in a window, when the call starts.
export async function toMicrophoneCheck(page, code = process.env.ACCESS_CODE ?? "") {
  await page.locator(".hm-header__right").getByRole("button", { name: "Start a call" }).click();
  await page.getByRole("heading", { name: /who would you like/i }).waitFor();
  await page.getByRole("button", { name: "Start a call with Nancy" }).click();
  const check = page.getByRole("heading", { name: "Check your microphone" });
  const field = page.getByLabel("Access code");
  await check.or(field).first().waitFor();
  if (await field.isVisible()) {
    await field.fill(code);
    await page.getByRole("button", { name: "Go on to the call" }).click();
    await check.waitFor();
  }
}
