"""Creates a demo user with ~3 weeks of data (workouts for all exercises, weight, water, meals)
so every page has something to show.
Usage: python seed_demo.py   ->  login demo@qawam.app / demo123
"""
import json
import random
import sqlite3
import os
from datetime import datetime, timedelta

from werkzeug.security import generate_password_hash

import fitness
import foods
from app import DB_PATH, init_db

EMAIL = "demo@qawam.app"

ERROR_MSGS = {
    "squat": ["Go lower, thighs parallel to the floor", "Keep your chest up", "Knees are going too far past your toes"],
    "lunge": ["Lunge deeper, bend both knees to about 90 degrees", "Keep your torso upright"],
    "pushup": ["Lower your chest closer to the floor", "Keep your hips up, don't let them sag",
               "Lower your hips, keep your body in a straight line"],
    "bicep_curl": ["Keep your elbow close to your body", "Don't swing your body", "Curl all the way up"],
    "shoulder_press": ["Press all the way up overhead", "Lower the weights to shoulder level", "Press both arms evenly"],
    "lateral_raise": ["Raise your arms to shoulder height", "Don't raise above shoulder height", "Raise both arms evenly"],
    "jumping_jack": ["Raise your arms all the way overhead", "Jump your feet wider"],
    "glute_bridge": ["Lift your hips higher, in line with your knees and shoulders",
                     "Place your feet so your knees are bent about 90 degrees"],
    "sit_up": ["Curl up higher, bring your chest toward your knees", "Lower your back all the way down"],
    "high_knees": ["Bring your knees up to hip height"],
    "triceps_extension": ["Straighten your arm fully overhead", "Keep your elbow pointing up, close to your head"],
    "mountain_climber": ["Drive your knee closer to your chest", "Keep your hips down, body in a straight line"],
}

MEAL_PLAN = {  # (meal, food id, servings)
    "breakfast": [[("oats", 1), ("banana", 1), ("milk_low", 1)], [("egg_boiled", 2), ("arabic_bread", 1), ("labneh", 1)],
                  [("foul", 1), ("arabic_bread", 1), ("tea_sugar", 1)], [("greek_yogurt", 1), ("dates", 1), ("almonds", 0.5)]],
    "lunch": [[("kabsa_chicken", 1), ("salad", 1)], [("chicken_breast", 1.5), ("rice_white", 1), ("salad", 1)],
              [("mandi_chicken", 0.75), ("laban", 1)], [("salmon", 1.5), ("rice_brown", 1), ("broccoli", 1)]],
    "dinner": [[("shawarma_chicken", 1)], [("lentil_soup", 1), ("fattoush", 1), ("arabic_bread", 0.5)],
               [("tuna", 1), ("bread_wheat", 2), ("cucumber", 1)], [("kofta", 1), ("tabbouleh", 1)]],
    "snack": [[("apple", 1)], [("dates", 1), ("arabic_coffee", 2)], [("whey", 1)], [("karak", 1)], [("almonds", 1)]],
}


