"""
Qawam - food database.

Three sources, all stored in the SQLite `foods` table and searched together:
1. Built-in Saudi / Arabic and everyday foods (this file) - per serving, with Arabic names.
2. USDA FoodData Central (SR Legacy) generic foods - data/usda_foods.csv, per 100 g
   (6,600+ foods; alcohol and pork items removed). Compiled by TempoLife, CC-BY-4.0.
3. The user's own foods and meals (created in the Nutrition page) - saved for future searches.

Values are per one serving and are approximate, based on USDA FoodData Central
and typical restaurant / home portions. Users can always enter their own values
manually or scan a barcode (Open Food Facts) for packaged foods.

Fields: id, name, ar (Arabic name, used for search), serving (label), grams, kcal, protein, carbs, fat
"""

FOODS = [
    # ---- Saudi / Arabic
    ("dates", "Dates", "تمر", "3 pieces", 24, 67, 0.6, 18, 0.1),
    ("kabsa_chicken", "Chicken kabsa", "كبسة دجاج", "1 plate", 350, 600, 35, 70, 18),
    ("mandi_chicken", "Chicken mandi", "مندي دجاج", "1 plate", 400, 700, 45, 75, 22),
    ("jareesh", "Jareesh", "جريش", "1 cup", 250, 280, 10, 40, 9),
    ("saleeg", "Saleeg", "سليق", "1 cup", 250, 330, 15, 42, 11),
    ("mutabbaq", "Mutabbaq (meat)", "مطبق", "1 piece", 150, 400, 14, 35, 23),
    ("samboosa", "Samboosa (cheese)", "سمبوسة", "1 piece", 40, 120, 3, 11, 7),
    ("shawarma_chicken", "Chicken shawarma sandwich", "شاورما دجاج", "1 sandwich", 250, 520, 30, 45, 24),
    ("falafel", "Falafel", "فلافل", "3 pieces", 51, 170, 7, 16, 9),
    ("foul", "Foul medames", "فول", "1 cup", 250, 300, 15, 40, 9),
    ("hummus", "Hummus", "حمص", "2 tbsp", 30, 50, 2.4, 4.3, 2.9),
    ("arabic_bread", "Arabic bread (pita)", "خبز عربي", "1 medium", 60, 165, 5.5, 33, 0.7),
    ("tamees", "Tamees bread", "تميس", "1 piece", 120, 330, 10, 62, 4),
    ("laban", "Laban (full fat)", "لبن", "1 cup", 240, 145, 8, 11, 8),
    ("labneh", "Labneh", "لبنة", "2 tbsp", 30, 55, 2, 1.5, 4.5),
    ("arabic_coffee", "Arabic coffee (qahwa)", "قهوة عربية", "1 cup", 50, 2, 0.1, 0.3, 0),
    ("karak", "Karak tea", "شاي كرك", "1 cup", 200, 140, 3, 22, 4),
    ("tea_sugar", "Tea with sugar", "شاي بالسكر", "1 cup", 200, 35, 0, 9, 0),
    ("lentil_soup", "Lentil soup", "شوربة عدس", "1 cup", 250, 180, 11, 28, 3),
    ("kofta", "Grilled kofta", "كفتة مشوية", "2 skewers", 120, 300, 22, 3, 22),
    ("tabbouleh", "Tabbouleh", "تبولة", "1 cup", 160, 190, 3, 14, 14),
    ("fattoush", "Fattoush", "فتوش", "1 cup", 120, 110, 2, 10, 7),
    ("kunafa", "Kunafa", "كنافة", "1 piece", 100, 380, 7, 45, 19),
    ("basbousa", "Basbousa", "بسبوسة", "1 piece", 60, 220, 3, 35, 8),
    ("luqaimat", "Luqaimat", "لقيمات", "5 pieces", 75, 260, 3, 38, 11),
    # ---- Protein
    ("egg_boiled", "Egg, boiled", "بيض مسلوق", "1 large", 50, 78, 6.3, 0.6, 5.3),
    ("egg_fried", "Egg, fried", "بيض مقلي", "1 large", 46, 90, 6.3, 0.4, 7),
    ("chicken_breast", "Chicken breast, grilled", "صدر دجاج مشوي", "100 g", 100, 165, 31, 0, 3.6),
    ("beef_steak", "Beef steak, grilled", "ستيك لحم", "100 g", 100, 250, 26, 0, 15),
    ("lamb", "Lamb, cooked", "لحم غنم", "100 g", 100, 290, 25, 0, 21),
    ("salmon", "Salmon, baked", "سلمون", "100 g", 100, 206, 22, 0, 12),
    ("hamour", "Hamour fish, grilled", "سمك هامور", "100 g", 100, 120, 25, 0, 1.5),
    ("tuna", "Tuna, canned in water", "تونة", "100 g", 100, 116, 26, 0, 1),
    ("whey", "Whey protein shake (water)", "بروتين واي", "1 scoop", 30, 120, 24, 3, 1.5),
    # ---- Dairy
    ("greek_yogurt", "Greek yogurt, plain non-fat", "زبادي يوناني", "1 cup", 170, 100, 17, 6, 0.7),
    ("milk_low", "Milk, low fat", "حليب قليل الدسم", "1 cup", 244, 102, 8, 12, 2.4),
    ("milk_full", "Milk, full fat", "حليب كامل الدسم", "1 cup", 244, 149, 8, 12, 8),
    ("cheddar", "Cheddar cheese", "جبنة شيدر", "1 slice", 28, 113, 7, 0.4, 9.3),
    ("feta", "White cheese (feta)", "جبنة بيضاء", "30 g", 30, 75, 4, 1.2, 6),
    # ---- Carbs
    ("oats", "Oats (dry)", "شوفان", "1/2 cup", 40, 150, 5, 27, 2.5),
    ("rice_white", "White rice, cooked", "أرز أبيض", "1 cup", 158, 205, 4.3, 45, 0.4),
    ("rice_brown", "Brown rice, cooked", "أرز بني", "1 cup", 195, 218, 5, 45, 1.8),
    ("pasta", "Pasta, cooked", "مكرونة", "1 cup", 140, 220, 8, 43, 1.3),
    ("bread_wheat", "Whole wheat bread", "خبز بر", "1 slice", 32, 80, 4, 14, 1),
    ("bread_white", "White bread (toast)", "توست أبيض", "1 slice", 25, 67, 2, 13, 0.8),
    ("potato", "Potato, baked", "بطاطس مشوية", "1 medium", 173, 161, 4.3, 37, 0.2),
    ("lentils", "Lentils, cooked", "عدس مطبوخ", "1 cup", 198, 230, 18, 40, 0.8),
    ("chickpeas", "Chickpeas, cooked", "حمص حب", "1 cup", 164, 269, 14.5, 45, 4.2),
    # ---- Fruit & veg
    ("banana", "Banana", "موز", "1 medium", 118, 105, 1.3, 27, 0.4),
    ("apple", "Apple", "تفاح", "1 medium", 182, 95, 0.5, 25, 0.3),
    ("orange", "Orange", "برتقال", "1 medium", 131, 62, 1.2, 15, 0.2),
    ("grapes", "Grapes", "عنب", "1 cup", 151, 104, 1.1, 27, 0.2),
    ("watermelon", "Watermelon", "بطيخ", "1 cup", 152, 46, 0.9, 11.5, 0.2),
    ("mango", "Mango", "مانجو", "1 cup", 165, 99, 1.4, 25, 0.6),
    ("avocado", "Avocado", "أفوكادو", "1/2 fruit", 100, 160, 2, 8.5, 14.7),
    ("salad", "Green salad (no dressing)", "سلطة خضراء", "1 bowl", 100, 20, 1, 4, 0.2),
    ("broccoli", "Broccoli", "بروكلي", "1 cup", 91, 31, 2.5, 6, 0.3),
    ("cucumber", "Cucumber", "خيار", "1 medium", 200, 30, 1.3, 7, 0.2),
    # ---- Fats & snacks
    ("almonds", "Almonds", "لوز", "28 g", 28, 164, 6, 6, 14),
    ("peanut_butter", "Peanut butter", "زبدة فول سوداني", "2 tbsp", 32, 190, 7, 7, 16),
    ("olive_oil", "Olive oil", "زيت زيتون", "1 tbsp", 13.5, 119, 0, 0, 13.5),
    ("dark_chocolate", "Dark chocolate", "شوكولاتة داكنة", "20 g", 20, 120, 1.6, 9, 8.5),
    ("granola_bar", "Granola bar", "جرانولا بار", "1 bar", 25, 120, 2, 17, 5),
    ("honey", "Honey", "عسل", "1 tbsp", 21, 64, 0.1, 17, 0),
    # ---- Fast food & drinks
    ("burger", "Burger (fast food)", "برجر", "1 burger", 220, 540, 25, 40, 29),
    ("fries", "French fries", "بطاطس مقلية", "medium", 117, 365, 4, 48, 17),
    ("pizza", "Pizza, cheese", "بيتزا", "1 slice", 107, 285, 12, 36, 10),
    ("broast", "Broasted chicken", "بروستد", "2 pieces", 250, 650, 45, 25, 40),
    ("cola", "Cola soft drink", "مشروب غازي", "1 can", 355, 140, 0, 39, 0),
    ("orange_juice", "Orange juice", "عصير برتقال", "1 cup", 248, 112, 1.7, 26, 0.5),
    ("latte", "Latte (whole milk)", "لاتيه", "medium", 350, 180, 10, 15, 9),
    ("black_coffee", "Black coffee", "قهوة سوداء", "1 cup", 240, 2, 0.3, 0, 0),
]

