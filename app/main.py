from fastapi import FastAPI, HTTPException, Response, Request
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field
from typing import Optional, List
from pathlib import Path
import os, json, uuid, base64, urllib.request, urllib.error
import psycopg
from psycopg.rows import dict_row
from psycopg.errors import UniqueViolation
from pwdlib import PasswordHash
import jwt
from datetime import datetime, date, timedelta

ROOT = Path(__file__).resolve().parent
DATABASE_URL = os.environ.get("DATABASE_URL")
JWT_SECRET = os.environ.get("JWT_SECRET")
AUTH_COOKIE = "uh_session"
password_hash = PasswordHash.recommended()
STATIC = ROOT / "static"

app = FastAPI(title="UrbanHarvest India API", version="0.2.0",
              description="Browser MVP API for household food-growing plans.")
app.mount("/static", StaticFiles(directory=STATIC), name="static")

class DatabaseConnection:
    """Small compatibility layer so the existing parameterized queries work with psycopg."""
    def __init__(self, connection):
        self.connection = connection

    def execute(self, query, params=()):
        return self.connection.execute(query.replace("?", "%s"), params)

    def __enter__(self):
        return self

    def __exit__(self, exc_type, exc_value, traceback):
        self.connection.__exit__(exc_type, exc_value, traceback)
        self.connection.close()

def db():
    if not DATABASE_URL:
        raise RuntimeError("DATABASE_URL is not configured. Add the Neon connection string in Render Environment.")
    return DatabaseConnection(psycopg.connect(DATABASE_URL, row_factory=dict_row))

def init_db():
    with db() as con:
        con.execute("""CREATE TABLE IF NOT EXISTS users (
            id TEXT PRIMARY KEY,
            email TEXT NOT NULL UNIQUE,
            password_hash TEXT NOT NULL,
            created_at TEXT NOT NULL
        )""")
        con.execute("""CREATE TABLE IF NOT EXISTS gardens (
            id TEXT PRIMARY KEY, name TEXT, city TEXT, pin_code TEXT, area_sqft DOUBLE PRECISION,
            space_type TEXT, sunlight TEXT, water TEXT, electricity TEXT,
            household_size INTEGER, budget DOUBLE PRECISION, daily_minutes INTEGER,
            preferences TEXT, equipment TEXT, created_at TEXT, plan_json TEXT
        )""")
        con.execute("""CREATE TABLE IF NOT EXISTS tasks (
            id TEXT PRIMARY KEY, garden_id TEXT REFERENCES gardens(id), title TEXT, due_date TEXT,
            category TEXT, done INTEGER DEFAULT 0
        )""")
        con.execute("""CREATE TABLE IF NOT EXISTS harvests (
            id TEXT PRIMARY KEY, garden_id TEXT REFERENCES gardens(id), crop TEXT, quantity_kg DOUBLE PRECISION,
            harvest_date TEXT, notes TEXT
        )""")
init_db()

class RegisterInput(BaseModel):
    email: str = Field(min_length=5, max_length=254)
    password: str = Field(min_length=8, max_length=128)

class LoginInput(BaseModel):
    email: str = Field(min_length=5, max_length=254)
    password: str = Field(min_length=1, max_length=128)

class FarmInput(BaseModel):
    name: str = "My Home Farm"
    city: str = "Bhubaneswar"
    pin_code: str = ""
    area_sqft: float = Field(gt=0, le=100000)
    space_type: str = "Rooftop"
    sunlight: str = "6+ hours"
    water: str = "Reliable"
    electricity: str = "Available"
    household_size: int = Field(default=4, ge=1, le=30)
    budget: float = Field(default=25000, ge=0)
    daily_minutes: int = Field(default=15, ge=0, le=600)
    preferences: List[str] = []
    equipment: List[str] = []
    aquaculture_interest: bool = False

class TaskUpdate(BaseModel):
    done: bool

class HarvestInput(BaseModel):
    crop: str
    quantity_kg: float = Field(gt=0, le=10000)
    harvest_date: Optional[str] = None
    notes: str = ""

