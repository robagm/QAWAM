"""
Qawam - fitness calculations and personalized workout plan generator.

All formulas are standard, well-documented references so they can be cited in the report:
- BMI: WHO definition (kg / m^2)
- BMR: Mifflin-St Jeor equation (1990)
- Daily calories (TDEE): BMR x activity factor, adjusted by goal
- Macros: protein g/kg by goal (ISSN position stand ranges), fat 25% of kcal, carbs = remainder
- Water: ~35 ml per kg of body weight
- Calories burned: MET formula -> kcal/min = MET * 3.5 * weight(kg) / 200 (Compendium of Physical Activities)
- Body fat %: Deurenberg et al. (1991) BMI-based estimate
- Energy balance: ~7700 kcal per kg of body weight change
"""
from datetime import timedelta

EXERCISES = {
    "squat": {
        "key": "squat", "name": "Squat", "met": 5.0, "view": "side", "category": "Lower body",
        "image": "squat.webp", "video": "squat.mp4",
        "muscles": "Quads, glutes, hamstrings, core",
        "camera": "Side view, full body visible (head to feet), camera at hip height, ~2.5 m away.",
        "cues": [
            "Feet shoulder-width apart",
            "Push hips back and down until thighs are parallel to the floor",
            "Keep your chest up",
            "Do not let your knees travel far past your toes",
        ],
    },
    "lunge": {
        "key": "lunge", "name": "Lunge", "met": 5.0, "view": "side", "category": "Lower body",
        "image": "lunge.webp", "video": "lunge.mp4",
        "muscles": "Quads, glutes, hamstrings, balance",
        "camera": "Side view, full body visible, ~2.5 m away. Alternate legs or stay on one side.",
        "cues": [
            "Take a long step forward",
            "Lower until both knees are bent about 90°",
            "Keep your torso upright",
            "Push through the front heel to stand back up",
        ],
    },
    "pushup": {
        "key": "pushup", "name": "Push-up", "met": 8.0, "view": "side", "category": "Upper body",
        "image": "pushup.webp", "video": "pushup.mp4",
        "muscles": "Chest, triceps, shoulders, core",
        "camera": "Side view on the floor, whole body visible, camera at floor level ~2 m away.",
        "cues": [
            "Hands slightly wider than shoulders",
            "Keep a straight line from head to heels",
            "Lower your chest until elbows reach 90°",
            "Push back up to full arm extension",
        ],
    },
    "bicep_curl": {
        "key": "bicep_curl", "name": "Bicep Curl", "met": 3.5, "view": "side", "category": "Arms",
        "image": "bicep_curl.webp", "video": "bicep_curl.mp4",
        "muscles": "Biceps, forearms",
        "camera": "Side view, upper body visible (head to hips), ~1.5 m away.",
        "cues": [
            "Stand tall, arm fully extended at the bottom",
            "Keep your elbow pinned to your side",
            "Curl all the way up, then lower slowly",
            "Do not swing your body",
        ],
    },
    "shoulder_press": {
        "key": "shoulder_press", "name": "Shoulder Press", "met": 3.5, "view": "front", "category": "Upper body",
        "image": "shoulder_press.webp", "video": "shoulder_press.mp4",
        "muscles": "Shoulders, triceps, upper back",
        "camera": "Front view, facing the camera, head to hips visible with both arms, ~1.5 m away.",
        "cues": [
            "Start with hands at shoulder height, elbows bent",
            "Press straight up until arms are fully extended",
            "Lower back to shoulder level each rep",
            "Move both arms together",
        ],
    },
    "lateral_raise": {
        "key": "lateral_raise", "name": "Lateral Raise", "met": 3.5, "view": "front", "category": "Upper body",
        "image": "lateral_raise.webp", "video": "lateral_raise.mp4",
        "muscles": "Side shoulders (deltoids), traps",
        "camera": "Front view, facing the camera, head to hips visible with both arms, ~1.5 m away.",
        "cues": [
            "Arms by your sides, slight bend in the elbows",
            "Raise both arms out to shoulder height",
            "Don't lift above shoulder level",
            "Lower slowly with control",
        ],
    },
    "glute_bridge": {
        "key": "glute_bridge", "name": "Glute Bridge", "met": 3.5, "view": "side", "category": "Lower body",
        "image": "glute_bridge.webp", "video": "glute_bridge.mp4",
        "muscles": "Glutes, hamstrings, lower back, core",
        "camera": "Side view, lying on your back on the floor, whole body visible, camera at floor level ~2 m away.",
        "cues": [
            "Lie on your back, knees bent, feet flat and hip-width apart",
            "Squeeze your glutes and lift your hips",
            "Lift until shoulders, hips and knees form a straight line",
            "Lower slowly with control",
        ],
    },
    "sit_up": {
        "key": "sit_up", "name": "Sit-up", "met": 3.8, "view": "side", "category": "Core",
        "image": "sit_up.webp", "video": "sit_up.mp4",
        "muscles": "Abdominals, hip flexors",
        "camera": "Side view, lying on your back on the floor, whole body visible, camera at floor level ~2 m away.",
        "cues": [
            "Lie on your back with knees bent and feet flat",
            "Cross your arms over your chest",
            "Curl up until your chest is close to your knees",
            "Lower your back all the way down slowly",
        ],
    },
    "high_knees": {
        "key": "high_knees", "name": "High Knees", "met": 8.0, "view": "front", "category": "Cardio",
        "image": "high_knees.webp", "video": "high_knees.mp4",
        "muscles": "Hip flexors, legs, core, heart and lungs",
        "camera": "Front view, facing the camera, full body visible (head to feet), ~3 m away. Each knee counts as one rep.",
        "cues": [
            "Stand tall and run in place",
            "Drive each knee up to hip height",
            "Pump your arms",
            "Land softly on the balls of your feet",
        ],
    },
    "triceps_extension": {
        "key": "triceps_extension", "name": "Overhead Triceps Extension", "met": 3.5, "view": "side", "category": "Arms",
        "image": "triceps_extension.webp", "video": "triceps_extension.mp4",
        "muscles": "Triceps (back of the upper arm)",
        "camera": "Side view, upper body visible (head to hips) with the arm overhead in frame, ~1.5 m away.",
        "cues": [
            "Stand tall and raise one dumbbell overhead, elbow pointing up",
            "Lower the weight behind your head by bending the elbow",
            "Keep your upper arm still and close to your head",
            "Straighten your arm fully back to the top",
        ],
    },
    "mountain_climber": {
        "key": "mountain_climber", "name": "Mountain Climbers", "met": 8.0, "view": "side", "category": "Core",
        "image": "mountain_climber.webp", "video": "mountain_climber.mp4",
        "muscles": "Core, shoulders, hip flexors, heart and lungs",
        "camera": "Side view on the floor in a high plank, whole body visible, camera at floor level ~2 m away. Each knee drive counts as one rep.",
        "cues": [
            "Start in a high plank, hands under your shoulders",
            "Drive one knee toward your chest, then switch legs",
            "Keep your hips down in line with your shoulders",
            "Keep a steady rhythm and brace your core",
        ],
    },
    "jumping_jack": {
        "key": "jumping_jack", "name": "Jumping Jacks", "met": 8.0, "view": "front", "category": "Cardio",
        "image": "jumping_jack.webp", "video": "jumping_jack.mp4",
        "muscles": "Full body, heart and lungs",
        "camera": "Front view, facing the camera, full body visible (head to feet), ~3 m away.",
        "cues": [
            "Start with feet together, arms by your sides",
            "Jump feet wide while raising arms overhead",
            "Jump back to the start position",
            "Land softly on the balls of your feet",
        ],
    },
}

