from fastapi import FastAPI, HTTPException
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field
from typing import Optional, List
from pathlib import Path
import sqlite3, json, uuid
from datetime import datetime, date, timedelta

ROOT = Path(__file__).resolve().parent
DB_PATH = ROOT / "urbanharvest.db"
STATIC = ROOT / "static"

app = FastAPI(title="UrbanHarvest India API", version="0.1.0",
              description="Browser MVP API for household food-growing plans.")
app.mount("/static", StaticFiles(directory=STATIC), name="static")

def db():
    con = sqlite3.connect(DB_PATH)
    con.row_factory = sqlite3.Row
    return con

def init_db():
    with db() as con:
        con.execute("""CREATE TABLE IF NOT EXISTS gardens (
            id TEXT PRIMARY KEY, name TEXT, city TEXT, pin_code TEXT, area_sqft REAL,
            space_type TEXT, sunlight TEXT, water TEXT, electricity TEXT,
            household_size INTEGER, budget REAL, daily_minutes INTEGER,
            preferences TEXT, equipment TEXT, created_at TEXT, plan_json TEXT
        )""")
        con.execute("""CREATE TABLE IF NOT EXISTS tasks (
            id TEXT PRIMARY KEY, garden_id TEXT, title TEXT, due_date TEXT,
            category TEXT, done INTEGER DEFAULT 0,
            FOREIGN KEY(garden_id) REFERENCES gardens(id)
        )""")
        con.execute("""CREATE TABLE IF NOT EXISTS harvests (
            id TEXT PRIMARY KEY, garden_id TEXT, crop TEXT, quantity_kg REAL,
            harvest_date TEXT, notes TEXT
        )""")
init_db()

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
    # Keep a substantial portion for access, working area and buffers.
    usable = max(0, area * 0.68)
    walkway = round(area - usable, 1)
    prefs = set(data.preferences or [])
    sun = data.sunlight.lower()
    low_sun = "less" in sun or "2" in sun or "shade" in sun
    candidates = []
    for c in CROPS:
        if prefs and c["category"] not in prefs and "Mixed" not in prefs:
            continue
        if low_sun and c["sun"] == "full":
            continue
        if area < 35 and c["space"] > 12:
            continue
        candidates.append(c)
    if not candidates:
        candidates = [c for c in CROPS if c["sun"] != "full"][:4]

    # Fit a modest, varied crop mix to the estimated usable area.
    selected, allocated = [], 0
    for c in candidates:
        if allocated + c["space"] <= usable and len(selected) < 8:
            selected.append(c)
            allocated += c["space"]
    if not selected:
        selected = candidates[:min(3, len(candidates))]
        allocated = sum(x["space"] for x in selected)

    # Area zones are illustrative; never an engineering layout approval.
    veg = round(usable * 0.42, 1)
    leafy = round(usable * 0.20, 1)
    herbs = round(usable * 0.10, 1)
    flowers = round(usable * 0.08, 1)
    equipment = round(usable * 0.08, 1)
    access = round(area - (veg+leafy+herbs+flowers+equipment), 1)

    budget_note = "Within the entered budget, prioritise a small starter section and expand after one crop cycle."
    if data.budget < 5000:
        budget_note = "Very limited budget: start with a few reusable containers, locally available growing media and easy leafy crops."
    elif data.budget > 40000:
        budget_note = "Budget allows a phased setup; validate the first zone before buying equipment for the full area."

    return {
        "summary": {
            "site": f"{data.city or 'Your location'} · {data.space_type}",
            "total_area_sqft": area,
            "estimated_usable_area_sqft": round(usable,1),
            "access_buffer_sqft": walkway,
            "household_size": data.household_size,
            "daily_care_target_minutes": min(data.daily_minutes, 15) if data.daily_minutes else 15
        },
        "zones": [
            {"name":"Vegetables","area_sqft":veg},
            {"name":"Leafy greens","area_sqft":leafy},
            {"name":"Herbs","area_sqft":herbs},
            {"name":"Flowers / biodiversity","area_sqft":flowers},
            {"name":"Equipment / compost","area_sqft":equipment},
            {"name":"Walkways / access / buffer","area_sqft":access}
        ],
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

@app.get("/api/health")
def health():
    return {"status":"ok","product":"UrbanHarvest India","version":"0.1.0"}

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

@app.post("/api/assistant")
def assistant(payload: dict):
    question = str(payload.get("question","")).strip()
    if not question:
        raise HTTPException(400, "Please enter a question.")
    q = question.lower()
    if any(x in q for x in ["yellow", "spot", "disease", "wilting", "pest"]):
        answer = ("I can help you narrow down possible causes, but this prototype does not run a trained plant-disease model. "
                  "Check the underside of leaves, recent watering, drainage and sunlight. Upload clear photos of the whole plant "
                  "and affected leaves in a future diagnostic version. Avoid applying pesticides based only on an unverified guess.")
    elif any(x in q for x in ["water", "irrigat"]):
        answer = ("Check the moisture in the growing medium before watering. Water needs vary by crop, container size, weather "
                  "and growth stage. Ensure containers drain freely and do not leave roots waterlogged.")
    elif any(x in q for x in ["rooftop", "roof", "load", "tank"]):
        answer = ("Do not estimate rooftop load capacity from photos or floor area. Before adding saturated grow media, water tanks "
                  "or equipment, obtain a site-specific assessment from a qualified structural professional.")
    else:
        answer = ("For a reliable recommendation, share your crop, location or climate, growing-space type, sunlight hours, "
                  "container size and the issue you are seeing. This MVP uses a limited rule-based assistant; it is not connected "
                  "to a live generative-AI service or a verified agronomy knowledge base.")
    return {"answer":answer,"prototype_notice":"Rule-based demo response; not a professional diagnosis."}