class AssistantInput(BaseModel):
    question: str = Field(min_length=1, max_length=4000)
    language: str = Field(default="English", max_length=40)
    image_data: Optional[str] = Field(default=None, max_length=7000000)

CROPS = [
    {"name":"Palak (spinach)","category":"Leafy greens","sun":"partial","space":8,"cycle":45,"water":"medium","method":"Shallow grow bags or trays","effort":"Low","season":"Cool to moderate weather","why":"Compact leafy crop; suitable for repeated small harvests."},
    {"name":"Methi (fenugreek)","category":"Leafy greens","sun":"partial","space":5,"cycle":35,"water":"medium","method":"Shallow containers","effort":"Low","season":"Cool to moderate weather","why":"Fast-growing leafy crop that works in compact containers."},
    {"name":"Amaranth","category":"Leafy greens","sun":"full","space":8,"cycle":40,"water":"medium","method":"Grow bags or trough planters","effort":"Low","season":"Warm conditions","why":"Useful leafy option for warm conditions and container growing."},
    {"name":"Tomato","category":"Vegetables","sun":"full","space":18,"cycle":90,"water":"regular","method":"Large grow bag with support stake","effort":"Medium","season":"Season-dependent; protect from extreme heat and heavy rain","why":"Productive container crop when sunlight, support and care are adequate."},
    {"name":"Brinjal (eggplant)","category":"Vegetables","sun":"full","space":18,"cycle":100,"water":"regular","method":"Large grow bag","effort":"Medium","season":"Warm conditions; manage pests regularly","why":"Can grow in containers with adequate sun and root volume."},
    {"name":"Chilli","category":"Vegetables","sun":"full","space":12,"cycle":90,"water":"regular","method":"Medium grow bag or pot","effort":"Medium","season":"Warm conditions","why":"Good container candidate; harvest can be spread over time."},
    {"name":"Okra (bhindi)","category":"Vegetables","sun":"full","space":15,"cycle":55,"water":"regular","method":"Deep grow bag","effort":"Medium","season":"Warm conditions","why":"Suitable for sunny spaces with enough vertical room."},
    {"name":"Coriander","category":"Herbs","sun":"partial","space":4,"cycle":35,"water":"medium","method":"Shallow pot or trough","effort":"Low","season":"Cooler periods; may bolt in heat","why":"Compact herb for frequent kitchen use."},
    {"name":"Mint","category":"Herbs","sun":"partial","space":4,"cycle":45,"water":"regular","method":"Separate pot (spreads aggressively)","effort":"Low","season":"Broadly adaptable with moisture and some shade","why":"Useful in small spaces; keep contained in its own pot."},
    {"name":"Basil","category":"Herbs","sun":"partial","space":5,"cycle":45,"water":"medium","method":"Pot or planter","effort":"Low","season":"Warm conditions","why":"Compact herb; pinch tips to encourage bushy growth."},
    {"name":"Radish","category":"Roots","sun":"partial","space":8,"cycle":40,"water":"medium","method":"Deep loose growing medium","effort":"Low","season":"Cooler periods","why":"Relatively quick root crop; container depth matters."},
    {"name":"Marigold","category":"Flowers","sun":"full","space":8,"cycle":60,"water":"medium","method":"Pot or planter","effort":"Low","season":"Season-dependent","why":"Useful flowering plant; can support garden diversity."}
]

