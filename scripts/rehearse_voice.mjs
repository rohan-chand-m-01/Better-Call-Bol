import assert from "node:assert/strict";
import { readFile } from "node:fs/promises";
import { setTimeout as pause } from "node:timers/promises";
import { chromium } from "../frontend/node_modules/@playwright/test/index.mjs";

const root = "http://127.0.0.1:8000";
const selection = process.argv[2];
if (!["keep", "delay"].includes(selection) || !process.argv.includes("--live")) {
  throw new Error("Usage: node scripts/rehearse_voice.mjs keep|delay --live");
}
process.loadEnvFile(".env");
const toolBase = process.env.PUBLIC_TOOL_BASE_URL;
if (!toolBase?.startsWith("https://")) throw new Error("Configure PUBLIC_TOOL_BASE_URL first.");
const probe = (path, options = {}) => fetch(toolBase + path, {
  ...options, signal: AbortSignal.timeout(15000), cache: "no-store",
});
const health = await probe("/healthz");
if (!health.ok || (await health.json()).status !== "ok" ||
    (await probe("/api/case")).status !== 404 ||
    (await probe("/tools/save_fact", { method: "POST", body: "{}" })).status !== 401) {
  throw new Error("Tool tunnel preflight failed. Restore the tunnel and update Bolna tool URLs before calling.");
}
const audio = {};
for (const key of ["options", "omit", "yesOmit", "cancel"]) {
  audio[key] = (await readFile(new URL(`../.local/voice-phrases/${key}.wav`, import.meta.url))).toString("base64");
}
const browser = await chromium.launch({
  channel: "chrome",
  headless: true,
  args: ["--autoplay-policy=no-user-gesture-required", "--use-fake-device-for-media-stream", "--use-fake-ui-for-media-stream"],
});
let page;
let context;
let last;
try {
  context = await browser.newContext({ permissions: ["microphone"], viewport: { width: 1440, height: 900 } });
  await context.addInitScript(({ samples, appOrigin }) => {
    if (location.origin !== appOrigin) return;
    const originalMedia = navigator.mediaDevices.getUserMedia.bind(navigator.mediaDevices);
    let clipContext;
    let sink;
    const peers = [];
    const peerConstructor = window.RTCPeerConnection;
    window.RTCPeerConnection = class extends peerConstructor {
      constructor(...args) {
        super(...args);
        peers.push(this);
      }
    };
    const initialize = () => {
      if (!clipContext) {
        clipContext = new AudioContext();
        sink = clipContext.createMediaStreamDestination();
      }
    };
    navigator.mediaDevices.getUserMedia = async (constraints) => {
      if (!constraints.audio || constraints.video) return originalMedia(constraints);
      initialize();
      await clipContext.resume();
      return new MediaStream([sink.stream.getAudioTracks()[0].clone()]);
    };
    window.playRehearsalPhrase = async (name) => {
      initialize();
      await clipContext.resume();
      const bytes = Uint8Array.from(atob(samples[name]), (x) => x.charCodeAt(0));
      const buffer = await clipContext.decodeAudioData(bytes.buffer);
      const source = clipContext.createBufferSource();
      source.buffer = buffer;
      source.connect(sink);
      return new Promise((resolve) => {
        source.onended = resolve;
        source.start();
      });
    };
    window.rehearsalAudioStats = async () => {
      let inBytes = 0, outBytes = 0, active = 0, inputEnergy = 0, remoteEnergy = 0;
      for (const peer of peers) {
        if (peer.connectionState === "connected") active++;
        const stats = await peer.getStats();
        for (const row of stats.values()) {
          if (row.kind === "audio" && row.type === "inbound-rtp") inBytes += row.bytesReceived ?? 0;
          if (row.kind === "audio" && row.type === "outbound-rtp") outBytes += row.bytesSent ?? 0;
          if (row.kind === "audio" && row.type === "media-source") inputEnergy += row.totalAudioEnergy ?? 0;
          if (row.kind === "audio" && row.type === "inbound-rtp") remoteEnergy += row.totalAudioEnergy ?? 0;
        }
      }
      return { inBytes, outBytes, active, inputEnergy, remoteEnergy };
    };
  }, { samples: audio, appOrigin: root });
  const login = await context.request.post(root + "/api/operator/login", {
    data: { token: process.env.PRESENTER_TOKEN },
  });
  assert.equal(login.status(), 200, "Presenter authentication");
  page = await context.newPage();
  page.on("response", (response) => {
    if (/\/api\/bolna\/session\//.test(response.url())) console.log("SDK session route", response.status());
  });
  const caseState = async () => {
    last = await (await context.request.get(root + "/api/case")).json();
    return last;
  };
  const waitState = async (name, test, timeout = 21000) => {
    const end = Date.now() + timeout;
    while (Date.now() < end) {
      const value = await caseState();
      if (test(value)) {
        console.log("Observed", name);
        return value;
      }
      await pause(650);
    }
    throw new Error("Did not observe " + name);
  };
  const named = (name) => page.getByRole("button", { name, exact: true });
  const start = async (role) => {
    await named(`Speak as ${role}`).click({ timeout: 12000 });
    await page.getByText("Live voice", { exact: true }).first().waitFor({ timeout: 35000 });
    const started = Date.now();
    let current;
    while (Date.now() - started < 6500) {
      current = await page.evaluate(() => window.rehearsalAudioStats());
      if (current.inBytes > 1000 && current.active > 0) break;
      await pause(300);
    }
    console.log("WebRTC connected", role, current);
    assert.ok(current?.active > 0, "Real provider WebRTC connection");
    await pause(1600);
  };
  const say = async (key) => {
    console.log("Speaking synthetic phrase", key);
    await page.evaluate((phrase) => window.playRehearsalPhrase(phrase), key);
    console.log("Post-phrase RTP", await page.evaluate(() => window.rehearsalAudioStats()));
  };
  const voiceEvent = (state, kind) => state.timeline.some((event) => event.kind === kind && event.source === "voice");
  await page.goto(root);
  await named("Reset demo").click({ timeout: 12000 });
  await waitState("fresh BOL-104 run", s => s.demo_time === "12:45 PM" && s.facts.length === 0 && !s.receipt);
  await named("Load customer brief").click();
  await named("Confirm 1:00 PM deadline").click();
  await page.getByRole("button", { name: "Load partner facts" }).click();
  await waitState("guided quote inputs", s => s.partial_eta === "12:56 PM" && s.full_eta === "1:16 PM");
  await page.getByText("Role sessions and edge cases", { exact: true }).click();
  await start("customer");
  const quoted = s => s.offers.length >= 1 && voiceEvent(s, "offer_readback");
  for (let attempt = 0; attempt < 3; attempt++) {
    await say("options");
    try {
      await waitState("first spoken quote", quoted, 12000);
      break;
    } catch (error) {
      if (attempt === 2) throw error;
      await pause(4000);
    }
  }
  await pause(7000);
  if (selection === "delay") {
    await named("Add 10 min").click();
    await waitState("12:56 PM quote retired at 1:07 PM estimate", s =>
      s.partial_eta === "1:07 PM" && s.offers[0]?.reason === "ETA_CROSSED_CUTOFF" && s.refund_count === 0);
  }
  await say("omit");
  if (selection === "delay") {
    const rejected = await waitState("stale voice approval rejected and revised quote read back", s =>
      voiceEvent(s, "approval_rejected") && s.offers.length === 2 &&
      s.timeline.some(e => e.source === "voice" && e.kind === "offer_readback" && e.details.number === 2));
    assert.equal(rejected.refund_count, 0);
    assert.equal(rejected.receipt, null);
    await page.screenshot({ path: ".local/voice-stale-approval.png", fullPage: true });
    await pause(6500);
    await say("cancel");
  }
  const target = selection === "delay" ? 48000 : 18000;
  let final;
  try {
    final = await waitState("one committed voice receipt", s => voiceEvent(s, "receipt") &&
      s.receipt?.refund_paise === target && s.refund_count === 1, 13500);
  } catch {
    if (last?.receipt) throw new Error("Unexpected settled receipt");
    await say(selection === "delay" ? "cancel" : "yesOmit");
    final = await waitState("one committed voice receipt", s => voiceEvent(s, "receipt") &&
      s.receipt?.refund_paise === target && s.refund_count === 1);
  }
  assert.equal(final.receipt.retained_paise, selection === "delay" ? 0 : 30000);
  if (selection === "keep") assert.equal(final.receipt.eta_label, "12:56 PM");
  await page.screenshot({ path: `.local/voice-${selection}-receipt.png`, fullPage: true });
  console.log("Result", JSON.stringify({
    path: selection, receipt: final.receipt.receipt_id, refund: final.receipt.refund_paise,
    retained: final.receipt.retained_paise, eta: final.receipt.eta_label,
    refundCount: final.refund_count, source: final.timeline.find(e => e.kind === "receipt")?.source,
  }));
  if (await named("End call").isVisible()) await named("End call").click();
} catch (err) {
  console.error("Rehearsal failed", err.message);
  if (last) console.error(JSON.stringify({
    state: last.state, deadline: last.deadline, currentETA: last.partial_eta, count: last.refund_count,
    recent: last.timeline.filter(event => event.source === "voice").slice(0, 12).map(e => [e.kind,e.role,e.details]),
  }));
  if (page) {
    const voice = await page.getByRole("status").allTextContents().catch(() => []);
    console.error("Local voice status", voice.find(s => /Bolna|Live voice|disconnected|declined|microphone|Call ended/i.test(s)));
    const end = page.getByRole("button", { name: "End call", exact: true });
    if (await end.isVisible()) await end.click().catch(() => undefined);
  }
  process.exitCode = 1;
} finally {
  await browser.close();
}
