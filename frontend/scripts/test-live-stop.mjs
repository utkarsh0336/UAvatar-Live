import assert from "node:assert/strict";
import { mkdtemp, rm } from "node:fs/promises";
import { tmpdir } from "node:os";
import { join } from "node:path";
import { fileURLToPath, pathToFileURL } from "node:url";
import { build } from "vite";

const temp = await mkdtemp(join(tmpdir(), "uavatar-stop-"));
try {
  await build({ configFile: false, logLevel: "silent", build: { outDir: temp, minify: false, lib: {
    entry: fileURLToPath(new URL("../src/session/voiceSession.ts", import.meta.url)),
    formats: ["es"], fileName: () => "voiceSession.mjs",
  } } });
  const { VoiceSession } = await import(pathToFileURL(join(temp, "voiceSession.mjs")));
  const session = new VoiceSession("ws://127.0.0.1:8787/ws");
  const stopped = [];
  const disconnected = [];
  const node = (id) => ({ stop: () => stopped.push(id), disconnect: () => disconnected.push(id) });
  session.state = "speaking";
  session.playTurn = 8;
  session.audioDoneTurns.add(8);
  session.ctx = { currentTime: 5 };
  session.sources = [{ turn: 7, node: node(7), startAt: 6 }, { turn: 8, node: node(8), startAt: 7 }];
  session.stopTurn(7);
  assert.deepEqual(stopped, [7]);
  assert.deepEqual(disconnected, [7]);
  assert.equal(session.state, "speaking");
  assert.equal(session.audioDoneTurns.has(8), true);
  assert.equal(session.sources[0].turn, 8);
  session.stopTurn(8);
  assert.equal(session.state, "listening");
  assert.equal(session.playTurn, null);
  assert.equal(session.audioDoneTurns.size, 0);
  assert.deepEqual(stopped, [7, 8]);
  const played = [];
  const pcm = new ArrayBuffer(14);
  new DataView(pcm).setUint32(0, 8, true);
  session.playAudio = () => played.push(true);
  session.onAudio(pcm);
  assert.deepEqual(played, [], "a cut turn cannot restart from queued audio");

  const ordered = new VoiceSession("ws://127.0.0.1:8787/ws", "live");
  ordered.onMessage({ type: "state", state: "speaking" });
  assert.equal(ordered.state, "thinking", "speaking may not start at the server's preparation event");
  const output = [];
  ordered.ctx = { currentTime: 5, destination: {}, createBuffer: () => ({ duration: 0.5, getChannelData: () => new Float32Array(3) }),
    createBufferSource: () => ({ start: () => output.push("heard"), connect() {}, disconnect() {} }) };
  ordered.playAudio(pcm);
  assert.deepEqual(output, ["heard"]);
  assert.equal(ordered.state, "speaking");
  ordered.onMessage({ type: "turn_audio_done", turn_id: 8 });
  ordered.onMessage({ type: "turn_audio_done", turn_id: 7 });
  ordered.sources[0].node.onended();
  assert.equal(ordered.state, "listening", "an unrelated completion cannot hide a drained reply");
  ordered.onAudio(pcm);
  assert.deepEqual(output, ["heard"], "late audio cannot restart a finished utterance");
  console.log("Live playback passed: delayed announce, correlated completion, isolated interrupt, no stale replay");
} finally {
  await rm(temp, { recursive: true, force: true });
}