FIELDS = ("id", "name", "ar", "serving", "grams", "kcal", "protein", "carbs", "fat")
FOOD_LIST = [dict(zip(FIELDS, f)) for f in FOODS]
FOOD_BY_ID = {f["id"]: f for f in FOOD_LIST}


def search(query, limit=12):
    """Search only the built-in Saudi/common list (no database needed)."""
    q = (query or "").strip().lower()
    if not q:
        return FOOD_LIST[:limit]
    starts, contains = [], []
    for f in FOOD_LIST:
        name = f["name"].lower()
        if name.startswith(q) or f["ar"].startswith(q):
            starts.append(f)
        elif q in name or q in f["ar"]:
            contains.append(f)
    return (starts + contains)[:limit]


# ---------------------------------------------------------------- SQLite-backed database
import csv
import json
import os
import re

USDA_CSV = os.path.join(os.path.dirname(os.path.abspath(__file__)), "data", "usda_foods.csv")


def _version():
    size = os.path.getsize(USDA_CSV) if os.path.exists(USDA_CSV) else 0
    return f"v3-{len(FOODS)}-{sum(int(f[5]) for f in FOODS)}-{size}"


def load_builtin(con):
    """(Re)load built-in foods into the `foods` table when the data version changes."""
    row = con.execute("SELECT value FROM meta WHERE key='foods_version'").fetchone()
    if row and row[0] == _version():
        return
    con.execute("DELETE FROM foods WHERE user_id IS NULL")
    con.executemany(
        """INSERT INTO foods (user_id, kind, name, name_ar, category, serving, grams, unit, kcal, protein, carbs, fat)
           VALUES (NULL, 'local', ?, ?, 'Saudi & common', ?, ?, 'serving', ?, ?, ?, ?)""",
        [(f["name"], f["ar"], f["serving"], f["grams"], f["kcal"], f["protein"], f["carbs"], f["fat"]) for f in FOOD_LIST])
    if os.path.exists(USDA_CSV):
        with open(USDA_CSV, encoding="utf-8") as fh:
            rows = [(r["name"], r["category"], float(r["kcal_100g"]), float(r["protein_100g"]),
                     float(r["carbs_100g"]), float(r["fat_100g"])) for r in csv.DictReader(fh)]
        con.executemany(
            """INSERT INTO foods (user_id, kind, name, category, serving, grams, unit, kcal, protein, carbs, fat)
               VALUES (NULL, 'usda', ?, ?, '100 g', 100, 'g', ?, ?, ?, ?)""", rows)
    con.execute("INSERT INTO meta (key, value) VALUES ('foods_version', ?) ON CONFLICT(key) DO UPDATE SET value=excluded.value", (_version(),))


