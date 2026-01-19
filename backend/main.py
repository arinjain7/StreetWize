from fastapi import FastAPI, HTTPException
from pydantic import BaseModel, constr, condecimal, field_validator
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles
import pickle
from backend.dl_nlp import analyze
import json
import os
import threading
from typing import List, Literal, Optional, Tuple, Any
from datetime import datetime, timedelta
import random

# --- Helper Functions & Constants ---
BASE_DIR = os.path.dirname(os.path.abspath(__file__))
DATA_FILE = os.path.join(BASE_DIR, "vendors.json")

def load_vendors():
    if os.path.exists(DATA_FILE):
        with open(DATA_FILE, "r") as f:
            data = json.load(f)
            # Convert keys back to integers since JSON keys are always strings
            return {int(k): v for k, v in data.items()}
    return {}

def save_vendors(data):
    with open(DATA_FILE, "w") as f:
        json.dump(data, f)

# --- App Initialization ---
app = FastAPI()

# Configure CORS from environment; default open for local/dev
_origins_env = os.environ.get("ALLOWED_ORIGINS", "*")
allowed_origins = [o.strip() for o in _origins_env.split(",")] if _origins_env else ["*"]
app.add_middleware(
    CORSMiddleware,
    allow_origins=allowed_origins,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

model = pickle.load(open("backend/risk_model.pkl", "rb"))

vendors = load_vendors()
vendors_lock = threading.Lock()

# Simple health endpoint for probes
@app.get("/healthz")
def healthz():
    return {"ok": True}

# --- Helpers ---
def _coerce_complaints_to_ints(comp: Any) -> List[int]:
    """
    Accepts either a list of ints or a list of dicts like
    {'severity': int, 'category': str|None, 'ts': str}. Returns list[int].
    """
    if not isinstance(comp, list):
        return []
    result: List[int] = []
    for item in comp:
        if isinstance(item, int):
            result.append(int(item))
        elif isinstance(item, dict):
            try:
                result.append(int(item.get("severity", 1)))
            except Exception:
                result.append(1)
    return result

def _public_vendor(v: dict) -> dict:
    """Return a response-safe vendor dict matching VendorOut schema."""
    out = {
        "id": v.get("id"),
        "name": v.get("name"),
        "type": v.get("type"),
        "location": v.get("location"),
        "pan": v.get("pan"),
        "aadhar": v.get("aadhar"),
        "fssai": v.get("fssai"),
        "paymentsCount": v.get("paymentsCount", v.get("payments", 0)),
        "paymentsTotal": float(v.get("paymentsTotal", 0.0)),
        "complaints": _coerce_complaints_to_ints(v.get("complaints", [])),
    }
    return out
# --- Validation Schemas & Constants ---
AllowedTypes = Literal[
    "Chaat & Snacks",
    "Tiffins (Idli/Dosa)",
    "Meals & Biryani",
    "Chinese & Fast Food",
    "Juice & Tea",
]

AllowedLocations = Literal[
    "Gachibowli",
    "Hitech City",
    "Charminar",
    "Kukatpally",
    "Banjara Hills",
    "Jubilee Hills",
    "Secunderabad",
]

PANRegex = r"^[A-Z]{5}[0-9]{4}[A-Z]$"
AadhaarRegex = r"^[0-9]{12}$"
FSSAIRegex = r"^[0-9]{14}$"

class VendorCreate(BaseModel):
    name: constr(strip_whitespace=True, min_length=3, max_length=60)
    type: AllowedTypes
    location: AllowedLocations
    pan: constr(pattern=PANRegex)
    aadhar: constr(pattern=AadhaarRegex)
    fssai: constr(pattern=FSSAIRegex)

    @field_validator("pan", mode="before")
    def pan_upper(cls, v: str) -> str:
        return v.upper() if isinstance(v, str) else v

class VendorOut(BaseModel):
    id: int
    name: str
    type: AllowedTypes
    location: AllowedLocations
    pan: str
    aadhar: str
    fssai: str
    paymentsCount: int
    paymentsTotal: float
    complaints: List[int]

class PaymentIn(BaseModel):
    amount: condecimal(gt=0, max_digits=10, decimal_places=2)

class PayOut(BaseModel):
    status: Literal["success"]

class OTPRequest(BaseModel):
    phone: constr(pattern=r"^[6-9]\d{9}$")
    role: Literal["consumer", "vendor"]

class OTPVerify(BaseModel):
    phone: constr(pattern=r"^[6-9]\d{9}$")
    role: Literal["consumer", "vendor"]
    code: constr(pattern=r"^\d{6}$")

# --- In-memory OTP store (demo only) ---
otps = {}  # key: (role, phone) -> {"code": "1234", "expires": datetime}

# --- API Routes ---
@app.post("/api/vendor", response_model=VendorOut, status_code=201)
def create_vendor(data: VendorCreate):
    with vendors_lock:
        # Check vendor name first (case-insensitive)
        incoming_name = data.name.strip().lower()
        for v in vendors.values():
            existing_name = (v.get("name") or "").strip().lower()
            if existing_name == incoming_name:
                raise HTTPException(status_code=409, detail="Vendor name already exists")
        # Ensure PAN and Aadhaar are unique
        for v in vendors.values():
            if v.get("pan") == data.pan:
                raise HTTPException(status_code=409, detail="PAN already exists")
            if v.get("aadhar") == data.aadhar:
                raise HTTPException(status_code=409, detail="Aadhaar already exists")
            if v.get("fssai") == data.fssai:
                raise HTTPException(status_code=409, detail="FSSAI already exists")
            # Prevent duplicate vendor with same name + type + location (case-insensitive name)
            if (v.get("name") or "").strip().lower() == incoming_name and v.get("type") == data.type and v.get("location") == data.location:
                raise HTTPException(status_code=409, detail="Vendor already exists for this name, type and location")
        vid = (max(vendors.keys()) + 1) if vendors else 1
        vendors[vid] = {
            "id": vid,
            "name": data.name,
            "type": data.type,
            "location": data.location,
            "pan": data.pan,
            "aadhar": data.aadhar,
            "fssai": data.fssai,
            "paymentsCount": 0,
            "paymentsTotal": 0.0,
            "complaints": []
        }
        save_vendors(vendors)
        return vendors[vid]

@app.get("/api/vendors", response_model=List[VendorOut])
def list_vendors():
    # Normalize and return vendors
    normalized: List[dict] = []
    for v in vendors.values():
        if "paymentsCount" not in v:
            v["paymentsCount"] = v.get("payments", 0)
        if "paymentsTotal" not in v:
            v["paymentsTotal"] = 0.0
        if "complaints" not in v:
            v["complaints"] = []
        normalized.append(_public_vendor(v))
    return normalized

@app.get("/api/vendor/{vid}", response_model=VendorOut)
def get_vendor(vid: int):
    v = vendors.get(vid)
    if not v:
        raise HTTPException(status_code=404, detail="Vendor not found")
    if "paymentsCount" not in v:
        v["paymentsCount"] = v.get("payments", 0)
    if "paymentsTotal" not in v:
        v["paymentsTotal"] = 0.0
    if "complaints" not in v:
        v["complaints"] = []
    return _public_vendor(v)

@app.post("/api/pay/{vid}", response_model=PayOut)
def pay(vid: int, payment: PaymentIn):
    v = vendors.get(vid)
    if not v:
        raise HTTPException(status_code=404, detail="Vendor not found")
    with vendors_lock:
        v["paymentsCount"] = v.get("paymentsCount", v.get("payments", 0)) + 1
        v["paymentsTotal"] = float(v.get("paymentsTotal", 0.0)) + float(payment.amount)
        save_vendors(vendors)
    return {"status": "success"}

class ComplaintIn(BaseModel):
    text: constr(strip_whitespace=True, min_length=5, max_length=500)
    # Optional client-provided category tag; server still derives severity
    category: Optional[Literal["Hygiene","Quality","Behavior","Overpricing","Other"]] = None

@app.post("/api/complaint/{vid}")
def complaint(vid: int, complaint: ComplaintIn):
    v = vendors.get(vid)
    if not v:
        raise HTTPException(status_code=404, detail="Vendor not found")
    severity = analyze(complaint.text)
    # Nudge severity up for critical categories
    if complaint.category in ("Hygiene",) and severity < 3:
        severity = min(3, severity + 1)
    with vendors_lock:
        comp_list = v.setdefault("complaints", [])
        # store as structured entry with timestamp; keep backward compatible with ints
        comp_list.append({
            "severity": int(severity),
            "category": complaint.category,
            "ts": datetime.utcnow().isoformat()
        })
        save_vendors(vendors)
    return {"severity": severity}

@app.get("/api/risk/{vid}")
def risk(vid: int):
    v = vendors.get(vid)
    if not v:
        raise HTTPException(status_code=404, detail="Vendor not found")
    if "paymentsCount" not in v:
        v["paymentsCount"] = v.get("payments", 0)
    if "complaints" not in v:
        v["complaints"] = []
    # support both legacy int severities and new structured complaints
    c = len(v["complaints"])
    def _entry_sev(e):
        if isinstance(e, int):
            return e, None
        if isinstance(e, dict):
            return int(e.get("severity", 1)), e.get("ts")
        return 1, None
    now = datetime.utcnow()
    weights = []
    severities = []
    for e in v["complaints"]:
        sev, ts = _entry_sev(e)
        if ts:
            try:
                age_days = max(0.0, (now - datetime.fromisoformat(ts)).total_seconds() / 86400.0)
            except Exception:
                age_days = 0.0
        else:
            age_days = 0.0
        # half-life 14 days -> recent complaints weigh more
        w = 0.5 ** (age_days / 14.0)
        weights.append(w)
        severities.append(sev)
    if weights:
        weighted = sum(s * w for s, w in zip(severities, weights))
        total_w = sum(weights) if sum(weights) > 0 else 1.0
        avg = float(weighted / total_w)
    else:
        avg = 0.0
    p = v["paymentsCount"]

    # Default to Low until sufficient complaint signal; ignore ML for new vendors.
    if c < 2:
        return {"risk": "Low"}
    # Raise to High only when average severity is at least 2 across >=2 complaints
    is_high = avg >= 2
    return {"risk": "High" if is_high else "Low"}

@app.post("/api/otp/request")
def request_otp(payload: OTPRequest):
    # For demo: static 6-digit OTP
    code = "888888"
    otps[(payload.role, payload.phone)] = {
        "code": code,
        "expires": datetime.utcnow() + timedelta(minutes=5),
    }
    return {"sent": True}

@app.post("/api/otp/verify")
def verify_otp(payload: OTPVerify):
    entry = otps.get((payload.role, payload.phone))
    if not entry:
        raise HTTPException(status_code=400, detail="OTP not requested")
    if datetime.utcnow() > entry["expires"]:
        raise HTTPException(status_code=400, detail="OTP expired")
    if payload.code != entry["code"]:
        raise HTTPException(status_code=400, detail="Invalid OTP")
    return {"verified": True}

# --- Static Files ---
# Mount frontend directory to root. html=True allows serving index.html at /
app.mount("/", StaticFiles(directory="frontend", html=True), name="static")
