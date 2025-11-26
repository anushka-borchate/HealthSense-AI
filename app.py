from flask import Flask, request, render_template, redirect, url_for, session, flash
import mysql.connector 
from datetime import datetime
from werkzeug.security import generate_password_hash, check_password_hash
import requests 

app = Flask(__name__)
app.secret_key = "efd21fbf94ae45ae5768e676597ad13c7e99089300aac562a9a1130bd5fc2fcc"  

API_KEY = "919331e10d4f4720979461e9a04c566c"

# ---------------- Database ----------------
def get_db_connection():
    return mysql.connector.connect(
        host="localhost",
        user="root",
        password="Ruta@2005",  
        
        database="healthsense"
    )
# ---------------- Authentication ----------------
@app.route("/signup", methods=["GET", "POST"])
def signup():
    if request.method == "POST":
        username = request.form["username"].strip()
        password = request.form["password"].strip()

        if not username or not password:
            flash("Username and password cannot be empty", "danger")
            return redirect(url_for("signup"))

        hashed_password = generate_password_hash(password)

        conn = get_db_connection()
        cur = conn.cursor()
        try:
            cur.execute(
                "INSERT INTO users (username, password) VALUES (%s, %s)",
                (username, hashed_password)
            )
            conn.commit()
            flash("Signup successful! Please log in.", "success")
            return redirect(url_for("login"))
        except mysql.connector.Error as e:
            if e.errno == 1062:  # Duplicate entry
                flash("Username already exists!", "danger")
            else:
                flash(f"Database error: {e}", "danger")
        finally:
            cur.close()
            conn.close()
    return render_template("signup.html")

@app.route("/login", methods=["GET", "POST"])
def login():
    if request.method == "POST":
        username = request.form["username"].strip()
        password = request.form["password"].strip()

        conn = get_db_connection()
        cur = conn.cursor(dictionary=True)
        cur.execute("SELECT * FROM users WHERE username=%s", (username,))
        user = cur.fetchone()
        cur.close()
        conn.close()

        if user and check_password_hash(user["password"], password):
            session["user_id"] = user["id"]
            session["username"] = user["username"]
            flash("Login successful!", "success")
            return redirect(url_for("index"))
        else:
            flash("Invalid username or password!", "danger")
    return render_template("login.html")

@app.route("/logout")
def logout():
    session.clear()
    flash("Logged out successfully.", "info")
    return redirect(url_for("index"))

# ---------------- Dashboard ----------------
@app.route("/")
def index():
    username = session.get("username", "Guest")

    # ⚡No. daily challenges fetched from DB here
    notifications = []  

    return render_template("index.html", username=username, notifications=notifications)

# ---------------- Pantry ----------------

@app.route("/inventory", methods=["GET", "POST"])
def inventory():
    conn = get_db_connection()
    cur = conn.cursor(dictionary=True)

    if request.method == "POST":
        name = request.form["name"]
        amount = request.form["amount"]
        unit = request.form["unit"]
        expires_on = request.form["expires_on"]

        # --- Default placeholder ---
        image_url = f"https://via.placeholder.com/100?text={name}"

        # --- Try fetching from Spoonacular ---
        try:
            url = f"https://api.spoonacular.com/food/ingredients/search?query={name}&apiKey={API_KEY}"
            res = requests.get(url).json()
            if res.get("results"):
                image_name = res["results"][0]["image"]  # e.g. "apple.jpg"
                image_url = f"https://spoonacular.com/cdn/ingredients_100x100/{image_name}"
        except Exception as e:
            print("Image fetch error:", e)

        # --- Save to DB ---
        cur.execute(
            "INSERT INTO inventory (name, amount, unit, expires_on, image_url) VALUES (%s, %s, %s, %s, %s)",
            (name, amount, unit, expires_on, image_url),
        )
        conn.commit()

    cur.execute("SELECT * FROM inventory")
    items = cur.fetchall()
    conn.close()
    return render_template("inventory.html", items=items)

