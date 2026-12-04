import { Camera } from "./camera";
import { CaptureController } from "./capture-controller";
import { Overlay } from "./overlay";
import { FRAME_FEATURES, NORMALIZED_FRAMES, type SequenceDiagnostics } from "./preprocessing";
import { LIKELY_MATCH_THRESHOLD, Recognizer, type RankedCandidate } from "./recognizer";
import { loadSignFacts, lookAlikeMessage } from "./facts";
import { SignGuide } from "./sign-guide";
import { Tracker, type TrackingFrame } from "./tracker";

const $ = <T extends HTMLElement>(id: string) => document.getElementById(id) as T;
const video = $<HTMLVideoElement>("video");
const stage = $("stage");
const toggleBtn = $<HTMLButtonElement>("toggle-camera");
const scanBtn = $<HTMLButtonElement>("scan-sign");
const mirror = $<HTMLInputElement>("mirror");
const usePose = $<HTMLInputElement>("use-pose");
const showLabels = $<HTMLInputElement>("show-labels");
const statusEl = $("status");
const resultsEl = $("results");
const candidateList = $("candidate-list");
const resultsTitle = $("results-title");
const lookAlikeNote = $("lookalike-note");
const scanFeedback = $("scan-feedback");
const scanPhase = $("scan-phase");
const liveMatch = $("live-match");
const diagnosticBtn = $<HTMLButtonElement>("download-diagnostic");

const camera = new Camera(video);
const guide = new SignGuide(() => mirror.checked);
$("open-guide").addEventListener("click", () => void guide.open());
const about = $("about") as HTMLDialogElement;
$("open-about").addEventListener("click", () => about.showModal());
$("about-close").addEventListener("click", () => about.close());
const overlay = new Overlay($<HTMLCanvasElement>("overlay"));
let tracker: Tracker | null = null;
let recognizer: Recognizer | null = null;
let loopId = 0;
let latestPose: TrackingFrame["pose"] = null;
let processedFrames = 0;
let recent: { t: number; ms: number }[] = [];
const LOST_WINDOW_MS = 2000;
let lastHandsSeen = -Infinity;
let lastVideoTime = -1;
let previewBusy = false;
let latestDiagnostic: {
  createdAt: string;
  contractVersion: number;
  variant: string;
  tensorShape: [number, number];
  diagnostics: SequenceDiagnostics;
  tensor: number[];
  browserRanking: RankedCandidate[];
} | null = null;

function setStatus(text: string): void { statusEl.textContent = text; }

/** One plain-language failure sentence with a next step; the raw error goes to the console for debugging. */
function failureMessage(what: string, error: unknown): string {
  console.error(what, error);
  return `${what} Reload the page and try again.`;
}

function setScanStatus(text: string): void {
  setStatus(text);
  scanPhase.textContent = text;
  scanFeedback.hidden = false;
}

function handsState(frame: TrackingFrame, now: number): string {
  if (frame.hands.length === 2) return "Both hands tracked.";
  if (frame.hands.length === 1) return "One hand tracked (show both if the sign uses two).";
  return now - lastHandsSeen < LOST_WINDOW_MS ? "Tracking lost: hands left the frame or are hidden." : "No hands detected.";
}

function resetScanControl(): void {
  scanBtn.textContent = "Scan a sign";
  scanBtn.disabled = !camera.running;
}

function showCandidates(candidates: RankedCandidate[]): void {
  candidateList.replaceChildren(...candidates.slice(0, 3).map((candidate) => {
    const item = document.createElement("li");
    const label = document.createElement("span");
    label.textContent = candidate.label;
    const score = document.createElement("strong");
    score.textContent = `${(candidate.score * 100).toFixed(1)}%`;
    const guideLink = document.createElement("button");
    guideLink.type = "button";
    guideLink.className = "guide-link";
    guideLink.textContent = "How to sign";
    guideLink.setAttribute("aria-label", `How to sign ${candidate.label}`);
    guideLink.addEventListener("click", () => void guide.open(candidate.id));
    item.append(label, score, guideLink);
    return item;
  }));
  const likely = candidates[0].score >= LIKELY_MATCH_THRESHOLD;
  resultsTitle.textContent = likely ? "Likely match — check the alternatives" : "No close match — possible signs";
  resultsEl.hidden = false;
  lookAlikeNote.hidden = true;
  void loadSignFacts().then((facts) => {
    const message = lookAlikeMessage(candidates.slice(0, 3), facts.signs);
    lookAlikeNote.textContent = message ?? "";
    lookAlikeNote.hidden = !message;
  }).catch(() => { lookAlikeNote.hidden = true; });
}

const capture = new CaptureController(
  setScanStatus,
  async (sequence, diagnostics) => {
    try {
      const candidates = await recognizer!.rank(sequence);
      latestDiagnostic = {
        createdAt: new Date().toISOString(),
        contractVersion: 3,
        variant: `hands-only-${FRAME_FEATURES}`,
        tensorShape: [NORMALIZED_FRAMES, FRAME_FEATURES],
        diagnostics,
        tensor: Array.from(sequence),
        browserRanking: candidates,
      };
      diagnosticBtn.disabled = false;
      showCandidates(candidates);
      setStatus(candidates[0].score >= LIKELY_MATCH_THRESHOLD
        ? "Likely match—compare the alternatives to be sure."
        : "Not sure—compare these possible matches, or try again for clarity.");
      scanPhase.textContent = "Final possible match";
      liveMatch.textContent = candidates[0].label;
      liveMatch.hidden = false;
    } catch (error) {
      setScanStatus(failureMessage("The scan could not be scored.", error));
    }
  },
  resetScanControl,
  (sequence) => {
    if (previewBusy) return;
    previewBusy = true;
    void recognizer!.rank(sequence).then((candidates) => {
      if (capture.state !== "capturing") return;
      liveMatch.textContent = `Possible match: ${candidates[0].label}`;
      liveMatch.hidden = false;
    }).finally(() => { previewBusy = false; });
  },
);