LEVELS = {"beginner": "Beginner", "intermediate": "Intermediate", "advanced": "Advanced"}
GOALS = {"lose_weight": "Lose weight", "build_muscle": "Build muscle", "stay_fit": "Stay fit"}
GENDERS = {"male": "Male", "female": "Female"}

ACTIVITY_FACTOR = {"beginner": 1.375, "intermediate": 1.55, "advanced": 1.725}
GOAL_CALORIE_ADJ = {"lose_weight": -500, "build_muscle": 300, "stay_fit": 0}
PROTEIN_G_PER_KG = {"lose_weight": 1.6, "build_muscle": 1.8, "stay_fit": 1.2}
KCAL_PER_KG = 7700

WEEKDAYS = ["Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday"]

# ---------------------------------------------------------------- health numbers
def bmi(weight_kg, height_cm):
    h = height_cm / 100.0
    return round(weight_kg / (h * h), 1)


def bmi_category(value):
    if value < 18.5:
        return "Underweight"
    if value < 25:
        return "Normal"
    if value < 30:
        return "Overweight"
    return "Obese"


def bmr(weight_kg, height_cm, age, gender):
    base = 10 * weight_kg + 6.25 * height_cm - 5 * age
    return base + 5 if gender == "male" else base - 161


def daily_calories(user):
    tdee = bmr(user["weight_kg"], user["height_cm"], user["age"], user["gender"]) * ACTIVITY_FACTOR[user["fitness_level"]]
    target = tdee + GOAL_CALORIE_ADJ[user["goal"]]
    floor = 1500 if user["gender"] == "male" else 1200  # safety floor
    return int(round(max(target, floor), -1))


