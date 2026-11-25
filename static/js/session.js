/**
 * Qawam - live workout session.
 * Camera -> MediaPipe Pose Landmarker (in-browser) -> exercise analyzer -> HUD + voice coach.
 */
import { PoseLandmarker, FilesetResolver, DrawingUtils } from "https://cdn.jsdelivr.net/npm/@mediapipe/tasks-vision@0.10.14/vision_bundle.mjs";
import { createAnalyzer, MESSAGES, HINTS } from "./exercises.js";

const WASM_URL = "https://cdn.jsdelivr.net/npm/@mediapipe/tasks-vision@0.10.14/wasm";
const MODEL_URL = "https://storage.googleapis.com/mediapipe-models/pose_landmarker/pose_landmarker_full/float16/1/pose_landmarker_full.task";

const cfg = window.QAWAM_SESSION; // {exercise, sets, reps, rest, saveUrl}
const $ = (id) => document.getElementById(id);

const video = $("video");
const canvas = $("overlay");
const ctx = canvas.getContext("2d");
const ui = {
  status: $("status"), startBtn: $("startBtn"), finishBtn: $("finishBtn"), voiceToggle: $("voiceToggle"),
  reps: $("repCount"), correct: $("correctCount"), target: $("repTarget"), set: $("setLabel"),
  feedback: $("feedback"), metrics: $("metrics"), stage: $("stageLabel"), bar: $("progressBar"),
  timer: $("timer"), rest: $("restOverlay"), restTime: $("restTime"), restSkip: $("restSkip"),
  summary: $("summary"), summaryBody: $("summaryBody"), placeholder: $("placeholder"),
};

const analyzer = createAnalyzer(cfg.exercise);
let landmarker = null;
let drawer = null;
let running = false;
let resting = false;
let lastVideoTime = -1;
let startTime = 0;
let currentSet = 1;
let repsInSet = 0;
let feedbackHold = 0;
let restTimer = null;
let timerInterval = null;

/* ------------------------------------------------------------ voice coach */
const voice = {
  enabled: true,
  lastSaid: {},
  english: null,
  init() {
    if (!("speechSynthesis" in window)) { this.enabled = false; return; }
    const pick = () => {
      const voices = speechSynthesis.getVoices();
      this.english = voices.find((v) => /en[-_](US|GB)/i.test(v.lang)) || voices.find((v) => v.lang.startsWith("en")) || null;
    };
    pick();
    speechSynthesis.onvoiceschanged = pick;
  },
  /** priority speech interrupts the queue; cooldown stops the same tip repeating. */
  say(text, { priority = false, cooldown = 0, key = text } = {}) {
    if (!this.enabled || !("speechSynthesis" in window)) return;
    const now = performance.now();
    if (cooldown && this.lastSaid[key] && now - this.lastSaid[key] < cooldown) return;
    this.lastSaid[key] = now;
    if (priority) speechSynthesis.cancel();
    const u = new SpeechSynthesisUtterance(text);
    if (this.english) u.voice = this.english;
    u.rate = 1.05;
    speechSynthesis.speak(u);
  },
};
voice.init();

ui.voiceToggle.addEventListener("change", () => {
  voice.enabled = ui.voiceToggle.checked;
  if (!voice.enabled && "speechSynthesis" in window) speechSynthesis.cancel();
});

/* ------------------------------------------------------------ setup */
async function loadModel() {
  setStatus("Loading AI pose model…");
  const fileset = await FilesetResolver.forVisionTasks(WASM_URL);
  const opts = (delegate) => ({
    baseOptions: { modelAssetPath: MODEL_URL, delegate },
    runningMode: "VIDEO",
    numPoses: 1,
    minPoseDetectionConfidence: 0.5,
    minPosePresenceConfidence: 0.5,
    minTrackingConfidence: 0.5,
  });
  try {
    landmarker = await PoseLandmarker.createFromOptions(fileset, opts("GPU"));
  } catch (e) {
    console.warn("GPU delegate failed, using CPU", e);
    landmarker = await PoseLandmarker.createFromOptions(fileset, opts("CPU"));
  }
  drawer = new DrawingUtils(ctx);
}

async function startCamera() {
  setStatus("Starting camera…");
  const stream = await navigator.mediaDevices.getUserMedia({
    video: { width: { ideal: 1280 }, height: { ideal: 720 }, facingMode: "user" },
    audio: false,
  });
  video.srcObject = stream;
  await new Promise((res) => (video.onloadedmetadata = res));
  await video.play();
  canvas.width = video.videoWidth;
  canvas.height = video.videoHeight;
}