def main():
    if os.environ.get("DATABASE_URL") or os.environ.get("QAWAM_ENV") == "production" or os.environ.get("RENDER") == "true":
        raise SystemExit("Demo seeding is local-only.")
    init_db()
    con = sqlite3.connect(DB_PATH)
    con.row_factory = sqlite3.Row
    old = con.execute("SELECT id FROM users WHERE email = ?", (EMAIL,)).fetchone()
    if old:
        for t in ("workout_sessions", "plans", "weight_logs", "water_logs", "food_logs", "chat_messages", "foods"):
            con.execute(f"DELETE FROM {t} WHERE user_id = ?", (old["id"],))
        con.execute("DELETE FROM users WHERE id = ?", (old["id"],))

    start_w, now_w = 84.0, 82.0
    user = {"name": "Demo User", "age": 24, "gender": "male", "height_cm": 175.0, "weight_kg": now_w,
            "fitness_level": "intermediate", "goal": "lose_weight", "target_weight_kg": 75.0}
    now = datetime.now()
    ts = lambda d, h=12, m=0: d.replace(hour=h, minute=m, second=0, microsecond=0).strftime("%Y-%m-%d %H:%M:%S")
    cur = con.execute(
        """INSERT INTO users (name, email, password_hash, age, gender, height_cm, weight_kg,
           fitness_level, goal, target_weight_kg, created_at, email_verified) VALUES (?,?,?,?,?,?,?,?,?,?,?,1)""",
        (user["name"], EMAIL, generate_password_hash("demo123"), user["age"], user["gender"],
         user["height_cm"], user["weight_kg"], user["fitness_level"], user["goal"],
         user["target_weight_kg"], ts(now - timedelta(days=22))))
    uid = cur.lastrowid
    plan = fitness.generate_plan(user)
    con.execute("INSERT INTO plans (user_id, plan_json, created_at) VALUES (?,?,?)",
                (uid, json.dumps(plan), ts(now)))

    random.seed(7)
    training = {d["weekday"]: d for d in plan["week"] if d["type"] == "training"}

    # ---- workouts (follow the plan's exercises for each training day)
    for back in range(21, 0, -1):
        day = now - timedelta(days=back)
        if day.weekday() not in training or (back > 8 and random.random() < 0.2):
            continue
        skill = 0.55 + (21 - back) * 0.018  # improves over time
        for i, ex in enumerate(training[day.weekday()]["exercises"]):
            key = ex["key"]
            total = ex["reps"] * ex["sets"] - random.randint(0, 3)
            correct = min(total, int(total * min(0.97, skill + random.uniform(-0.06, 0.06))))
            errs = {}
            for _ in range(total - correct):
                m = random.choice(ERROR_MSGS[key])
                errs[m] = errs.get(m, 0) + 1
            dur = random.randint(150, 330)
            con.execute(
                """INSERT INTO workout_sessions (user_id, exercise, total_reps, correct_reps, sets_done,
                   duration_sec, calories, form_score, errors_json, created_at) VALUES (?,?,?,?,?,?,?,?,?,?)""",
                (uid, key, total, correct, ex["sets"], dur, fitness.calories_burned(key, user["weight_kg"], dur),
                 round(correct / total * 100, 1), json.dumps(errs), ts(day, 19, 5 + i * 8)))

    # ---- weight: every 2-3 days, gentle downward trend with noise
    for back in range(21, -1, -1):
        if back % 3 and back != 0:
            continue
        w = start_w - (start_w - now_w) * (21 - back) / 21 + random.uniform(-0.3, 0.3)
        if back == 0:
            w = now_w
        d = (now - timedelta(days=back)).date().isoformat()
        con.execute("INSERT OR REPLACE INTO weight_logs (user_id, log_date, weight_kg, created_at) VALUES (?,?,?,?)",
                    (uid, d, round(w, 1), ts(now - timedelta(days=back), 7)))

    # ---- water and food for the last 10 days (today: breakfast + some water so far)
    goal_ml = fitness.daily_water_ml(user["weight_kg"])
    for back in range(10, -1, -1):
        day = now - timedelta(days=back)
        d = day.date().isoformat()
        limit = goal_ml * random.uniform(0.75, 1.15) if back else 1250
        got, h = 0, 8
        while got < limit:
            amt = random.choice([250, 250, 330, 500])
            con.execute("INSERT INTO water_logs (user_id, log_date, amount_ml, created_at) VALUES (?,?,?,?)",
                        (uid, d, amt, ts(day, min(h, 22), random.randint(0, 59))))
            got += amt
            h += 1
        meals = ["breakfast"] if back == 0 else ["breakfast", "lunch", "dinner", "snack", "snack"]
        for meal in meals:
            for fid, qty in random.choice(MEAL_PLAN[meal]):
                qty = qty * 1.3 if meal in ("lunch", "dinner") else qty  # realistic portions
                f = foods.FOOD_BY_ID[fid]
                con.execute(
                    """INSERT INTO food_logs (user_id, log_date, meal, name, quantity, calories, protein, carbs, fat,
                       source, created_at) VALUES (?,?,?,?,?,?,?,?,?,?,?)""",
                    (uid, d, meal, f["name"], f"{qty:g} × {f['serving']}", round(f["kcal"] * qty, 1),
                     round(f["protein"] * qty, 1), round(f["carbs"] * qty, 1), round(f["fat"] * qty, 1),
                     "database", ts(day, {"breakfast": 8, "lunch": 13, "dinner": 20, "snack": 17}[meal])))
    # a saved custom meal and a custom food (shows the "My foods" feature)
    items = [("egg_boiled", 2), ("arabic_bread", 1), ("labneh", 1), ("cucumber", 0.5)]
    tot = {k: round(sum(foods.FOOD_BY_ID[i][k] * q for i, q in items), 1) for k in ("kcal", "protein", "carbs", "fat")}
    foods.save_custom(con, uid, "meal", "My usual breakfast", f"1 meal ({len(items)} items)", tot,
                      items=[{"name": foods.FOOD_BY_ID[i]["name"], "qty": f"{q:g} × {foods.FOOD_BY_ID[i]['serving']}",
                              **{k: round(foods.FOOD_BY_ID[i][k] * q, 1) for k in ("kcal", "protein", "carbs", "fat")}} for i, q in items],
                      now=ts(now))
    foods.save_custom(con, uid, "custom", "Mom's chicken soup", "1 bowl", {"kcal": 220, "protein": 18, "carbs": 20, "fat": 7}, now=ts(now))
    con.commit()
    con.close()
    print("Demo user ready: demo@qawam.app / demo123")


if __name__ == "__main__":
    main()