def build_plan(data: FarmInput):
    area = data.area_sqft
    # Reserve 32% for access, circulation and safety buffers.
    usable = round(area * 0.68, 1)
    access = round(area - usable, 1)

    all_categories = ["Vegetables", "Leafy greens", "Herbs", "Roots", "Flowers"]
    prefs = set(data.preferences or [])
    selected_categories = all_categories if not prefs or "Mixed" in prefs else [
        category for category in all_categories if category in prefs
    ]

    sunlight = data.sunlight.lower()
    limited_sun = ("less" in sunlight or "shade" in sunlight or
                   "2–4" in sunlight or "2-4" in sunlight or
                   "4–6" in sunlight or "4-6" in sunlight)
    candidates = []
    for crop in CROPS:
        if crop["category"] not in selected_categories:
            continue
        if limited_sun and crop["sun"] == "full":
            continue
        if area < 35 and crop["space"] > 12:
            continue
        candidates.append(crop)

    # Select crops that fit the estimated growing area; do not exceed it.
    selected, crop_area = [], 0
    for crop in candidates:
        if crop_area + crop["space"] <= usable and len(selected) < 8:
            selected.append(crop)
            crop_area += crop["space"]

    # Allocate 8% of usable space to equipment/compost; distribute the
    # remainder only across categories the user selected.
    equipment_area = round(usable * 0.08, 1)
    growing_area = max(0, usable - equipment_area)
    weights = {
        "Vegetables": 42, "Leafy greens": 20, "Herbs": 10,
        "Roots": 12, "Flowers": 8
    }
    active_weights = {k: weights[k] for k in selected_categories}
    weight_total = sum(active_weights.values())
    zones = []
    allocated_zone_area = 0.0
    for index, (category, weight) in enumerate(active_weights.items()):
        if index == len(active_weights) - 1:
            zone_area = round(growing_area - allocated_zone_area, 1)
        else:
            zone_area = round(growing_area * weight / weight_total, 1) if weight_total else 0
            allocated_zone_area += zone_area
        zones.append({"name": category, "area_sqft": zone_area})
    zones.append({"name": "Equipment / compost", "area_sqft": equipment_area})
    zones.append({"name": "Walkways / access / buffer", "area_sqft": access})

    budget_note = "Prioritise a small starter section and expand after one crop cycle. Get local quotes before purchasing."
    if data.budget < 5000:
        budget_note = "Very limited budget: start with a few reusable containers, locally available growing media and easy leafy crops. Avoid automation initially."
    elif data.budget >= 40000:
        budget_note = "Consider a phased setup: validate one growing zone first, then purchase equipment for expansion within the remaining budget."

    return {
        "summary": {
            "site": f"{data.city or 'Your location'} · {data.space_type}",
            "total_area_sqft": area,
            "estimated_usable_area_sqft": usable,
            "access_buffer_sqft": access,
            "household_size": data.household_size,
            "daily_care_target_minutes": min(data.daily_minutes, 15) if data.daily_minutes else 15
        },
        "zones": zones,
        "crops": selected,
        "budget_guidance": budget_note,
        "setup_steps": [
            "Confirm the space dimensions, drainage, water access and safe access route.",
            "For rooftops, obtain a qualified structural assessment before adding saturated growing media, tanks or heavy equipment.",
            "Start with lightweight containers or grow bags and a small pilot zone.",
            "Use a suitable growing medium and verify crop-specific container depth and drainage.",
            "Plant a manageable mix and record the actual sowing or transplanting date.",
            "Review plant health and maintenance effort weekly before expanding."
        ],
        "safety": [
            "This generated plan is a planning aid, not a structural, waterproofing, electrical or engineering approval.",
            "Do not place tanks or heavy saturated containers on a rooftop without qualified site-specific approval.",
            "Use crop-specific watering guidance; do not follow a fixed schedule when media moisture or weather differs.",
            "Pest suggestions should follow prevention and physical controls first; verify any treatment with a qualified local source."
        ],
        "assumptions": [
            "Crop suggestions are illustrative and require local seasonal/agronomy validation.",
            "Area allocations are editable planning estimates, not construction drawings.",
            "Harvest quantities and financial returns are not guaranteed."
        ],
        "aquaculture_note": "Aquaponics and fish/prawn stocking are excluded from this MVP. They require separate expert-supervised design, water-quality monitoring and applicable permissions."
    }

@app.get("/")
def home():
    return FileResponse(STATIC / "index.html")

def create_session(response: Response, user_id: str):
    if not JWT_SECRET:
        raise HTTPException(503, "Authentication is not configured. Set JWT_SECRET in Render Environment.")
    now = datetime.utcnow()
    token = jwt.encode(
        {"sub": user_id, "iat": now, "exp": now + timedelta(days=7)},
        JWT_SECRET,
        algorithm="HS256"
    )
    response.set_cookie(
        key=AUTH_COOKIE, value=token, httponly=True, secure=True,
        samesite="lax", max_age=7 * 24 * 60 * 60, path="/"
    )