@app.route("/delete/<int:item_id>", methods=["POST"])
def delete_item(item_id):
    conn = get_db_connection()
    cur = conn.cursor()
    cur.execute("DELETE FROM inventory WHERE id=%s", (item_id,))
    conn.commit()
    conn.close()
    return redirect(url_for("inventory"))

@app.route("/edit/<int:item_id>", methods=["GET", "POST"])
def edit_item(item_id):
    conn = get_db_connection()
    cur = conn.cursor(dictionary=True)

    if request.method == "POST":
        name = request.form["name"]
        amount = request.form["amount"]
        unit = request.form["unit"]
        expires_on = request.form["expires_on"]

        # --- Default placeholder ---
        image_url = f"https://via.placeholder.com/100?text={name}"

        # --- Try fetching from Spoonacular ---
        try:
            url = f"https://api.spoonacular.com/food/ingredients/search?query={name}&apiKey={API_KEY}"
            res = requests.get(url).json()
            if res.get("results"):
                img_name = res["results"][0]["image"]
                image_url = f"https://spoonacular.com/cdn/ingredients_100x100/{img_name}"
        except Exception as e:
            print("Image fetch error:", e)

        cur.execute(
            "UPDATE inventory SET name=%s, amount=%s, unit=%s, expires_on=%s, image_url=%s WHERE id=%s",
            (name, amount, unit, expires_on, image_url, item_id),
        )
        conn.commit()
        conn.close()
        return redirect(url_for("inventory"))

    cur.execute("SELECT * FROM inventory WHERE id=%s", (item_id,))
    item = cur.fetchone()
    conn.close()
    return render_template("edit_item.html", item=item)

# ---------------- Meal Plans ----------------
@app.route("/mealplans", methods=["GET", "POST"])
def mealplans():
    conn = get_db_connection()
    cur = conn.cursor(dictionary=True)
    cur.execute("SELECT name FROM inventory")
    pantry_items = [row["name"].lower() for row in cur.fetchall()]
    conn.close()

    recipes = []

    if request.method == "POST":
        goal = request.form.get("goal")
        condition = request.form.get("condition")
        diet = request.form.get("diet")  # veg / nonveg / vegan

        # Create base ingredient list from pantry
        if pantry_items:
            query = ",".join(pantry_items)
        else:
            query = ""

        # 🔹 Add diet-based ingredients for better results
        if diet == "veg":
            query += ",paneer,tofu,beans,vegetables,dal"
        elif diet == "vegan":
            query += ",tofu,beans,fruits,vegetables,nuts"
        elif diet == "nonveg":
            query += ",chicken,fish,egg,meat"

        # 🔹 Spoonacular API - Find recipes based on ingredients
        url = f"https://api.spoonacular.com/recipes/findByIngredients?ingredients={query}&number=6&apiKey={API_KEY}"

        response = requests.get(url)
        if response.status_code == 200:
            recipes = response.json()
            print(f"✅ Loaded {len(recipes)} recipes for diet: {diet}")
        else:
            print("❌ Spoonacular error:", response.text)

    return render_template("mealplans.html", pantry=pantry_items, recipes=recipes)



# ---------------- Zero Waste ----------------
@app.route("/zerowaste")
def zerowaste():
    conn = get_db_connection()
    cur = conn.cursor(dictionary=True)
    cur.execute(
        "SELECT id, name, amount, unit, expires_on, image_url FROM inventory ORDER BY (expires_on IS NULL), expires_on ASC"
    )
    rows = cur.fetchall()
    conn.close()

    today = datetime.today().date()
    items, notifications = [], []

    for row in rows:
        exp = row["expires_on"]
        urgency, days_left = "none", None
        if exp:
            if isinstance(exp, datetime):
                exp = exp.date()
            days_left = (exp - today).days
            urgency = "critical" if days_left <= 1 else "soon" if days_left <= 3 else "ok"
            if days_left <= 3:
                when = "today" if days_left == 0 else f"in {days_left} day(s)"
                notifications.append(f"{row['name']} expires {when} (on {exp:%Y-%m-%d}).")
            exp_str = exp.strftime("%Y-%m-%d")
        else:
            exp_str = "—"

        # ✅ Use stored image (no extra API calls)
        items.append({
            **row,
            "expires_on": exp_str,
            "urgency": urgency,
            "days_left": days_left,
            "image_url": row["image_url"] or f"https://via.placeholder.com/100?text={row['name']}"
        })

    return render_template("zerowaste.html", items=items, notifications=notifications)

