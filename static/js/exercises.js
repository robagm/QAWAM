/**
 * Qawam - exercise analysis engine (pure logic, no DOM).
 *
 * Input: 33 MediaPipe Pose landmarks per frame ({x, y, z, visibility}, normalized 0..1).
 * Output: joint angles, movement stage, rep counts (total + correct), and form errors.
 *
 * Method: joint angles are computed from 3 landmarks (angle at the middle joint).
 * Each exercise is a finite-state machine over its main angle; form rules are
 * checked on secondary angles while the rep is in progress. A rep counts as
 * "correct" only if no form rule was violated during that rep.
 */

export const LM = {
  NOSE: 0,
  L_SHOULDER: 11, R_SHOULDER: 12,
  L_ELBOW: 13, R_ELBOW: 14,
  L_WRIST: 15, R_WRIST: 16,
  L_HIP: 23, R_HIP: 24,
  L_KNEE: 25, R_KNEE: 26,
  L_ANKLE: 27, R_ANKLE: 28,
  L_HEEL: 29, R_HEEL: 30,
  L_FOOT: 31, R_FOOT: 32,
};

const SIDES = {
  left: { shoulder: LM.L_SHOULDER, elbow: LM.L_ELBOW, wrist: LM.L_WRIST, hip: LM.L_HIP, knee: LM.L_KNEE, ankle: LM.L_ANKLE, heel: LM.L_HEEL, foot: LM.L_FOOT },
  right: { shoulder: LM.R_SHOULDER, elbow: LM.R_ELBOW, wrist: LM.R_WRIST, hip: LM.R_HIP, knee: LM.R_KNEE, ankle: LM.R_ANKLE, heel: LM.R_HEEL, foot: LM.R_FOOT },
};

const VIS_MIN = 0.5;

/** Angle ABC in degrees (at point b), 0..180. Points must be in pixel space. */
export function angle(a, b, c) {
  const rad = Math.atan2(c.y - b.y, c.x - b.x) - Math.atan2(a.y - b.y, a.x - b.x);
  let deg = Math.abs((rad * 180) / Math.PI);
  return deg > 180 ? 360 - deg : deg;
}

/** Angle of segment (from -> to) relative to vertical-up, 0..180. */
export function angleFromVertical(from, to) {
  const dx = to.x - from.x;
  const dy = to.y - from.y; // y grows downward
  return (Math.atan2(Math.abs(dx), -dy) * 180) / Math.PI;
}

function dist(a, b) {
  return Math.hypot(a.x - b.x, a.y - b.y);
}

/** Exponential moving average to remove landmark jitter. */
class Smoother {
  constructor(alpha = 0.45) { this.alpha = alpha; this.v = null; }
  push(x) { this.v = this.v === null ? x : this.alpha * x + (1 - this.alpha) * this.v; return this.v; }
  reset() { this.v = null; }
}

/** Setup hints: shown as a warning, not counted as a form error. */
export const HINTS = new Set(["pushup_position", "bridge_position", "situp_position", "tri_position", "mc_position"]);

export const MESSAGES = {
  not_visible_full: "Step back so your whole body is in the frame",
  not_visible_arm: "Make sure your shoulder, elbow and wrist are visible",
  // squat
  squat_depth: "Go lower, thighs parallel to the floor",
  squat_chest: "Keep your chest up",
  squat_knees: "Knees are going too far past your toes",
  // curl
  curl_elbow: "Keep your elbow close to your body",
  curl_swing: "Don't swing your body",
  curl_top: "Curl all the way up",
  curl_bottom: "Extend your arm fully at the bottom",
  // front-view visibility
  not_visible_front: "Face the camera so your whole body is visible",
  not_visible_upper_front: "Face the camera with both arms visible",
  // push-up
  pushup_position: "Get into a push-up position, side view",
  pushup_depth: "Lower your chest closer to the floor",
  pushup_sag: "Keep your hips up, don't let them sag",
  pushup_pike: "Lower your hips, keep your body in a straight line",
  // lunge
  lunge_depth: "Lunge deeper, bend both knees to about 90 degrees",
  lunge_torso: "Keep your torso upright",
  // shoulder press
  press_top: "Press all the way up overhead",
  press_bottom: "Lower the weights to shoulder level",
  press_uneven: "Press both arms evenly",
  // lateral raise
  raise_low: "Raise your arms to shoulder height",
  raise_high: "Don't raise above shoulder height",
  raise_uneven: "Raise both arms evenly",
  raise_elbow: "Keep your arms almost straight",
  // jumping jacks
  jj_arms: "Raise your arms all the way overhead",
  jj_legs: "Jump your feet wider",
  // glute bridge
  bridge_position: "Lie on your back, knees bent, side view",
  bridge_top: "Lift your hips higher, in line with your knees and shoulders",
  bridge_feet: "Place your feet so your knees are bent about 90 degrees",
  bridge_arch: "Don't over-arch your lower back, stop at a straight line",
  // sit-up
  situp_position: "Lie on your back with knees bent, side view",
  situp_top: "Curl up higher, bring your chest toward your knees",
  situp_bottom: "Lower your back all the way down",
  situp_knees: "Keep your knees bent",
  // high knees
  hk_low: "Bring your knees up to hip height",
  // overhead triceps extension
  tri_position: "Raise your arm overhead with the elbow pointing up, side view",
  tri_top: "Straighten your arm fully overhead",
  tri_bottom: "Lower the weight further behind your head",
  tri_elbow: "Keep your elbow pointing up, close to your head",
  tri_back: "Stand tall, don't lean back",
  // mountain climbers
  mc_position: "Get into a high plank position, side view",
  mc_knee: "Drive your knee closer to your chest",
  mc_hips: "Keep your hips down, body in a straight line",
};