def current_user_id(request: Request):
    token = request.cookies.get(AUTH_COOKIE)
    if not token or not JWT_SECRET:
        raise HTTPException(401, "Please log in.")
    try:
        payload = jwt.decode(token, JWT_SECRET, algorithms=["HS256"])
        user_id = payload.get("sub")
        if not user_id:
            raise ValueError("Missing subject")
        return user_id
    except (jwt.InvalidTokenError, ValueError):
        raise HTTPException(401, "Session expired or invalid. Please log in.")

@app.post("/api/auth/register", status_code=201)
def register(payload: RegisterInput, response: Response):
    email = payload.email.strip().lower()
    if "@" not in email or email.startswith("@") or email.endswith("@"):
        raise HTTPException(422, "Enter a valid email address.")
    if not JWT_SECRET:
        raise HTTPException(503, "Authentication is not configured. Set JWT_SECRET in Render Environment.")
    user_id = str(uuid.uuid4())
    hashed = password_hash.hash(payload.password)
    try:
        with db() as con:
            con.execute(
                "INSERT INTO users (id, email, password_hash, created_at) VALUES (?, ?, ?, ?)",
                (user_id, email, hashed, datetime.utcnow().isoformat())
            )
    except UniqueViolation:
        raise HTTPException(409, "An account with this email already exists.")
    create_session(response, user_id)
    return {"id": user_id, "email": email}

@app.post("/api/auth/login")
def login(payload: LoginInput, response: Response):
    email = payload.email.strip().lower()
    with db() as con:
        user = con.execute(
            "SELECT id, email, password_hash FROM users WHERE email = ?", (email,)
        ).fetchone()
    if not user or not password_hash.verify(payload.password, user["password_hash"]):
        raise HTTPException(401, "Invalid email or password.")
    create_session(response, user["id"])
    return {"id": user["id"], "email": user["email"]}

@app.post("/api/auth/logout")
def logout(response: Response):
    response.delete_cookie(AUTH_COOKIE, path="/", secure=True, httponly=True, samesite="lax")
    return {"status": "logged_out"}

@app.get("/api/auth/me")
def auth_me(request: Request):
    user_id = current_user_id(request)
    with db() as con:
        user = con.execute("SELECT id, email FROM users WHERE id = ?", (user_id,)).fetchone()
    if not user:
        raise HTTPException(401, "Account not found. Please log in again.")
    return dict(user)

@app.get("/api/health")
def health():
    return {"status":"ok","product":"UrbanHarvest India","version":"0.2.0"}

@app.get("/api/crops")
def crops():
    return CROPS

@app.post("/api/plan")
def create_plan(data: FarmInput):
    return build_plan(data)

@app.post("/api/gardens")
def save_garden(data: FarmInput):
    plan = build_plan(data)
    gid = str(uuid.uuid4())
    with db() as con:
        con.execute("""INSERT INTO gardens VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)""", (
            gid, data.name, data.city, data.pin_code, data.area_sqft, data.space_type,
            data.sunlight, data.water, data.electricity, data.household_size, data.budget,
            data.daily_minutes, json.dumps(data.preferences), json.dumps(data.equipment),
            datetime.utcnow().isoformat(), json.dumps(plan)
        ))
        today = date.today()
        task_titles = [
            ("Check drainage and safe access","Setup"),
            ("Prepare containers and growing medium","Setup"),
            ("Choose seeds or healthy seedlings","Planting"),
            ("Record planting date and first observations","Tracking")
        ]
        for i,(title,cat) in enumerate(task_titles):
            con.execute("INSERT INTO tasks VALUES (?,?,?,?,?,0)", (
                str(uuid.uuid4()), gid, title, (today + timedelta(days=i)).isoformat(), cat
            ))
    return {"id":gid,"name":data.name,"plan":plan}

@app.get("/api/gardens")
def list_gardens():
    with db() as con:
        rows = con.execute("SELECT id,name,city,area_sqft,space_type,created_at FROM gardens ORDER BY created_at DESC").fetchall()
    return [dict(r) for r in rows]