# ---------------- BMI Calculator ----------------
@app.route("/bmi", methods=["GET", "POST"])
def bmi():
    result = None
    if request.method == "POST":
        try:
            # Get height in feet and inches
            feet = float(request.form.get("height_feet", 0))
            inches = float(request.form.get("height_inches", 0))
            weight = float(request.form.get("weight", 0))

            # Convert height to centimeters (for your existing formula)
            total_inches = (feet * 12) + inches
            height_cm = total_inches * 2.54  # 1 inch = 2.54 cm

            # Calculate BMI (weight / height in meters²)
            bmi_value = round(weight / ((height_cm / 100) ** 2), 2)

            # Determine BMI status
            if bmi_value < 18.5:
                status = "Underweight"
            elif 18.5 <= bmi_value < 24.9:
                status = "Normal"
            elif 25 <= bmi_value < 29.9:
                status = "Overweight"
            else:
                status = "Obese"

            # Save record to DB if user logged in
            if "user_id" in session:
                conn = get_db_connection()
                cur = conn.cursor()
                cur.execute(
                    "INSERT INTO bmi_records (user_id, height, weight, bmi) VALUES (%s, %s, %s, %s)",
                    (session["user_id"], height_cm, weight, bmi_value)
                )
                conn.commit()
                conn.close()

            result = {"bmi": bmi_value, "status": status}

        except Exception as e:
            flash("Invalid input! Please enter valid numbers for height and weight.", "error")

    return render_template("bmi.html", result=result)


# ---------------- Profile ----------------
@app.route("/profile", methods=["GET", "POST"])
def profile():
    if "user_id" not in session:
        flash("Please login to access your profile", "danger")
        return redirect(url_for("login"))

    conn = get_db_connection()
    cursor = conn.cursor(dictionary=True)
    user_id = session["user_id"]

    if request.method == "POST":
        age = request.form.get("age")
        gender = request.form.get("gender")
        weight = request.form.get("weight")
        height = request.form.get("height")

        cursor.execute("""
            UPDATE users
            SET age=%s, gender=%s, weight=%s, height=%s
            WHERE id=%s
        """, (age, gender, weight, height, user_id))
        conn.commit()
        flash("Profile updated successfully!", "success")

    cursor.execute("SELECT * FROM users WHERE id=%s", (user_id,))
    user = cursor.fetchone()
    cursor.close()
    conn.close()

    return render_template("profile.html", user=user)

# ---------------- Daily Healthy Challenges ----------------
@app.route("/challenges", methods=["GET", "POST"])
def challenges():
    conn = get_db_connection()
    cur = conn.cursor(dictionary=True)

    if request.method == "POST":
        challenge_text = request.form["challenge_text"]
        target_value = int(request.form["target_value"])
        unit = request.form["unit"]

        # Insert challenge into DB
        cur.execute(
            "INSERT INTO challenges (challenge_text, target_value, unit) VALUES (%s, %s, %s)",
            (challenge_text, target_value, unit)
        )
        conn.commit()

#--------Fetch all challenges (latest first)--------
    cur.execute("SELECT * FROM challenges ORDER BY created_on DESC")
    all_challenges = cur.fetchall()
    conn.close()
    return render_template("challenges.html", challenges=all_challenges)


@app.route("/recipes")
def recipes():
    url = f"https://api.spoonacular.com/recipes/random?number=6&apiKey={API_KEY}"
    response = requests.get(url)
    data = response.json()
    return render_template("recipes.html", recipes=data["recipes"])