/** Base analyzer: side selection, pixel conversion, rep bookkeeping. */
class BaseAnalyzer {
  constructor(requiredParts) {
    this.required = requiredParts;
    this.side = null;
    this.mainSmooth = new Smoother();
    this.reset();
  }

  reset() {
    this.totalReps = 0;
    this.correctReps = 0;
    this.errorCounts = {};
    this.stage = "start";
    this.repErrors = new Set();
    this.mainSmooth.reset();
    this.sm = {};
    this.resetCycle();
  }

  /** Called between sets so a half-finished movement is not counted. */
  resetCycle() {
    this.stage = "start";
    this.repErrors = new Set();
    this.inRep = false;
    this.extreme = null;
  }

  sideVisibility(lms, side) {
    const parts = this.required.map((p) => lms[SIDES[side][p]]);
    return parts.reduce((s, p) => s + (p?.visibility ?? 0), 0) / parts.length;
  }

  pickSide(lms) {
    const l = this.sideVisibility(lms, "left");
    const r = this.sideVisibility(lms, "right");
    if (!this.side) this.side = l >= r ? "left" : "right";
    // hysteresis so the side doesn't flicker
    else if (this.side === "left" && r > l + 0.15) this.side = "right";
    else if (this.side === "right" && l > r + 0.15) this.side = "left";
    return Math.max(l, r);
  }

  points(lms, w, h) {
    const s = SIDES[this.side];
    const out = {};
    for (const [name, idx] of Object.entries(s)) {
      const p = lms[idx];
      out[name] = { x: p.x * w, y: p.y * h, v: p.visibility ?? 0 };
    }
    return out;
  }

  /** Named smoother for secondary angles. */
  smooth(name, value) {
    if (!this.sm[name]) this.sm[name] = new Smoother();
    return this.sm[name].push(value);
  }

  finishRep(extraError = null) {
    if (extraError) this.repErrors.add(extraError);
    const errors = [...this.repErrors];
    const correct = errors.length === 0;
    this.totalReps += 1;
    if (correct) this.correctReps += 1;
    for (const e of errors) this.errorCounts[e] = (this.errorCounts[e] || 0) + 1;
    this.repErrors = new Set();
    return { correct, errors, total: this.totalReps, correctTotal: this.correctReps };
  }

  /**
   * @returns {{visible:boolean, angle:number|null, stage:string, liveErrors:string[],
   *            rep:null|{correct:boolean, errors:string[], total:number, correctTotal:number},
   *            metrics:object, side:string|null}}
   */
  update(lms, w, h) {
    if (!lms || lms.length < 33) return this.empty();
    const vis = this.pickSide(lms);
    if (vis < VIS_MIN) return this.empty();
    const pts = this.points(lms, w, h);
    return this.analyze(pts);
  }

  empty() {
    return { visible: false, angle: null, stage: this.stage, liveErrors: [this.notVisibleMsg], rep: null, metrics: {}, side: this.side };
  }
}

/**
 * SQUAT
 * Main angle: knee (hip-knee-ankle). Standing > 160°, bottom (parallel) < 100°.
 * Form rules (checked during the rep, best from a side view):
 *  - Depth: rep started (knee < 140°) but returned to standing without reaching < 100°
 *  - Chest: torso (hip->shoulder) leans more than 50° from vertical
 *  - Knees: knee travels past the toes by more than 25% of shin length
 */
export class SquatAnalyzer extends BaseAnalyzer {
  constructor() {
    super(["shoulder", "hip", "knee", "ankle"]);
    this.notVisibleMsg = "not_visible_full";
    this.T = { UP: 160, START: 140, DOWN: 100, TORSO_MAX: 50, KNEE_TOE: 0.25 };
  }

  analyze(p) {
    const T = this.T;
    const knee = this.mainSmooth.push(angle(p.hip, p.knee, p.ankle));
    const torso = angleFromVertical(p.hip, p.shoulder);
    const live = [];
    let rep = null;

    // facing direction from heel -> toe (falls back to knee vs ankle)
    let dir = Math.sign(p.foot.x - p.heel.x);
    if (p.foot.v < VIS_MIN || p.heel.v < VIS_MIN || dir === 0) dir = Math.sign(p.knee.x - p.ankle.x) || 1;
    const shin = dist(p.knee, p.ankle);
    const toeX = p.foot.v >= VIS_MIN ? p.foot.x : p.ankle.x + dir * shin * 0.35;
    const kneePastToe = ((p.knee.x - toeX) * dir) / (shin || 1);

    if (this.stage === "start") {
      if (knee > T.UP) this.stage = "up";
    } else if (this.stage === "up") {
      if (knee < T.START) { this.stage = "descending"; this.extreme = knee; this.inRep = true; }
    } else if (this.stage === "descending") {
      this.extreme = Math.min(this.extreme, knee);
      if (knee < T.DOWN) this.stage = "down";
      else if (knee > T.UP) { // came back up without reaching depth
        rep = this.finishRep("squat_depth");
        this.stage = "up"; this.inRep = false;
      }
    } else if (this.stage === "down") {
      this.extreme = Math.min(this.extreme, knee);
      if (knee > T.UP) {
        rep = this.finishRep();
        this.stage = "up"; this.inRep = false;
      } else if (knee > T.DOWN + 10) {
        this.stage = "ascending";
      }
    } else if (this.stage === "ascending") {
      if (knee > T.UP) { rep = this.finishRep(); this.stage = "up"; this.inRep = false; }
      else if (knee < T.DOWN) this.stage = "down";
    }

    if (this.inRep) {
      if (torso > T.TORSO_MAX) { live.push("squat_chest"); this.repErrors.add("squat_chest"); }
      if (kneePastToe > T.KNEE_TOE) { live.push("squat_knees"); this.repErrors.add("squat_knees"); }
    }

    return {
      visible: true, angle: Math.round(knee), stage: this.stage, liveErrors: live, rep,
      side: this.side,
      metrics: { "Knee angle": Math.round(knee), "Torso lean": Math.round(torso) },
      progress: Math.max(0, Math.min(1, (T.UP - knee) / (T.UP - T.DOWN + 10))),
    };
  }
}