@app.get("/api/gardens/{garden_id}")
def get_garden(garden_id: str):
    with db() as con:
        row = con.execute("SELECT * FROM gardens WHERE id=?", (garden_id,)).fetchone()
        if not row:
            raise HTTPException(404, "Garden not found")
        tasks = con.execute("SELECT * FROM tasks WHERE garden_id=? ORDER BY due_date", (garden_id,)).fetchall()
        harvests = con.execute("SELECT * FROM harvests WHERE garden_id=? ORDER BY harvest_date DESC", (garden_id,)).fetchall()
    result = dict(row)
    result["plan_json"] = json.loads(result["plan_json"])
    result["preferences"] = json.loads(result["preferences"] or "[]")
    result["equipment"] = json.loads(result["equipment"] or "[]")
    result["tasks"] = [dict(x) for x in tasks]
    result["harvests"] = [dict(x) for x in harvests]
    return result

@app.get("/api/tasks")
def list_tasks(garden_id: Optional[str] = None):
    with db() as con:
        if garden_id:
            rows = con.execute("SELECT * FROM tasks WHERE garden_id=? ORDER BY due_date", (garden_id,)).fetchall()
        else:
            rows = con.execute("SELECT * FROM tasks ORDER BY due_date").fetchall()
    return [dict(r) for r in rows]

@app.patch("/api/tasks/{task_id}")
def update_task(task_id: str, payload: TaskUpdate):
    with db() as con:
        cur = con.execute("UPDATE tasks SET done=? WHERE id=?", (1 if payload.done else 0, task_id))
        if cur.rowcount == 0:
            raise HTTPException(404, "Task not found")
        row = con.execute("SELECT * FROM tasks WHERE id=?", (task_id,)).fetchone()
    return dict(row)

@app.post("/api/gardens/{garden_id}/harvests")
def add_harvest(garden_id: str, payload: HarvestInput):
    with db() as con:
        exists = con.execute("SELECT id FROM gardens WHERE id=?", (garden_id,)).fetchone()
        if not exists:
            raise HTTPException(404, "Garden not found")
        hid = str(uuid.uuid4())
        hdate = payload.harvest_date or date.today().isoformat()
        con.execute("INSERT INTO harvests VALUES (?,?,?,?,?,?)", (
            hid, garden_id, payload.crop, payload.quantity_kg, hdate, payload.notes
        ))
    return {"id":hid,"garden_id":garden_id,"crop":payload.crop,"quantity_kg":payload.quantity_kg,"harvest_date":hdate}

@app.get("/api/gardens/{garden_id}/harvests")
def get_harvests(garden_id: str):
    with db() as con:
        rows = con.execute("SELECT * FROM harvests WHERE garden_id=? ORDER BY harvest_date DESC", (garden_id,)).fetchall()
    return [dict(r) for r in rows]

def rule_based_assistant(question: str):
    q = question.lower()
    if any(x in q for x in ["yellow", "spot", "disease", "wilting", "pest"]):
        return ("I can help narrow down possible causes, but visual symptoms alone are not a confirmed diagnosis. "
                "Check the underside of leaves, recent watering, drainage and sunlight. Share clear photos of the whole plant "
                "and affected leaves. Avoid applying pesticides based only on an unverified guess.")
    if any(x in q for x in ["water", "irrigat"]):
        return ("Check moisture in the growing medium before watering. Needs vary by crop, container, weather and growth stage. "
                "Ensure containers drain freely and avoid waterlogging.")
    if any(x in q for x in ["rooftop", "roof", "load", "tank"]):
        return ("Do not estimate rooftop load capacity from photos or floor area. Obtain a site-specific assessment from a "
                "qualified structural professional before adding saturated growing media, tanks or heavy equipment.")
    return ("Please share the crop, location or climate, growing-space type, sunlight hours, container size and symptoms. "
            "Recommendations are general guidance and should be checked against reliable local agronomy advice.")