ui.startBtn.addEventListener("click", async () => {
  ui.startBtn.disabled = true;
  try {
    if (!landmarker) await loadModel();
    if (!video.srcObject) await startCamera();
  } catch (err) {
    console.error(err);
    setStatus(err.name === "NotAllowedError"
      ? "Camera permission denied. Allow camera access and reload."
      : `Could not start: ${err.message}`, "error");
    ui.startBtn.disabled = false;
    return;
  }
  ui.placeholder.hidden = true;
  ui.startBtn.hidden = true;
  ui.finishBtn.hidden = false;
  running = true;
  startTime = performance.now();
  timerInterval = setInterval(updateTimer, 500);
  setStatus("Tracking", "ok");
  voice.say(`Let's start ${cfg.exerciseName}. Set 1 of ${cfg.sets}, ${cfg.reps} reps.`, { priority: true });
  requestAnimationFrame(loop);
});

/* ------------------------------------------------------------ main loop */
function loop() {
  if (!running) return;
  if (video.currentTime !== lastVideoTime && video.readyState >= 2) {
    lastVideoTime = video.currentTime;
    const result = landmarker.detectForVideo(video, performance.now());
    const lms = result.landmarks && result.landmarks[0];
    ctx.clearRect(0, 0, canvas.width, canvas.height);

    if (resting) {
      // rest period: the user may walk away or sit down — no position or camera prompts
      if (lms) drawSkeleton(lms, "neutral");
    } else if (!lms) {
      showFeedback(MESSAGES[analyzer.notVisibleMsg], "warn");
      voice.say(MESSAGES[analyzer.notVisibleMsg], { cooldown: 8000, key: "nv" });
    } else {
      const out = analyzer.update(lms, canvas.width, canvas.height);
      handleResult(out, lms);
    }
  }
  requestAnimationFrame(loop);
}

function handleResult(out, lms) {
  if (!out.visible) {
    drawSkeleton(lms, "neutral");
    showFeedback(MESSAGES[out.liveErrors[0]], "warn");
    voice.say(MESSAGES[out.liveErrors[0]], { cooldown: 8000, key: "nv" });
    return;
  }

  const hint = out.liveErrors.find((e) => HINTS.has(e));
  const hasError = out.liveErrors.length > 0 && !hint;
  drawSkeleton(lms, hint ? "neutral" : hasError ? "bad" : "good");
  renderMetrics(out);

  if (hint) {
    showFeedback(MESSAGES[hint], "warn");
    voice.say(MESSAGES[hint], { cooldown: 8000, key: hint });
  } else if (hasError) {
    const msg = MESSAGES[out.liveErrors[0]];
    showFeedback(msg, "bad", 1500);
    voice.say(msg, { cooldown: 4000, key: out.liveErrors[0], priority: true });
  } else if (performance.now() > feedbackHold) {
    showFeedback(out.stage === "start" ? "Get into the starting position" : "Good form, keep going", "good");
  }

  if (out.rep) onRep(out.rep);
}

function onRep(rep) {
  repsInSet += 1;
  ui.reps.textContent = analyzer.totalReps;
  ui.correct.textContent = analyzer.correctReps;
  ui.target.textContent = `${repsInSet} / ${cfg.reps}`;
  pulse(ui.reps.parentElement);

  if (rep.correct) {
    voice.say(String(repsInSet), { priority: false });
    showFeedback(`Rep ${repsInSet} ✓ Great rep!`, "good", 1200);
  } else {
    const msg = MESSAGES[rep.errors[0]];
    voice.say(`${repsInSet}. ${msg}`, { priority: true });
    showFeedback(`Rep ${repsInSet} counted, but: ${msg}`, "bad", 2000);
  }

  if (repsInSet >= cfg.reps) {
    if (currentSet >= cfg.sets) {
      voice.say("Workout complete. Great job!", { priority: true });
      finish();
    } else {
      startRest();
    }
  }
}

/* ------------------------------------------------------------ sets & rest */
function startRest() {
  resting = true;
  feedbackHold = 0;
  showFeedback("Rest time — relax, you don't need to stay in front of the camera", "good");
  let left = cfg.rest;
  ui.rest.hidden = false;
  ui.restTime.textContent = left;
  voice.say(`Set ${currentSet} done. Rest ${left} seconds.`, { priority: true });
  restTimer = setInterval(() => {
    left -= 1;
    ui.restTime.textContent = left;
    if (left === 3) voice.say("Get ready");
    if (left <= 0) endRest();
  }, 1000);
}

function endRest() {
  clearInterval(restTimer);
  resting = false;
  ui.rest.hidden = true;
  currentSet += 1;
  repsInSet = 0;
  analyzer.resetCycle();
  ui.set.textContent = `Set ${currentSet} of ${cfg.sets}`;
  ui.target.textContent = `0 / ${cfg.reps}`;
  voice.say(`Set ${currentSet}. Go!`, { priority: true });
}