/**
 * BICEP CURL
 * Main angle: elbow (shoulder-elbow-wrist). Extended > 150°, contracted < 50°.
 * Form rules:
 *  - Elbow drift: upper arm (hip-shoulder-elbow) opens more than 35° from the torso
 *  - Swing: torso leans more than 20° from vertical
 *  - Partial top: curl started (< 110°) but arm extended again without reaching < 50°
 *  - Partial bottom: curled again without first extending past 150°
 */
export class BicepCurlAnalyzer extends BaseAnalyzer {
  constructor() {
    super(["shoulder", "elbow", "wrist"]);
    this.notVisibleMsg = "not_visible_arm";
    this.T = { DOWN: 150, START: 110, UP: 50, ELBOW_MAX: 35, SWING_MAX: 20, BOTTOM_RESET: 110 };
  }

  analyze(p) {
    const T = this.T;
    const elbow = this.mainSmooth.push(angle(p.shoulder, p.elbow, p.wrist));
    const hipOk = p.hip.v >= VIS_MIN;
    const upperArm = hipOk ? angle(p.hip, p.shoulder, p.elbow) : 0;
    const torso = hipOk ? angleFromVertical(p.hip, p.shoulder) : 0;
    const live = [];
    let rep = null;

    if (this.stage === "start") {
      if (elbow > T.DOWN) this.stage = "down";
    } else if (this.stage === "down") {
      if (elbow < T.START) { this.stage = "lifting"; this.inRep = true; }
    } else if (this.stage === "lifting") {
      if (elbow < T.UP) { this.stage = "up"; this.extreme = elbow; }
      else if (elbow > T.DOWN) { // lowered without reaching the top
        rep = this.finishRep("curl_top");
        this.stage = "down"; this.inRep = false;
      }
    } else if (this.stage === "up") {
      this.extreme = Math.max(this.extreme, elbow); // how far it re-opened
      if (elbow > T.DOWN) {
        rep = this.finishRep();
        this.stage = "down"; this.inRep = false;
      } else if (elbow < T.UP && this.extreme > T.BOTTOM_RESET) {
        // went part-way down then curled again: count the rep, flag partial extension
        rep = this.finishRep("curl_bottom");
        this.stage = "up"; this.inRep = true; this.extreme = elbow;
      }
    }

    if (this.inRep && hipOk) {
      if (upperArm > T.ELBOW_MAX) { live.push("curl_elbow"); this.repErrors.add("curl_elbow"); }
      if (torso > T.SWING_MAX) { live.push("curl_swing"); this.repErrors.add("curl_swing"); }
    }

    return {
      visible: true, angle: Math.round(elbow), stage: this.stage, liveErrors: live, rep,
      side: this.side,
      metrics: { "Elbow angle": Math.round(elbow), "Upper arm": Math.round(upperArm), "Torso lean": Math.round(torso) },
      progress: Math.max(0, Math.min(1, (T.DOWN + 10 - elbow) / (T.DOWN + 10 - T.UP))),
    };
  }
}


/**
 * PUSH-UP (side view)
 * Main angle: elbow (shoulder-elbow-wrist). Top > 155°, rep starts < 130°, bottom < 90°.
 * Only tracked when the torso is roughly horizontal (> 50° from vertical).
 * Form rules:
 *  - Depth: started but pushed back up without reaching < 90°
 *  - Body line: shoulder-hip-ankle angle < 160° -> hips sagging (hip below the line) or piking (above)
 */
export class PushUpAnalyzer extends BaseAnalyzer {
  constructor() {
    super(["shoulder", "elbow", "wrist", "hip"]);
    this.notVisibleMsg = "not_visible_full";
    this.T = { UP: 155, START: 130, DOWN: 90, BODY_MIN: 160, HORIZONTAL: 50 };
  }

  analyze(p) {
    const T = this.T;
    const elbow = this.mainSmooth.push(angle(p.shoulder, p.elbow, p.wrist));
    const torso = angleFromVertical(p.hip, p.shoulder);
    const foot = p.ankle.v >= VIS_MIN ? p.ankle : p.knee; // knee push-ups fall back to the knee
    const body = this.smooth("body", angle(p.shoulder, p.hip, foot));
    // signed distance of the hip from the shoulder->foot line (positive = below the line on screen)
    const t = (p.hip.x - p.shoulder.x) / ((foot.x - p.shoulder.x) || 1);
    const lineY = p.shoulder.y + t * (foot.y - p.shoulder.y);
    const hipBelow = p.hip.y > lineY;
    const horizontal = torso > T.HORIZONTAL;
    const live = [];
    let rep = null;

    if (!horizontal && !this.inRep) {
      return {
        visible: true, angle: Math.round(elbow), stage: this.stage, liveErrors: ["pushup_position"], rep: null,
        side: this.side, metrics: { "Elbow angle": Math.round(elbow), "Body line": Math.round(body) }, progress: 0,
      };
    }

    if (this.stage === "start") {
      if (elbow > T.UP) this.stage = "up";
    } else if (this.stage === "up") {
      if (elbow < T.START) { this.stage = "descending"; this.inRep = true; }
    } else if (this.stage === "descending") {
      if (elbow < T.DOWN) this.stage = "down";
      else if (elbow > T.UP) { rep = this.finishRep("pushup_depth"); this.stage = "up"; this.inRep = false; }
    } else if (this.stage === "down") {
      if (elbow > T.UP) { rep = this.finishRep(); this.stage = "up"; this.inRep = false; }
    }

    if (this.inRep && body < T.BODY_MIN) {
      const e = hipBelow ? "pushup_sag" : "pushup_pike";
      live.push(e); this.repErrors.add(e);
    }

    return {
      visible: true, angle: Math.round(elbow), stage: this.stage, liveErrors: live, rep, side: this.side,
      metrics: { "Elbow angle": Math.round(elbow), "Body line": Math.round(body) },
      progress: Math.max(0, Math.min(1, (T.UP - elbow) / (T.UP - T.DOWN))),
    };
  }
}