def call_agriculture_ai(question: str, language: str, image_data: Optional[str]):
    api_key = os.environ.get("OPENAI_API_KEY")
    if not api_key:
        return None
    model = os.environ.get("OPENAI_MODEL", "gpt-4o-mini")
    system_prompt = (
        "You are UrbanHarvest Guide, an agriculture-focused assistant for home and small-scale growers in India. "
        "Respond in " + language + ". Give practical, concise, step-by-step guidance and ask up to two targeted "
        "follow-up questions when important context is missing. Distinguish possible causes from confirmed diagnoses; "
        "never claim certainty from a photo alone. Start with low-risk checks such as soil moisture, drainage, light, "
        "and visible pest inspection. Do not invent local weather, market, or agronomy facts. Do not provide homemade "
        "pesticide recipes, unverified chemical concentrations, or fertilizer dosages without knowing the product "
        "label and relevant growing context. Recommend following the product label and local agricultural extension "
        "guidance for pesticide or fertilizer use. Warn users to keep children and pets away from treatments and avoid "
        "unsafe rooftop loading. If evidence is insufficient, say what information or photo is needed."
    )
    content = [{"type":"text","text":"User question: " + question}]
    if image_data:
        if not image_data.startswith("data:image/") or ";base64," not in image_data:
            raise HTTPException(400, "Upload a valid image (JPG, PNG or WebP).")
        try:
            header, encoded = image_data.split(",", 1)
            raw = base64.b64decode(encoded, validate=True)
        except Exception:
            raise HTTPException(400, "The uploaded image could not be read.")
        if len(raw) > 5 * 1024 * 1024:
            raise HTTPException(413, "Please upload an image smaller than 5 MB.")
        if not any(header.startswith("data:image/" + ext) for ext in ("jpeg", "jpg", "png", "webp")):
            raise HTTPException(400, "Supported image formats are JPG, PNG and WebP.")
        content.append({"type":"image_url","image_url":{"url":image_data}})
    body = json.dumps({
        "model": model,
        "messages":[
            {"role":"system","content":system_prompt},
            {"role":"user","content":content}
        ],
        "temperature":0.3,
        "max_tokens":1100
    }).encode("utf-8")
    api_url = os.environ.get("OPENAI_BASE_URL", "https://api.openai.com/v1/chat/completions").rstrip("/")
    if not api_url.endswith("/chat/completions"):
        api_url += "/chat/completions"
    req = urllib.request.Request(
        api_url,
        data=body,
        headers={"Authorization":"Bearer " + api_key, "Content-Type":"application/json", "User-Agent":"UrbanHarvestIndia/0.2.1"},
        method="POST"
    )
    try:
        with urllib.request.urlopen(req, timeout=35) as response:
            data = json.loads(response.read().decode("utf-8"))
        return data["choices"][0]["message"]["content"]
    except urllib.error.HTTPError as exc:
        detail = exc.read().decode("utf-8", errors="replace")[:500]
        raise HTTPException(502, "AI provider error. Check OPENAI_API_KEY and OPENAI_MODEL in Render. " + detail)
    except (urllib.error.URLError, TimeoutError, KeyError, IndexError, ValueError):
        raise HTTPException(502, "The AI service is temporarily unavailable. Please try again.")

@app.post("/api/assistant")
def assistant(payload: AssistantInput):
    question = payload.question.strip()
    if not question:
        raise HTTPException(400, "Please enter a question.")
    answer = call_agriculture_ai(question, payload.language, payload.image_data)
    if answer:
        return {"answer":answer, "mode":"ai", "prototype_notice":"AI-generated agricultural guidance; verify important decisions with a qualified local expert."}
    if payload.image_data:
        raise HTTPException(503, "Photo analysis requires OPENAI_API_KEY. Add it to Render Environment to enable AI image analysis.")
    if payload.language != "English" or question.lower().startswith("translate the following text"):
        raise HTTPException(503, "Multilingual replies and translation require OPENAI_API_KEY. Add it to Render Environment to enable this feature.")
    return {"answer":rule_based_assistant(question), "mode":"rules", "prototype_notice":"Limited English rule-based guidance is active. Add OPENAI_API_KEY in Render to enable AI, translation and image analysis."}