def _row(r):
    return {"id": r["id"], "kind": r["kind"], "name": r["name"], "ar": r["name_ar"] or "", "category": r["category"] or "",
            "serving": r["serving"], "grams": r["grams"], "unit": r["unit"], "kcal": round(r["kcal"], 1),
            "protein": round(r["protein"], 1), "carbs": round(r["carbs"], 1), "fat": round(r["fat"], 1)}


def search_db(db, user_id, query, limit=30):
    """Searches the user's foods/meals, the Saudi/common list and USDA. Every word must match."""
    tokens = [t for t in re.split(r"[\s,]+", (query or "").strip().lower()) if t][:6]
    if not tokens:
        mine = db.execute("SELECT * FROM foods WHERE user_id=? ORDER BY id DESC LIMIT 10", (user_id,)).fetchall()
        local = db.execute("SELECT * FROM foods WHERE user_id IS NULL AND kind='local' ORDER BY id LIMIT 12").fetchall()
        return [_row(r) for r in list(mine) + list(local)]

    def where(arabic):
        parts, args = [], []
        for t in tokens:
            if arabic:
                parts.append("(lower(name) LIKE ? OR name_ar LIKE ?)")
                args += [f"%{t}%", f"%{t}%"]
            else:
                parts.append("lower(name) LIKE ?")
                args.append(f"%{t}%")
        return " AND ".join(parts), args

    w, a = where(True)
    mine = db.execute(f"SELECT * FROM foods WHERE user_id=? AND {w} ORDER BY kind DESC, name LIMIT 10", [user_id] + a).fetchall()
    local = db.execute(f"SELECT * FROM foods WHERE user_id IS NULL AND kind='local' AND {w} LIMIT 12", a).fetchall()
    w2, a2 = where(False)
    usda = db.execute(f"SELECT * FROM foods WHERE user_id IS NULL AND kind='usda' AND {w2} LIMIT 400", a2).fetchall()
    t0 = tokens[0]

    word = re.compile(rf"\b{re.escape(t0)}(s|es)?\b")

    def rank(r):  # whole-word match in the main name first, then simpler (shorter) names
        n = r["name"].lower()
        first = n.split(",")[0]
        return (0 if word.search(first) else 1 if word.search(n) else 2, n.count(","), len(n))

    usda = sorted(usda, key=rank)[: max(0, limit - len(mine) - len(local))]
    return [_row(r) for r in list(mine) + list(local) + list(usda)]


def save_custom(db, user_id, kind, name, serving, totals, items=None, now=None):
    """Create or update (same name) one of the user's own foods / meals. Values are per serving."""
    existing = db.execute("SELECT id FROM foods WHERE user_id=? AND kind=? AND lower(name)=lower(?)",
                          (user_id, kind, name)).fetchone()
    vals = (serving, totals["kcal"], totals["protein"], totals["carbs"], totals["fat"],
            json.dumps(items, ensure_ascii=False) if items else None)
    if existing:
        db.execute("UPDATE foods SET serving=?, kcal=?, protein=?, carbs=?, fat=?, items_json=? WHERE id=?",
                   vals + (existing["id"],))
        return existing["id"]
    cur = db.execute("""INSERT INTO foods (user_id, kind, name, category, serving, unit, kcal, protein, carbs, fat,
                        items_json, created_at) VALUES (?,?,?,?,?, 'serving', ?,?,?,?,?,?)""",
                     (user_id, kind, name, "My meals" if kind == "meal" else "My foods") + vals + (now,))
    return cur.lastrowid