/**
 * LUNGE (side view)
 * Main angle: knee of the visible leg (hip-knee-ankle). Standing > 160°, rep starts < 140°, bottom < 105°.
 * In a correct lunge both knees reach ~90°, so the visible knee works whether it is the front or back leg.
 * Form rules:
 *  - Depth: started but stood back up without reaching < 105°
 *  - Torso: leans more than 30° from vertical
 */
export class LungeAnalyzer extends BaseAnalyzer {
  constructor() {
    super(["shoulder", "hip", "knee", "ankle"]);
    this.notVisibleMsg = "not_visible_full";
    this.T = { UP: 160, START: 140, DOWN: 105, TORSO_MAX: 30 };
  }

  analyze(p) {
    const T = this.T;
    const knee = this.mainSmooth.push(angle(p.hip, p.knee, p.ankle));
    const torso = this.smooth("torso", angleFromVertical(p.hip, p.shoulder));
    const live = [];
    let rep = null;

    if (this.stage === "start") {
      if (knee > T.UP) this.stage = "up";
    } else if (this.stage === "up") {
      if (knee < T.START) { this.stage = "descending"; this.inRep = true; }
    } else if (this.stage === "descending") {
      if (knee < T.DOWN) this.stage = "down";
      else if (knee > T.UP) { rep = this.finishRep("lunge_depth"); this.stage = "up"; this.inRep = false; }
    } else if (this.stage === "down") {
      if (knee > T.UP) { rep = this.finishRep(); this.stage = "up"; this.inRep = false; }
    }

    if (this.inRep && torso > T.TORSO_MAX) { live.push("lunge_torso"); this.repErrors.add("lunge_torso"); }

    return {
      visible: true, angle: Math.round(knee), stage: this.stage, liveErrors: live, rep, side: this.side,
      metrics: { "Knee angle": Math.round(knee), "Torso lean": Math.round(torso) },
      progress: Math.max(0, Math.min(1, (T.UP - knee) / (T.UP - T.DOWN))),
    };
  }
}

/** Front-view base: requires both sides of the body to be visible. */
class FrontAnalyzer extends BaseAnalyzer {
  update(lms, w, h) {
    if (!lms || lms.length < 33) return this.empty();
    const vis = Math.min(this.sideVisibility(lms, "left"), this.sideVisibility(lms, "right"));
    if (vis < VIS_MIN) return this.empty();
    this.side = "both";
    const conv = (side) => {
      const out = {};
      for (const [name, idx] of Object.entries(SIDES[side])) {
        const q = lms[idx];
        out[name] = { x: q.x * w, y: q.y * h, v: q.visibility ?? 0 };
      }
      return out;
    };
    const n = lms[LM.NOSE];
    return this.analyze({ l: conv("left"), r: conv("right"), nose: { x: n.x * w, y: n.y * h } });
  }
}

/**
 * SHOULDER PRESS (front view, dumbbells or no weight)
 * Main angle: average elbow angle of both arms. Rack (bottom) < 110° with wrists above elbows, top (lockout) > 155°.
 * Form rules:
 *  - Partial top: pressed from the rack but lowered without locking out (> 155°)
 *  - Partial bottom: pressed again without lowering back below 110°
 *  - Uneven: left and right elbow angles differ by more than 25°
 */
export class ShoulderPressAnalyzer extends FrontAnalyzer {
  constructor() {
    super(["shoulder", "elbow", "wrist"]);
    this.notVisibleMsg = "not_visible_upper_front";
    this.T = { BOTTOM: 110, START: 130, TOP: 155, UNEVEN: 25, BOTTOM_RESET: 135 };
  }

  analyze({ l, r }) {
    const T = this.T;
    const la = this.smooth("l", angle(l.shoulder, l.elbow, l.wrist));
    const ra = this.smooth("r", angle(r.shoulder, r.elbow, r.wrist));
    const avg = this.mainSmooth.push((la + ra) / 2);
    const wristsUp = l.wrist.y < l.elbow.y && r.wrist.y < r.elbow.y;
    const live = [];
    let rep = null;

    if (this.stage === "start") {
      if (avg < T.BOTTOM && wristsUp) this.stage = "down";
    } else if (this.stage === "down") {
      if (avg > T.START) { this.stage = "pressing"; this.inRep = true; }
    } else if (this.stage === "pressing") {
      if (avg > T.TOP) { this.stage = "up"; this.extreme = avg; }
      else if (avg < T.BOTTOM) { rep = this.finishRep("press_top"); this.stage = "down"; this.inRep = false; }
    } else if (this.stage === "up") {
      this.extreme = Math.min(this.extreme, avg); // how low it came back down
      if (avg < T.BOTTOM) { rep = this.finishRep(); this.stage = "down"; this.inRep = false; }
      else if (avg > T.TOP && this.extreme < T.BOTTOM_RESET) {
        // came part-way down then pressed again: count it, flag the short bottom
        rep = this.finishRep("press_bottom"); this.inRep = true; this.extreme = avg;
      }
    }

    if (this.inRep && Math.abs(la - ra) > T.UNEVEN) { live.push("press_uneven"); this.repErrors.add("press_uneven"); }

    return {
      visible: true, angle: Math.round(avg), stage: this.stage, liveErrors: live, rep, side: "both",
      metrics: { "Left elbow": Math.round(la), "Right elbow": Math.round(ra) },
      progress: Math.max(0, Math.min(1, (avg - 80) / (T.TOP - 80))),
    };
  }
}