ui.restSkip.addEventListener("click", endRest);

/* ------------------------------------------------------------ finish & save */
ui.finishBtn.addEventListener("click", () => finish());

async function finish() {
  if (!running) return;
  running = false;
  clearInterval(timerInterval);
  clearInterval(restTimer);
  ui.rest.hidden = true;
  ui.finishBtn.hidden = true;
  const stream = video.srcObject;
  if (stream) stream.getTracks().forEach((t) => t.stop());
  video.srcObject = null;

  const duration = Math.round((performance.now() - startTime) / 1000);
  const errors = {};
  for (const [k, v] of Object.entries(analyzer.errorCounts)) errors[MESSAGES[k]] = v;
  const payload = {
    exercise: cfg.exercise,
    total_reps: analyzer.totalReps,
    correct_reps: analyzer.correctReps,
    sets_done: repsInSet > 0 ? currentSet : Math.max(1, currentSet - 1),
    duration_sec: duration,
    errors,
  };

  if (analyzer.totalReps === 0) {
    showSummary(payload, null, "No reps were recorded, so this session was not saved.");
    return;
  }
  try {
    const res = await fetch(cfg.saveUrl, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(payload),
    });
    const data = await res.json();
    if (!res.ok) throw new Error(data.error || "Save failed");
    showSummary(payload, data);
  } catch (e) {
    showSummary(payload, null, `Could not save session: ${e.message}`);
  }
}

function showSummary(p, saved, note) {
  const score = p.total_reps ? Math.round((p.correct_reps / p.total_reps) * 100) : 0;
  const mins = Math.floor(p.duration_sec / 60);
  const secs = String(p.duration_sec % 60).padStart(2, "0");
  const errs = Object.entries(p.errors).sort((a, b) => b[1] - a[1]);
  ui.summaryBody.innerHTML = `
    <div class="summary-grid">
      <div><span class="big">${p.total_reps}</span><span>Total reps</span></div>
      <div><span class="big">${p.correct_reps}</span><span>Correct reps</span></div>
      <div><span class="big">${score}%</span><span>Form score</span></div>
      <div><span class="big">${mins}:${secs}</span><span>Duration</span></div>
      ${saved ? `<div><span class="big">${saved.calories}</span><span>kcal burned</span></div>` : ""}
      <div><span class="big">${p.sets_done}</span><span>Sets</span></div>
    </div>
    ${errs.length ? `<h4>Things to work on</h4><ul class="err-list">${errs.map(([m, c]) => `<li><span>${m}</span><b>${c}×</b></li>`).join("")}</ul>` : (p.total_reps ? `<p class="ok-note">No form errors detected. Excellent!</p>` : "")}
    ${note ? `<p class="note">${note}</p>` : `<p class="ok-note">Session saved to your history.</p>`}`;
  ui.summary.hidden = false;
}

/* ------------------------------------------------------------ drawing & UI */
const COLORS = { good: "#bdf5e5", bad: "#ef4444", neutral: "#fbefc4" };

function drawSkeleton(lms, state) {
  const color = COLORS[state];
  drawer.drawConnectors(lms, PoseLandmarker.POSE_CONNECTIONS, { color, lineWidth: 4 });
  drawer.drawLandmarks(lms.slice(11), { color: "#050807", fillColor: color, radius: 4, lineWidth: 1 });
}

function renderMetrics(out) {
  ui.metrics.innerHTML = Object.entries(out.metrics)
    .map(([k, v]) => `<div class="metric"><span>${k}</span><b>${typeof v === "number" ? `${v}°` : v}</b></div>`).join("");
  ui.stage.textContent = out.stage;
  ui.bar.style.width = `${Math.round((out.progress || 0) * 100)}%`;
}

function showFeedback(text, kind, holdMs = 0) {
  if (holdMs === 0 && performance.now() < feedbackHold) return;
  ui.feedback.textContent = text;
  ui.feedback.className = `feedback ${kind}`;
  if (holdMs) feedbackHold = performance.now() + holdMs;
}

function setStatus(text, kind = "") {
  ui.status.textContent = text;
  ui.status.className = `status ${kind}`;
}

function updateTimer() {
  const s = Math.round((performance.now() - startTime) / 1000);
  ui.timer.textContent = `${Math.floor(s / 60)}:${String(s % 60).padStart(2, "0")}`;
}

function pulse(el) {
  el.classList.remove("pulse");
  void el.offsetWidth;
  el.classList.add("pulse");
}