def tdee(user):
    return bmr(user["weight_kg"], user["height_cm"], user["age"], user["gender"]) * ACTIVITY_FACTOR[user["fitness_level"]]


def macro_targets(user):
    kcal = daily_calories(user)
    protein = round(user["weight_kg"] * PROTEIN_G_PER_KG[user["goal"]])
    fat = round(kcal * 0.25 / 9)
    carbs = max(0, round((kcal - protein * 4 - fat * 9) / 4))
    return {"calories": kcal, "protein": protein, "carbs": carbs, "fat": fat}


def daily_water_liters(weight_kg):
    return round(weight_kg * 0.035, 1)


def daily_water_ml(weight_kg):
    return int(round(weight_kg * 35, -1))


def calories_burned(exercise_key, weight_kg, duration_sec):
    met = EXERCISES[exercise_key]["met"]
    return round(met * 3.5 * weight_kg / 200 * (duration_sec / 60.0), 1)


def body_fat_pct(bmi_value, age, gender):
    """Deurenberg (1991): BF% = 1.20*BMI + 0.23*age - 10.8*sex - 5.4 (sex: male=1, female=0)."""
    sex = 1 if gender == "male" else 0
    return round(max(3.0, min(60.0, 1.20 * bmi_value + 0.23 * age - 10.8 * sex - 5.4)), 1)


def health_summary(user):
    b = bmi(user["weight_kg"], user["height_cm"])
    return {
        "bmi": b,
        "bmi_category": bmi_category(b),
        "calories": daily_calories(user),
        "water_l": daily_water_liters(user["weight_kg"]),
        "weight_to_goal": round(user["target_weight_kg"] - user["weight_kg"], 1),
    }


def body_state(weight_kg, user):
    """Snapshot of the body at a given weight (used by the digital twin)."""
    b = bmi(weight_kg, user["height_cm"])
    bf = body_fat_pct(b, user["age"], user["gender"])
    fat = round(weight_kg * bf / 100, 1)
    return {"weight": round(weight_kg, 1), "bmi": b, "bmi_category": bmi_category(b), "body_fat": bf,
            "fat_mass": fat, "lean_mass": round(weight_kg - fat, 1)}


# ---------------------------------------------------------------- weight trend
def weight_trend(logs):
    """Least-squares slope (kg/week) over [(date, kg), ...]. Needs >= 2 points spanning >= 7 days."""
    if len(logs) < 2:
        return None
    t0 = logs[0][0]
    xs = [(d - t0).days for d, _ in logs]
    if xs[-1] - xs[0] < 7:
        return None
    ys = [w for _, w in logs]
    n = len(xs)
    mx, my = sum(xs) / n, sum(ys) / n
    den = sum((x - mx) ** 2 for x in xs)
    if den == 0:
        return None
    slope = sum((x - mx) * (y - my) for x, y in zip(xs, ys)) / den
    return round(slope * 7, 2)