/**
 * LATERAL RAISE (front view)
 * Main angle: average shoulder abduction (hip-shoulder-elbow). Down < 30°, rep starts > 45°, top > 75°.
 * Form rules:
 *  - Too low: raised but lowered without reaching 75°
 *  - Too high: abduction above 110°
 *  - Uneven: arms differ by more than 20°
 *  - Bent elbows: elbow angle below 140° while raising
 */
export class LateralRaiseAnalyzer extends FrontAnalyzer {
  constructor() {
    super(["shoulder", "elbow", "wrist", "hip"]);
    this.notVisibleMsg = "not_visible_upper_front";
    this.T = { DOWN: 30, START: 45, UP: 75, HIGH: 110, UNEVEN: 20, ELBOW_MIN: 140 };
  }

  analyze({ l, r }) {
    const T = this.T;
    const la = this.smooth("l", angle(l.hip, l.shoulder, l.elbow));
    const ra = this.smooth("r", angle(r.hip, r.shoulder, r.elbow));
    const avg = this.mainSmooth.push((la + ra) / 2);
    const le = this.smooth("le", angle(l.shoulder, l.elbow, l.wrist));
    const re = this.smooth("re", angle(r.shoulder, r.elbow, r.wrist));
    const live = [];
    let rep = null;

    if (this.stage === "start") {
      if (avg < T.DOWN) this.stage = "down";
    } else if (this.stage === "down") {
      if (avg > T.START) { this.stage = "raising"; this.inRep = true; }
    } else if (this.stage === "raising") {
      if (avg > T.UP) this.stage = "up";
      else if (avg < T.DOWN) { rep = this.finishRep("raise_low"); this.stage = "down"; this.inRep = false; }
    } else if (this.stage === "up") {
      if (avg < T.DOWN) { rep = this.finishRep(); this.stage = "down"; this.inRep = false; }
    }

    if (this.inRep) {
      const flag = (e) => { live.push(e); this.repErrors.add(e); };
      if (avg > T.HIGH) flag("raise_high");
      if (Math.abs(la - ra) > T.UNEVEN) flag("raise_uneven");
      if (avg > T.START && Math.min(le, re) < T.ELBOW_MIN) flag("raise_elbow");
    }

    return {
      visible: true, angle: Math.round(avg), stage: this.stage, liveErrors: live, rep, side: "both",
      metrics: { "Left arm": Math.round(la), "Right arm": Math.round(ra), "Elbows": Math.round(Math.min(le, re)) },
      progress: Math.max(0, Math.min(1, avg / 90)),
    };
  }
}

/**
 * JUMPING JACKS (front view, full body)
 * Arms: average abduction (hip-shoulder-elbow). Legs: ankle distance / shoulder width.
 * Closed: arms < 50° and feet < 1.2× shoulder width. Open: arms > 140° and feet > 1.5×.
 * A rep is counted when the user returns to closed after opening.
 * Form rules (judged on the peak of each rep, jacks are too fast for mid-rep cues):
 *  - Arms did not reach 140° -> raise arms overhead
 *  - Feet did not reach 1.5× shoulder width -> jump wider
 */
export class JumpingJackAnalyzer extends FrontAnalyzer {
  constructor() {
    super(["shoulder", "elbow", "hip", "ankle"]);
    this.notVisibleMsg = "not_visible_front";
    this.T = { ARMS_CLOSED: 50, ARMS_OPEN: 140, LEGS_CLOSED: 1.2, LEGS_OPEN: 1.5, ARMS_START: 90, LEGS_START: 1.4 };
  }

  analyze({ l, r }) {
    const T = this.T;
    const arms = this.mainSmooth.push((angle(l.hip, l.shoulder, l.elbow) + angle(r.hip, r.shoulder, r.elbow)) / 2);
    const shoulderW = Math.abs(l.shoulder.x - r.shoulder.x) || 1;
    const legs = this.smooth("legs", Math.abs(l.ankle.x - r.ankle.x) / shoulderW);
    const closed = arms < T.ARMS_CLOSED && legs < T.LEGS_CLOSED;
    let rep = null;

    if (this.stage === "start") {
      if (closed) this.stage = "closed";
    } else if (this.stage === "closed") {
      if (arms > T.ARMS_START || legs > T.LEGS_START) {
        this.stage = "opening"; this.inRep = true; this.peak = { arms, legs };
      }
    } else if (this.stage === "opening" || this.stage === "open") {
      this.peak.arms = Math.max(this.peak.arms, arms);
      this.peak.legs = Math.max(this.peak.legs, legs);
      if (arms > T.ARMS_OPEN && legs > T.LEGS_OPEN) this.stage = "open";
      if (closed) {
        if (this.peak.arms < T.ARMS_OPEN) this.repErrors.add("jj_arms");
        if (this.peak.legs < T.LEGS_OPEN) this.repErrors.add("jj_legs");
        rep = this.finishRep(); this.stage = "closed"; this.inRep = false;
      }
    }

    return {
      visible: true, angle: Math.round(arms), stage: this.stage, liveErrors: [], rep, side: "both",
      metrics: { "Arms": Math.round(arms), "Feet width": `${legs.toFixed(1)}×` },
      progress: Math.max(0, Math.min(1, ((arms - 20) / 140 + (legs - 1) / 0.6) / 2)),
    };
  }
}

