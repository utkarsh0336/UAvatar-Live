/** The education module is a program of its own (school/, frontend/school.html). On this PC `npm run show` opens it here: the same address as START in school/show.py. */
export const SHOW = "http://127.0.0.1:5290/school.html";

/**
 * Where "Sign In for Education Module" leads. `set` is VITE_EDUCATION_URL of the build: the address of the module once it is online.
 * Without it only the website of this PC has the button, because nobody else can reach the module here. "" means: no button.
 */
export const educationAddress = (set: string | undefined, host: string): string =>
  /^https?:\/\/[^\s/]+/.test(set ?? "") ? set! : ["127.0.0.1", "localhost", "[::1]"].includes(host) ? SHOW : "";