def goal_rate(user):
    """Default safe rate of change (kg/week) toward the target."""
    diff = user["target_weight_kg"] - user["weight_kg"]
    if abs(diff) < 0.3:
        return 0.0
    return -0.5 if diff < 0 else 0.25


def projected_goal_date(current, target, rate_kg_week, today):
    if rate_kg_week is None or rate_kg_week == 0:
        return None
    diff = target - current
    if diff == 0 or (diff > 0) != (rate_kg_week > 0):
        return None
    weeks = diff / rate_kg_week
    if weeks > 260:
        return None
    return today + timedelta(days=round(weeks * 7))


# ---------------------------------------------------------------- evidence-based plan
# References (shown on the plan page and in the report)
REFERENCES = {
    1: "Ratamess NA, et al. American College of Sports Medicine position stand: Progression models in resistance "
       "training for healthy adults. Med Sci Sports Exerc. 2009;41(3):687-708.",
    2: "Garber CE, et al. American College of Sports Medicine position stand: Quantity and quality of exercise for "
       "developing and maintaining cardiorespiratory, musculoskeletal, and neuromotor fitness in apparently healthy "
       "adults. Med Sci Sports Exerc. 2011;43(7):1334-1359.",
    3: "Bull FC, et al. World Health Organization 2020 guidelines on physical activity and sedentary behaviour. "
       "Br J Sports Med. 2020;54(24):1451-1462.",
    4: "Donnelly JE, et al. American College of Sports Medicine position stand: Appropriate physical activity "
       "intervention strategies for weight loss and prevention of weight regain for adults. Med Sci Sports Exerc. "
       "2009;41(2):459-471.",
}

PLAN_VERSION = 4

# Training frequency & split by level  [ref 1: novice 2-3 d/wk total body; intermediate 3-4 d/wk
# (upper/lower split at 4 d); advanced 4-5 d/wk]  + >= 48 h between sessions for the same muscles [ref 2]
SPLITS = {
    "beginner": [(6, "full_a"), (1, "full_b"), (3, "full_a")],                                  # Sun, Tue, Thu
    "intermediate": [(6, "upper"), (0, "lower"), (2, "upper"), (3, "lower")],                   # Sun, Mon, Wed, Thu
    "advanced": [(6, "upper"), (0, "lower"), (1, "conditioning"), (3, "upper"), (4, "lower")],  # Sun-Tue, Thu, Fri
}
DAY_TEMPLATES = {
    "full_a": ("Full body A", ["squat", "pushup", "glute_bridge", "bicep_curl", "mountain_climber"]),
    "full_b": ("Full body B", ["lunge", "shoulder_press", "glute_bridge", "triceps_extension", "sit_up"]),
    "upper": ("Upper body", ["pushup", "shoulder_press", "lateral_raise", "bicep_curl", "triceps_extension"]),
    "lower": ("Lower body & core", ["squat", "lunge", "glute_bridge", "sit_up"]),
    "conditioning": ("Conditioning & core", ["jumping_jack", "high_knees", "mountain_climber", "sit_up"]),
}
CARDIO_MOVES = ("jumping_jack", "high_knees", "mountain_climber")  # timed-style moves: reps by level
HIGH_IMPACT = ("jumping_jack", "high_knees", "mountain_climber")  # removed for older adults
FULL_REST_DAY = 5  # Saturday