function loop(): void {
  loopId = requestAnimationFrame(loop);
  if (!tracker || video.readyState < 2 || video.currentTime === lastVideoTime) return;
  lastVideoTime = video.currentTime;
  const now = performance.now();
  processedFrames += 1;
  const poseRequested = usePose.checked || capture.active;
  const runPose = poseRequested && (latestPose === null || processedFrames % 3 === 0);
  const tracked = tracker.track(video, now, runPose);
  if (tracked.pose) latestPose = tracked.pose;
  if (tracked.hands.length) lastHandsSeen = now;

  recent.push({ t: now, ms: tracked.ms });
  recent = recent.filter((result) => now - result.t < 1000);
  $("fps").textContent = String(recent.length);
  $("latency").textContent = (recent.reduce((sum, result) => sum + result.ms, 0) / recent.length).toFixed(1);
  $("hands").textContent = tracked.hands.map((hand) => `${hand.modelLabel} (${hand.score.toFixed(2)})`).join(", ") || "none";

  const frameWithPose = { ...tracked, pose: latestPose };
  overlay.render({ ...tracked, pose: usePose.checked ? latestPose : null }, video.videoWidth, video.videoHeight, {
    showLabels: showLabels.checked,
    mirrored: mirror.checked,
  });
  if (capture.active) capture.consume(frameWithPose, now);
  else setStatus(handsState(tracked, now));
}

async function startCamera(): Promise<void> {
  toggleBtn.disabled = true;
  setStatus("Loading tracking models…");
  try { tracker ??= await Tracker.create(); }
  catch (error) {
    setStatus(failureMessage("The hand-tracking model could not be loaded.", error));
    toggleBtn.disabled = false;
    return;
  }
  setStatus("Starting camera…");
  const error = await camera.start();
  toggleBtn.disabled = false;
  if (error) {
    setStatus(error === "permission-denied" ? "Camera permission denied. Allow access and try again." : error === "no-camera" ? "No camera found." : "The camera could not be started.");
    return;
  }
  toggleBtn.textContent = "Stop camera";
  scanBtn.disabled = false;
  document.body.classList.add("camera-running");
  lastHandsSeen = -Infinity;
  lastVideoTime = -1;
  processedFrames = 0;
  latestPose = null;
  loop();
}

function stopCamera(): void {
  cancelAnimationFrame(loopId);
  capture.cancel();
  scanFeedback.hidden = true;
  latestDiagnostic = null;
  diagnosticBtn.disabled = true;
  camera.stop();
  overlay.render(null, video.videoWidth, video.videoHeight);
  recent = [];
  latestPose = null;
  toggleBtn.textContent = "Start camera";
  scanBtn.disabled = true;
  document.body.classList.remove("camera-running");
  setStatus("Camera is off.");
}

async function startScan(): Promise<void> {
  if (capture.active) {
    capture.cancel();
    scanFeedback.hidden = true;
    setStatus("Scan cancelled.");
    return;
  }
  scanBtn.disabled = true;
  setStatus("Loading recognition model…");
  try { recognizer ??= await Recognizer.create(); }
  catch (error) {
    setStatus(failureMessage("The sign recognition model could not be loaded.", error));
    resetScanControl();
    return;
  }
  resultsEl.hidden = true;
  candidateList.replaceChildren();
  latestDiagnostic = null;
  diagnosticBtn.disabled = true;
  liveMatch.hidden = true;
  liveMatch.textContent = "";
  scanFeedback.hidden = false;
  scanBtn.disabled = false;
  scanBtn.textContent = "Cancel scan";
  capture.start();
}

toggleBtn.addEventListener("click", () => camera.running ? stopCamera() : void startCamera());
scanBtn.addEventListener("click", () => void startScan());
// Tracking-debug options are for development only: hide them (and the diagnostics download) on the public site.
const isLocalDev = ["localhost", "127.0.0.1"].includes(location.hostname);
diagnosticBtn.hidden = !isLocalDev;
document.querySelectorAll<HTMLElement>(".dev-only").forEach((element) => { element.hidden = !isLocalDev; });
diagnosticBtn.addEventListener("click", () => {
  if (!latestDiagnostic) return;
  const blob = new Blob([`${JSON.stringify(latestDiagnostic, null, 2)}\n`], { type: "application/json" });
  const url = URL.createObjectURL(blob);
  const link = document.createElement("a");
  link.href = url;
  link.download = `handshape-scan-${latestDiagnostic.createdAt.replaceAll(":", "-")}.json`;
  link.click();
  URL.revokeObjectURL(url);
});
mirror.addEventListener("change", () => stage.classList.toggle("mirrored", mirror.checked));
stage.classList.toggle("mirrored", mirror.checked);
addEventListener("pagehide", () => camera.stop());