/**
 * GLUTE BRIDGE (side view, lying on the back)
 * Main angle: hip extension (shoulder-hip-knee). Hips down < 150°, lift starts > 155°, top > 168° (straight line).
 * Only tracked while the torso is lying (> 55° from vertical).
 * The angle is signed: when the hip rises above the shoulder-knee line it is measured as 360° - angle,
 * so lifting past a straight line (over-arching) can't be mistaken for lowering.
 * Form rules:
 *  - Partial top: lifted but lowered without reaching a straight line (> 168°)
 *  - Over-arching: hip angle > 195°
 *  - Feet position: knee angle (hip-knee-ankle) outside 65-115° at the top
 */
export class GluteBridgeAnalyzer extends BaseAnalyzer {
  constructor() {
    super(["shoulder", "hip", "knee", "ankle"]);
    this.notVisibleMsg = "not_visible_full";
    this.T = { DOWN: 150, START: 155, TOP: 168, ARCH: 195, KNEE_MIN: 65, KNEE_MAX: 115, LYING: 55 };
  }

  analyze(p) {
    const T = this.T;
    const raw = angle(p.shoulder, p.hip, p.knee);
    const t = (p.hip.x - p.shoulder.x) / ((p.knee.x - p.shoulder.x) || 1);
    const lineY = p.shoulder.y + t * (p.knee.y - p.shoulder.y);
    const hip = this.mainSmooth.push(p.hip.y < lineY ? 360 - raw : raw); // signed: > 180 = above the line
    const knee = this.smooth("knee", angle(p.hip, p.knee, p.ankle));
    const torso = angleFromVertical(p.hip, p.shoulder);
    const live = [];
    let rep = null;

    if (torso < T.LYING && !this.inRep) {
      return { visible: true, angle: Math.round(hip), stage: this.stage, liveErrors: ["bridge_position"], rep: null,
               side: this.side, metrics: { "Hip angle": Math.round(hip), "Knee angle": Math.round(knee) }, progress: 0 };
    }

    if (this.stage === "start") {
      if (hip < T.DOWN) this.stage = "down";
    } else if (this.stage === "down") {
      if (hip > T.START) { this.stage = "lifting"; this.inRep = true; }
    } else if (this.stage === "lifting") {
      if (hip > T.TOP) this.stage = "up";
      else if (hip < T.DOWN) { rep = this.finishRep("bridge_top"); this.stage = "down"; this.inRep = false; }
    } else if (this.stage === "up") {
      if (knee < T.KNEE_MIN || knee > T.KNEE_MAX) { live.push("bridge_feet"); this.repErrors.add("bridge_feet"); }
      if (hip > T.ARCH) { live.push("bridge_arch"); this.repErrors.add("bridge_arch"); }
      if (hip < T.DOWN) { rep = this.finishRep(); this.stage = "down"; this.inRep = false; }
    }

    return {
      visible: true, angle: Math.round(hip), stage: this.stage, liveErrors: live, rep, side: this.side,
      metrics: { "Hip angle": Math.round(hip), "Knee angle": Math.round(knee) },
      progress: Math.max(0, Math.min(1, (hip - 125) / (T.TOP - 125))),
    };
  }
}

/**
 * SIT-UP (side view, lying on the back, knees bent)
 * Main angle: hip flexion (shoulder-hip-knee). Lying > 110°, curl starts < 100°, top < 70°.
 * Form rules:
 *  - Partial top: curled up but went back down without reaching < 70°
 *  - Partial bottom: curled up again without lowering back past 110°
 *  - Straight legs: knee angle (hip-knee-ankle) > 130°
 */
export class SitUpAnalyzer extends BaseAnalyzer {
  constructor() {
    super(["shoulder", "hip", "knee", "ankle"]);
    this.notVisibleMsg = "not_visible_full";
    this.T = { DOWN: 110, START: 100, TOP: 70, BOTTOM_RESET: 95, KNEE_MAX: 130, LYING: 55 };
  }

  analyze(p) {
    const T = this.T;
    const hip = this.mainSmooth.push(angle(p.shoulder, p.hip, p.knee));
    const knee = this.smooth("knee", angle(p.hip, p.knee, p.ankle));
    const torso = angleFromVertical(p.hip, p.shoulder);
    const live = [];
    let rep = null;

    if (this.stage === "start") {
      if (torso < T.LYING || hip < T.DOWN) {
        return { visible: true, angle: Math.round(hip), stage: this.stage, liveErrors: ["situp_position"], rep: null,
                 side: this.side, metrics: { "Hip angle": Math.round(hip), "Knee angle": Math.round(knee) }, progress: 0 };
      }
      this.stage = "down";
    } else if (this.stage === "down") {
      if (hip < T.START) { this.stage = "rising"; this.inRep = true; }
    } else if (this.stage === "rising") {
      if (hip < T.TOP) { this.stage = "up"; this.extreme = hip; }
      else if (hip > T.DOWN) { rep = this.finishRep("situp_top"); this.stage = "down"; this.inRep = false; }
    } else if (this.stage === "up") {
      this.extreme = Math.max(this.extreme, hip); // how far back down it went
      if (hip > T.DOWN) { rep = this.finishRep(); this.stage = "down"; this.inRep = false; }
      else if (hip < T.TOP && this.extreme > T.BOTTOM_RESET) {
        rep = this.finishRep("situp_bottom"); this.inRep = true; this.extreme = hip;
      }
    }

    if (this.inRep && knee > T.KNEE_MAX) { live.push("situp_knees"); this.repErrors.add("situp_knees"); }

    return {
      visible: true, angle: Math.round(hip), stage: this.stage, liveErrors: live, rep, side: this.side,
      metrics: { "Hip angle": Math.round(hip), "Knee angle": Math.round(knee) },
      progress: Math.max(0, Math.min(1, (135 - hip) / (135 - 55))),
    };
  }
}