#------------Food to eat--------------------
@app.route("/reduce_waste")
def reduce_waste():
    conn = get_db_connection()
    cur = conn.cursor(dictionary=True)

    today = datetime.today().date()
    cur.execute("SELECT name, expires_on FROM inventory WHERE expires_on IS NOT NULL")
    items = cur.fetchall()
    conn.close()

    expiring_items = []
    for item in items:
        exp = item["expires_on"]
        if isinstance(exp, datetime):
            exp = exp.date()
        days_left = (exp - today).days
        if days_left <= 3:
            expiring_items.append(item["name"])

    recipes = []
    if expiring_items:
        query = ",".join(expiring_items)
        url = f"https://api.spoonacular.com/recipes/findByIngredients?ingredients={query}&number=5&apiKey={API_KEY}"
        response = requests.get(url)
        if response.status_code == 200:
            recipes = response.json()

    return render_template("reduce_waste.html", expiring_items=expiring_items, recipes=recipes)
# ---------------- First Aid Tips & Tricks ----------------
all_tips = [

{"title": "Burns (chemical)", "tip": "Flush with large amounts of water for at least 20 minutes and remove contaminated clothing. Seek emergency care and follow local poison-control guidance."},
{"title": "Eye irritation/foreign body", "tip": "Do not rub. Rinse the eye with clean water or saline for several minutes. Seek medical care if pain or vision problems persist."},
{"title": "Eye chemical splash", "tip": "Irrigate immediately with clean water for at least 15-20 minutes while keeping the eyelids open; seek urgent ophthalmic care."},
{"title": "Bee/wasp sting", "tip": "Remove stinger if visible (scrape it off), clean area, apply cold pack and antihistamine if mild. Seek emergency care for signs of anaphylaxis."},
{"title": "Allergic reaction (mild)", "tip": "Antihistamines and removal of the trigger usually help. Monitor closely in case of escalation."},
{"title": "Anaphylaxis", "tip": "Emergency: inject epinephrine immediately if available and call emergency services. Lay the person down with legs elevated and monitor breathing."},
{"title": "Seizure", "tip": "Keep the person safe — remove nearby hazards, cushion their head, do NOT restrain, and time the seizure. Call emergency services if seizure lasts >5 minutes or repeats."},
{"title": "Fainting (syncope)", "tip": "Lay the person flat and raise the legs, loosen tight clothing, check airway and breathing. If they do not recover promptly, seek medical help."},
{"title": "Poisoning (suspected)", "tip": "Call your local poison control center immediately. Do NOT induce vomiting unless advised by professionals."},
{"title": "Insect bite — swelling", "tip": "Clean area, apply cold pack and elevation. Consider antihistamines for itching or swelling; seek care for spreading redness or systemic signs."},
{"title": "Dog/cat bite", "tip": "Clean wound thoroughly and seek medical attention for possible infection and rabies risk; update tetanus if needed."},
{"title": "Nail puncture", "tip": "Clean the wound, seek medical advice for tetanus prophylaxis and possible infection; large/deep punctures may need professional care."},
{"title": "Chest pain (possible heart attack)", "tip": "Call emergency services immediately. Keep the person calm, have them rest; if trained and aspirin is appropriate, administer per local guidance."},
{"title": "Shortness of breath", "tip": "Sit the person upright, loosen tight clothing, assist with inhaler if they have one, and call emergency services for severe or sudden breathing trouble."},
{"title": "Stroke signs (FAST)", "tip": "Recognize FAST — Face drooping, Arm weakness, Speech difficulty, Time to call emergency services immediately."},
{"title": "High fever (child/adult)", "tip": "For fever, keep hydrated and rest; use paracetamol/ibuprofen per dosing guidance. Seek medical attention for very high or persistent fever or altered consciousness."},
{"title": "Diabetic emergency (hypoglycemia)", "tip": "If conscious and able, give fast-acting sugar (juice, glucose gel). If unconscious, do not give oral intake and call emergency services."},
{"title": "Diabetic emergency (hyperglycemia)", "tip": "Encourage fluids, monitor; seek medical care if moderate-severe or ketone symptoms (nausea, vomiting, fruity breath) present."},
{"title": "Cuts with heavy bleeding", "tip": "Apply direct firm pressure, elevate the limb if possible, and seek urgent medical attention. Use a tourniquet only if trained and as a last resort."},
{"title": "Puncture wound (risk of infection)", "tip": "Do not squeeze; clean gently and seek advice regarding tetanus and wound care if deep or contaminated."},
{"title": "Foreign object in ear", "tip": "Do not probe. If seen and easily removable (e.g., visible insect), gently remove with appropriate tools if trained; otherwise see healthcare provider."},
{"title": "Nasal foreign body (child)", "tip": "Do not probe. Encourage the child to breathe through mouth; refer to medical care if object cannot be dislodged or there is breathing difficulty."},
{"title": "Head injury (minor)", "tip": "If alert and no confusion, observe for 24–48 hours for vomiting, drowsiness, worsening headache. Seek immediate care for loss of consciousness, vomiting, or focal deficits."},
{"title": "Concussion (suspected)", "tip": "Rest cognitive and physical activities, seek medical assessment and follow local return-to-activity guidance."},
{"title": "Spray/chemical inhalation", "tip": "Move person to fresh air immediately; if breathing difficulty, seek emergency care and inform responders about the chemical if known."},
{"title": "Poison ivy/plant dermatitis", "tip": "Wash the area with soap and water, avoid scratching, use topical corticosteroids or antihistamines for itch; seek care for severe reactions."},
{"title": "Blisters (small)", "tip": "Keep clean and intact if possible; cover with a sterile dressing. Drain only if large and painful using sterile technique or professional care."},
{"title": "Sprained ankle swelling", "tip": "Follow RICE and seek assessment if severe pain or inability to bear weight."},
{"title": "Back strain", "tip": "Rest, apply heat after 48 hours, gentle movement as tolerated, and analgesics as needed. Seek care for neurological symptoms."},
{"title": "Eye bleeding/trauma", "tip": "Do not apply pressure to the eyeball; shield the eye (cup) and seek urgent ophthalmic care."},
{"title": "Severe allergic swelling (airway risk)", "tip": "Treat as anaphylaxis — epinephrine and emergency services immediately."},
{"title": "Difficulty swallowing", "tip": "Consider allergic causes or obstruction; seek urgent evaluation, especially if drooling or breathing difficulty."},
{"title": "Croup (child noisy breathing)", "tip": "Calm environment, cool mist or cold air may help; seek urgent care if stridor at rest or respiratory distress."},
{"title": "Asthma attack", "tip": "Sit upright, use reliever inhaler (e.g., salbutamol) via spacer if available; call emergency services if poor response or severe distress."},
{"title": "Alcohol poisoning (severe)", "tip": "Call emergency services; monitor breathing and keep airway clear. Do not leave the person alone and avoid giving stimulants."},
{"title": "Drug overdose (suspected)", "tip": "Call emergency services immediately. Provide information about substances taken; if opioid overdose suspected, administer naloxone if available and trained."},
{"title": "Eye irritation from contact lens", "tip": "Remove lens and rinse eye with saline; seek ophthalmic care if pain or vision issues persist."},
{"title": "Heat cramps", "tip": "Rest, move to cool place, rehydrate with electrolyte-containing fluids and stretch the affected muscles gently."},
{"title": "Spray/splash chemical on skin", "tip": "Rinse with water for 15–20 minutes and remove contaminated clothing; seek immediate medical help for strong corrosives."},
{"title": "Electric shock", "tip": "Ensure scene safety — turn off power if possible. Check responsiveness and breathing; call emergency services. Treat burns and monitor for cardiac issues."},
{"title": "Workplace eye foreign body", "tip": "Rinse the eye and seek professional assessment if particle embedded or vision affected."},

]

@app.route("/firstaid")
def firstaid():
    q = request.args.get('q', '').strip().lower()

    if q:
        filtered = [t for t in all_tips if q in t['title'].lower() or q in t['tip'].lower()]
    else:
        filtered = all_tips

    # Pass both the filtered list and the full list for client-side search UI
    return render_template(
        "firstaid.html",
        tips=filtered,
        all_tips=all_tips,
        query=q
    )
if __name__ == "__main__":
    app.run(debug=True)
