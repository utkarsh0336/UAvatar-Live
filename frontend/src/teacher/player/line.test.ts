/** When the page calls the line to the service lost: after three seconds without a word, and never while the service sends. */
import assert from "node:assert/strict";
import { test } from "node:test";
import { Asking } from "./asking.ts";
import { Calling } from "./calling.ts";
import { Live } from "./live.ts";
import { Microphone } from "./microphone.ts";
import { Room } from "./room.ts";

class Socket {
  static readonly OPEN = 1;
  static last: Socket;
  readyState = 1;
  binaryType = "";
  sent: string[] = [];
  onopen = () => undefined;
  onmessage: (e: { data: unknown }) => void = () => undefined;
  onclose = () => undefined;
  constructor() {
    Socket.last = this;
  }
  send(d: unknown) {
    if (typeof d === "string") this.sent.push(d);
  }
  close() {
    this.readyState = 3;
  }
}
Object.assign(globalThis, { window: globalThis, WebSocket: Socket });
Microphone.prototype.open = async () => true;
Microphone.prototype.close = async () => undefined;
Room.prototype.start = Room.prototype.stop = () => undefined;

test("pictures of his face in front of the answer to a ping: the line is there, and the talk goes on", async (t) => {
  t.mock.timers.enable({ apis: ["setInterval", "setTimeout", "Date"] });
  const asking = new Asking(() => live, () => ({ step: "s1", part: 0, stroke: 0 }), () => undefined), live = new Live("ws://here", "lesson", () => undefined);
  const calling = new Calling(() => live, asking, () => false, () => false, () => undefined);
  Object.assign(live, { calling, asking, face: { take: () => undefined } });
  Socket.last.onopen();
  await calling.start();
  assert.ok(calling.open);
  const face = { type: "face", sound: "s1", at: 0, lesson: null, seconds: 0.04, expression: "neutral" };
  for (let i = 0; i < 50; i++) { // five seconds of pictures, and the answer to the first ping waits behind them
    t.mock.timers.tick(100);
    Socket.last.onmessage({ data: JSON.stringify(face) });
    Socket.last.onmessage({ data: new ArrayBuffer(8) });
  }
  assert.deepEqual([calling.open, calling.problem], [true, ""], "a line that brings his face is not down");
  assert.equal(Socket.last.sent.filter((m) => m.includes('"ping"')).length, 5);
  t.mock.timers.tick(3000);
  assert.ok(calling.open);
  t.mock.timers.tick(1000);
  assert.deepEqual([calling.open, calling.problem], [false, "line"], "nothing at all for three seconds: also a proxy that holds the socket cannot hide it");
});