/**
 * HIGH KNEES (front view, running in place) - each knee raise is one rep.
 * Knee height d = (knee.y - hip.y) / torso length, calibrated against each leg's own standing value
 * (base ≈ 0.8, so it adapts to body proportions and camera angle). Knee at hip height -> d ≈ 0.
 * A raise starts when d < 0.7·base and is counted when the leg comes back down (d > 0.8·base).
 * Form rule: the knee must reach about hip height (peak d < 0.3·base), else "Bring your knees up to hip height".
 */
export class HighKneesAnalyzer extends FrontAnalyzer {
  constructor() {
    super(["shoulder", "hip", "knee"]);
    this.notVisibleMsg = "not_visible_front";
    this.T = { DOWN: 0.8, START: 0.7, GOOD: 0.3 };
  }

  resetCycle() {
    super.resetCycle();
    const leg = () => ({ up: false, peak: 1, base: 0.8 });
    this.legs = { l: leg(), r: leg() };
  }

  analyze({ l, r }) {
    const T = this.T;
    const torso = Math.max(1, ((l.hip.y + r.hip.y) - (l.shoulder.y + r.shoulder.y)) / 2);
    const d = { l: this.smooth("l", (l.knee.y - l.hip.y) / torso), r: this.smooth("r", (r.knee.y - r.hip.y) / torso) };
    let rep = null;
    this.stage = "running";
    for (const side of ["l", "r"]) {
      const leg = this.legs[side], v = d[side];
      if (!leg.up) {
        leg.base = Math.max(0.5, Math.min(1.3, Math.max(leg.base * 0.998, v))); // standing calibration
        if (v < T.START * leg.base) { leg.up = true; leg.peak = v; }
      } else {
        leg.peak = Math.min(leg.peak, v);
        if (v > T.DOWN * leg.base) {
          leg.up = false;
          rep = this.finishRep(leg.peak > T.GOOD * leg.base ? "hk_low" : null);
        }
      }
    }
    this.inRep = this.legs.l.up || this.legs.r.up;
    const pct = (side) => Math.round(Math.max(0, Math.min(1, 1 - d[side] / this.legs[side].base)) * 100);
    return {
      visible: true, angle: null, stage: this.stage, liveErrors: [], rep, side: "both",
      metrics: { "Left knee lift": `${pct("l")}%`, "Right knee lift": `${pct("r")}%` },
      progress: Math.max(pct("l"), pct("r")) / 100,
    };
  }
}

/**
 * OVERHEAD TRICEPS EXTENSION (side view, standing, dumbbell or no weight)
 * Main angle: elbow (shoulder-elbow-wrist). Bottom (weight behind head) < 80°, extension starts > 100°, top > 155°.
 * Only tracked while the upper arm points up (elbow above the shoulder).
 * Form rules:
 *  - Partial top: arm not fully straightened (> 155°) before lowering
 *  - Partial bottom: extended again without lowering back below 80°
 *  - Elbow drift: upper arm more than 35° from vertical
 *  - Leaning back: torso more than 20° from vertical
 */
export class TricepsExtensionAnalyzer extends BaseAnalyzer {
  constructor() {
    super(["shoulder", "elbow", "wrist", "hip"]);
    this.notVisibleMsg = "not_visible_arm";
    this.T = { BOTTOM: 80, START: 100, TOP: 155, BOTTOM_RESET: 120, ARM_MAX: 35, LEAN_MAX: 20 };
  }

  analyze(p) {
    const T = this.T;
    const elbow = this.mainSmooth.push(angle(p.shoulder, p.elbow, p.wrist));
    const upperArm = this.smooth("ua", angleFromVertical(p.shoulder, p.elbow)); // 0 = pointing straight up
    const torso = angleFromVertical(p.hip, p.shoulder);
    const overhead = p.elbow.y < p.shoulder.y;
    const live = [];
    let rep = null;

    if (!overhead && !this.inRep) {
      return { visible: true, angle: Math.round(elbow), stage: this.stage, liveErrors: ["tri_position"], rep: null,
               side: this.side, metrics: { "Elbow angle": Math.round(elbow), "Upper arm": Math.round(upperArm) }, progress: 0 };
    }

    if (this.stage === "start") {
      if (elbow < T.BOTTOM) this.stage = "down";
    } else if (this.stage === "down") {
      if (elbow > T.START) { this.stage = "extending"; this.inRep = true; }
    } else if (this.stage === "extending") {
      if (elbow > T.TOP) { this.stage = "up"; this.extreme = elbow; }
      else if (elbow < T.BOTTOM) { rep = this.finishRep("tri_top"); this.stage = "down"; this.inRep = false; }
    } else if (this.stage === "up") {
      this.extreme = Math.min(this.extreme, elbow); // how far it came back down
      if (elbow < T.BOTTOM) { rep = this.finishRep(); this.stage = "down"; this.inRep = false; }
      else if (elbow > T.TOP && this.extreme < T.BOTTOM_RESET) {
        rep = this.finishRep("tri_bottom"); this.inRep = true; this.extreme = elbow;
      }
    }

    if (this.inRep) {
      if (upperArm > T.ARM_MAX) { live.push("tri_elbow"); this.repErrors.add("tri_elbow"); }
      if (torso > T.LEAN_MAX) { live.push("tri_back"); this.repErrors.add("tri_back"); }
    }

    return {
      visible: true, angle: Math.round(elbow), stage: this.stage, liveErrors: live, rep, side: this.side,
      metrics: { "Elbow angle": Math.round(elbow), "Upper arm": Math.round(upperArm), "Torso lean": Math.round(torso) },
      progress: Math.max(0, Math.min(1, (elbow - 50) / (T.TOP - 50))),
    };
  }
}