# Sets / reps / rest by goal  [refs 1 and 2]
PRESCRIPTION = {
    # hypertrophy: 1-3 sets (novice/intermediate) up to 3-6 (advanced) of 8-12 reps, 1-2 min rest  [ref 1]
    "build_muscle": {"sets": {"beginner": 2, "intermediate": 3, "advanced": 4},
                     "reps": {"beginner": 10, "intermediate": 10, "advanced": 12},
                     "rest": 90, "range": "8-12", "label": "muscle growth (hypertrophy)", "ref": 1},
    # general fitness: 2-4 sets of 8-12 reps, each muscle group 2-3 days/week  [ref 2]
    "stay_fit": {"sets": {"beginner": 2, "intermediate": 3, "advanced": 3},
                 "reps": {"beginner": 10, "intermediate": 12, "advanced": 12},
                 "rest": 60, "range": "8-12", "label": "general strength and fitness", "ref": 2},
    # muscular endurance: <= 2 sets of 15-20 reps [ref 2] with short rest (< 90 s) [ref 1]
    "lose_weight": {"sets": {"beginner": 2, "intermediate": 2, "advanced": 3},
                    "reps": {"beginner": 15, "intermediate": 15, "advanced": 20},
                    "rest": 45, "range": "15-20", "label": "muscular endurance with short rest", "ref": 2},
}
OLDER = {"sets": 2, "reps": 12, "rest": 90, "range": "10-15"}  # middle-aged/older adults starting out [ref 2]
CARDIO_REPS = {"beginner": 20, "intermediate": 30, "advanced": 40}  # about 30-45 s per set
REP_CAPS = {"pushup": {"beginner": 10, "intermediate": 15}}         # start at a level that allows good form [ref 2]
# Weekly moderate aerobic minutes: WHO 150-300 [ref 3]; > 250 for clinically significant weight loss [ref 4]
AEROBIC_MIN = {"lose_weight": 250, "build_muscle": 150, "stay_fit": 150}
WALK_DAYS = 6  # every day except one full rest day

DEFAULT_REPS = {k: (30 if k in CARDIO_MOVES else 12) for k in EXERCISES}