/**
 * MOUNTAIN CLIMBERS (side view, high plank) - each knee drive is one rep.
 * Per leg: hip angle (shoulder-hip-knee). Extended ~170°, a drive starts < 120° and is counted when the leg
 * goes back out (> 145°, or 45° back from its deepest point). The far leg is used when MediaPipe still sees it (visibility >= 0.2).
 * Only tracked while the body is in a plank (torso > 50° from vertical).
 * Form rules:
 *  - Knee drive: the knee must come close to the chest (hip angle < 95°)
 *  - Hips: shoulder-hip-ankle of the extended leg < 150° with the hip above the line (piking)
 */
export class MountainClimberAnalyzer extends BaseAnalyzer {
  constructor() {
    super(["shoulder", "hip", "knee", "ankle"]);
    this.notVisibleMsg = "not_visible_full";
    this.T = { START: 120, BACK: 145, RETURN: 45, GOOD: 95, BODY_MIN: 150, PLANK: 50, FAR_VIS: 0.2 };
  }

  resetCycle() {
    super.resetCycle();
    this.legs = { near: { up: false, peak: 180 }, far: { up: false, peak: 180 } };
  }

  update(lms, w, h) {
    if (!lms || lms.length < 33) return this.empty();
    if (this.pickSide(lms) < VIS_MIN) return this.empty();
    const near = this.points(lms, w, h);
    const farSide = SIDES[this.side === "left" ? "right" : "left"];
    const far = {};
    for (const k of ["shoulder", "hip", "knee", "ankle"]) {
      const q = lms[farSide[k]];
      far[k] = { x: q.x * w, y: q.y * h, v: q.visibility ?? 0 };
    }
    const farOk = (far.hip.v + far.knee.v) / 2 >= this.T.FAR_VIS;
    return this.analyze(near, farOk ? far : null);
  }

  analyze(near, far) {
    const T = this.T;
    const torso = angleFromVertical(near.hip, near.shoulder);
    const legs = { near, far };
    const ang = {};
    for (const k of ["near", "far"]) if (legs[k]) ang[k] = this.smooth(k, angle(legs[k].shoulder, legs[k].hip, legs[k].knee));
    const anyUp = this.legs.near.up || this.legs.far.up;
    if (torso < T.PLANK && !anyUp) {
      return { visible: true, angle: null, stage: this.stage, liveErrors: ["mc_position"], rep: null, side: this.side,
               metrics: { "Body angle": Math.round(torso) }, progress: 0 };
    }
    this.stage = "climbing";
    const live = [];
    let rep = null;

    // hips: use the leg that is more extended right now
    const extKey = ang.far !== undefined && ang.far > ang.near ? "far" : "near";
    const L = legs[extKey];
    const body = angle(L.shoulder, L.hip, L.ankle);
    const t = (L.hip.x - L.shoulder.x) / ((L.ankle.x - L.shoulder.x) || 1);
    const hipAbove = L.hip.y < L.shoulder.y + t * (L.ankle.y - L.shoulder.y);
    if (body < T.BODY_MIN && hipAbove) { live.push("mc_hips"); this.repErrors.add("mc_hips"); }

    for (const k of ["near", "far"]) {
      if (ang[k] === undefined) continue;
      const leg = this.legs[k];
      if (!leg.up && ang[k] < T.START) { leg.up = true; leg.peak = ang[k]; }
      else if (leg.up) {
        leg.peak = Math.min(leg.peak, ang[k]);
        // back out: past 145°, or 45° back from the deepest point (still counts if the hips are piked)
        if (ang[k] > T.BACK || ang[k] > leg.peak + T.RETURN) { leg.up = false; rep = this.finishRep(leg.peak > T.GOOD ? "mc_knee" : null); }
      }
    }
    this.inRep = this.legs.near.up || this.legs.far.up;
    const best = Math.min(...Object.values(ang));
    return {
      visible: true, angle: Math.round(best), stage: this.stage, liveErrors: live, rep, side: this.side,
      metrics: { "Knee drive (hip angle)": Math.round(best), "Body line": Math.round(body) },
      progress: Math.max(0, Math.min(1, (170 - best) / (170 - 80))),
    };
  }
}

export function createAnalyzer(key) {
  switch (key) {
    case "squat": return new SquatAnalyzer();
    case "bicep_curl": return new BicepCurlAnalyzer();
    case "pushup": return new PushUpAnalyzer();
    case "lunge": return new LungeAnalyzer();
    case "shoulder_press": return new ShoulderPressAnalyzer();
    case "lateral_raise": return new LateralRaiseAnalyzer();
    case "jumping_jack": return new JumpingJackAnalyzer();
    case "glute_bridge": return new GluteBridgeAnalyzer();
    case "sit_up": return new SitUpAnalyzer();
    case "high_knees": return new HighKneesAnalyzer();
    case "triceps_extension": return new TricepsExtensionAnalyzer();
    case "mountain_climber": return new MountainClimberAnalyzer();
    default: throw new Error(`Unknown exercise: ${key}`);
  }
}