def generate_plan(user):
    """Weekly plan built from published guidelines (ACSM 2009 & 2011 position stands, WHO 2020,
    ACSM weight-loss position stand 2009). Every decision is listed in `rationale` with its reference."""
    level, goal, age = user["fitness_level"], user["goal"], user["age"]
    rx = PRESCRIPTION[goal]
    older = age >= 65 or (age >= 50 and level == "beginner")
    sets, reps, rest, rep_range = rx["sets"][level], rx["reps"][level], rx["rest"], rx["range"]
    if older:
        sets, reps, rest, rep_range = min(sets, OLDER["sets"]), OLDER["reps"], OLDER["rest"], OLDER["range"]
    split = SPLITS[level]
    aerobic = AEROBIC_MIN[goal]
    walk_min = 5 * -(-aerobic // (WALK_DAYS * 5))  # round up to 5 min so the weekly total meets the target

    rationale = [
        {"topic": "Training days", "ref": 1,
         "text": f"{LEVELS[level]}: {len(split)} strength days per week "
                 + {"beginner": "of full-body training (novices: 2-3 days/week, total body).",
                    "intermediate": "as an upper/lower split (intermediate: 3-4 days/week).",
                    "advanced": "as an upper/lower split plus a conditioning day (advanced: 4-5 days/week)."}[level]},
        {"topic": "Recovery", "ref": 2,
         "text": "Each muscle group is trained 2-3 times a week, with at least 48 hours between sessions for the same muscles."},
        {"topic": "Sets & reps", "ref": 2 if older else rx["ref"],
         "text": (f"Age {age}: {sets} sets of {rep_range} reps (target {reps}), recommended for middle-aged and older "
                  "adults starting exercise." if older else
                  f"Goal '{GOALS[goal]}': {sets} sets of {rep_range} reps (target {reps}) for {rx['label']}.")},
        {"topic": "Rest between sets", "ref": 1,
         "text": f"{rest} seconds" + (": longer rests for safe recovery when starting out." if older else
                                      ": short rests (under 90 s) build muscular endurance." if rest < 60 else
                                      ": 1-2 minutes suits muscle growth." if rest >= 90 else
                                      " between sets for general fitness.")},
        {"topic": "Cardio", "ref": 4 if goal == "lose_weight" else 3,
         "text": (f"{aerobic} min/week of moderate cardio (brisk walking). More than 250 min/week is linked to "
                  "clinically significant weight loss." if goal == "lose_weight" else
                  f"{aerobic} min/week of moderate cardio (brisk walking), within the WHO 150-300 min/week.")
                 + f" About {walk_min} min on {WALK_DAYS} days."},
        {"topic": "Progression", "ref": 1,
         "text": "When you can do 1-2 reps more than the target with good form (form score of 80% or more) in two sessions "
                 "in a row, add reps or use a harder variation or heavier dumbbells (+2-10% load)."},
    ]
    if older:
        rationale.append({"topic": "Balance", "ref": 3,
                          "text": "Older adults: include balance and functional strength on 3 or more days a week. "
                                  "High-impact jumping moves are replaced with walking."})
    if level == "beginner":
        rationale.append({"topic": "Starting out", "ref": 2,
                          "text": "Push-ups are capped at 10 reps; use knee push-ups if needed so every rep has good form."})

    def ex_rx(key):
        if key in CARDIO_MOVES:
            return {"key": key, "name": EXERCISES[key]["name"], "sets": 3 if level == "advanced" else 2,
                    "reps": CARDIO_REPS[level]}
        return {"key": key, "name": EXERCISES[key]["name"], "sets": sets,
                "reps": min(reps, REP_CAPS.get(key, {}).get(level, 999))}

    by_day = dict(split)
    week = []
    for wd in [6, 0, 1, 2, 3, 4, 5]:  # Sunday-first week
        cardio = None if wd == FULL_REST_DAY else {"type": "Brisk walk", "minutes": walk_min}
        if wd in by_day:
            focus, keys = DAY_TEMPLATES[by_day[wd]]
            keys = [k for k in keys if not (older and k in HIGH_IMPACT)]
            if goal == "lose_weight" and not older and by_day[wd] != "conditioning":
                keys = keys + ["jumping_jack" if wd % 2 else "high_knees"]  # cardio finisher
            week.append({"weekday": wd, "day": WEEKDAYS[wd], "type": "training", "focus": focus,
                         "exercises": [ex_rx(k) for k in keys], "cardio": cardio})
        else:
            week.append({"weekday": wd, "day": WEEKDAYS[wd], "type": "rest",
                         "focus": "Full rest" if cardio is None else "Active recovery",
                         "exercises": [], "cardio": cardio})

    return {
        "version": PLAN_VERSION,
        "level": LEVELS[level],
        "goal": GOALS[goal],
        "days_per_week": len(split),
        "rest_seconds": rest,
        "aerobic_minutes": aerobic,
        "week": week,
        "rationale": rationale,
        "references": [{"id": k, "text": v} for k, v in REFERENCES.items()],
        "notes": [r["text"] for r in rationale],
    }


def progression_tips(plan, sessions):
    """ACSM progression rule: target exceeded with >= 80% form in the last 2 sessions -> suggest progressing."""
    targets = {}
    for d in plan["week"]:
        for e in d["exercises"]:
            targets.setdefault(e["key"], e)
    tips = {}
    for key, t in targets.items():
        last = [s for s in sessions if s["exercise"] == key][-2:]
        if len(last) == 2 and all(s["form_score"] >= 80 and s["total_reps"] >= t["sets"] * t["reps"] + 1 for s in last):
            tips[key] = f"Ready to progress: try {t['reps'] + 2} reps per set or a harder variation"
    return tips


def compute_streak(session_dates, training_weekdays, today):
    """
    Plan-aware streak: walks back from today counting days with a workout.
    Rest days without a workout are skipped (do not break the streak);
    a missed training day breaks it. Today is allowed to still be pending.
    """
    streak, d = 0, today
    for _ in range(366):
        if d in session_dates:
            streak += 1
        elif d.weekday() in training_weekdays and d != today:
            break
        d -= timedelta(days=1)
    return streak


def goal_streak(dates_met, today):
    """Consecutive days (ending today or yesterday) on which a daily goal was met."""
    d = today if today in dates_met else today - timedelta(days=1)
    n = 0
    while d in dates_met:
        n += 1
        d -= timedelta(days=1)
    return n
