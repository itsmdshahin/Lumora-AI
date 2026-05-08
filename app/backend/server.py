import os
import uuid
import logging
import random
from pathlib import Path
from datetime import datetime, timezone, timedelta
from typing import List, Optional

import jwt
from fastapi import FastAPI, APIRouter, HTTPException, Depends, Header
from dotenv import load_dotenv
from starlette.middleware.cors import CORSMiddleware
from motor.motor_asyncio import AsyncIOMotorClient
from pymongo.errors import OperationFailure, ServerSelectionTimeoutError
from pydantic import BaseModel, EmailStr, Field
from passlib.context import CryptContext

import agents

ROOT = Path(__file__).parent
load_dotenv(ROOT / ".env", override=True)

MONGO_URL = os.environ["MONGO_URL"].strip()
DB_NAME = os.environ["DB_NAME"].strip()
JWT_SECRET = os.environ.get("JWT_SECRET", "lumora-dev-secret").strip()
JWT_ALG = "HS256"
JWT_EXP_DAYS = 30

client = AsyncIOMotorClient(MONGO_URL, serverSelectionTimeoutMS=2000)
db = client[DB_NAME]
pwd = CryptContext(schemes=["bcrypt"], deprecated="auto")

app = FastAPI(title="Lumora API")
api = APIRouter(prefix="/api")

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
log = logging.getLogger("lumora")

# ------------------------- Models -------------------------
class SignupReq(BaseModel):
    email: EmailStr
    password: str = Field(min_length=6)
    name: str


class LoginReq(BaseModel):
    email: EmailStr
    password: str


class ProfileUpdate(BaseModel):
    name: Optional[str] = None
    age: Optional[int] = None
    gender: Optional[str] = None
    looking_for: Optional[str] = None
    bio: Optional[str] = None
    interests: Optional[List[str]] = None
    mood: Optional[str] = None
    photos: Optional[List[str]] = None
    onboarded: Optional[bool] = None


class SwipeReq(BaseModel):
    target_id: str
    action: str  # "like" or "pass"


class SendMsgReq(BaseModel):
    text: str


class BioOptimizeReq(BaseModel):
    bio: Optional[str] = None


# ------------------------- Helpers -------------------------
PUBLIC_USER_FIELDS = [
    "id", "name", "age", "gender", "looking_for",
    "bio", "interests", "mood", "photos", "premium", "onboarded",
]


def to_public(u: dict) -> dict:
    return {k: u.get(k) for k in PUBLIC_USER_FIELDS}


def make_token(user_id: str) -> str:
    payload = {
        "sub": user_id,
        "exp": datetime.now(timezone.utc) + timedelta(days=JWT_EXP_DAYS),
    }
    return jwt.encode(payload, JWT_SECRET, algorithm=JWT_ALG)


async def current_user(authorization: Optional[str] = Header(None)) -> dict:
    if not authorization or not authorization.lower().startswith("bearer "):
        raise HTTPException(401, "Missing token")

    token = authorization.split(" ", 1)[1]

    try:
        data = jwt.decode(token, JWT_SECRET, algorithms=[JWT_ALG])
        user_id = data["sub"]
    except Exception:
        raise HTTPException(401, "Invalid token")

    user = await db.users.find_one({"id": user_id}, {"_id": 0})
    if not user:
        raise HTTPException(401, "User not found")

    return user


def match_id_for(a: str, b: str) -> str:
    return "_".join(sorted([a, b]))


async def other_user_for_match(match: dict, user_id: str) -> dict:
    other_id = match["user_b"] if match["user_a"] == user_id else match["user_a"]
    other = await db.users.find_one({"id": other_id}, {"_id": 0})
    if not other:
        raise HTTPException(404, "Matched user not found")
    return other


async def ensure_match(match_id: str, user_id: str) -> dict:
    match = await db.matches.find_one({"id": match_id}, {"_id": 0})
    if not match or user_id not in [match.get("user_a"), match.get("user_b")]:
        raise HTTPException(404, "Match not found")
    return match


async def log_agent(user_id: str, agent: str) -> None:
    await db.agent_logs.insert_one({
        "id": str(uuid.uuid4()),
        "user_id": user_id,
        "agent": agent,
        "ts": datetime.now(timezone.utc).isoformat(),
    })


# ------------------------- Auth -------------------------
@api.post("/auth/signup")
async def signup(req: SignupReq):
    if await db.users.find_one({"email": req.email.lower()}, {"_id": 0}):
        raise HTTPException(400, "Email already registered")

    user = {
        "id": str(uuid.uuid4()),
        "email": req.email.lower(),
        "password_hash": pwd.hash(req.password),
        "name": req.name,
        "age": None,
        "gender": None,
        "looking_for": None,
        "bio": "",
        "interests": [],
        "mood": "curious",
        "photos": [],
        "is_demo": False,
        "premium": False,
        "onboarded": False,
        "created_at": datetime.now(timezone.utc).isoformat(),
    }

    await db.users.insert_one(user)

    return {
        "token": make_token(user["id"]),
        "user": to_public(user),
    }


@api.post("/auth/login")
async def login(req: LoginReq):
    user = await db.users.find_one({"email": req.email.lower()}, {"_id": 0})
    if not user or not pwd.verify(req.password, user.get("password_hash", "")):
        raise HTTPException(401, "Invalid credentials")

    return {
        "token": make_token(user["id"]),
        "user": to_public(user),
    }


@api.get("/auth/me")
async def me(user: dict = Depends(current_user)):
    return {"user": to_public(user)}


# ------------------------- Profile -------------------------
@api.put("/profile")
async def update_profile(payload: ProfileUpdate, user: dict = Depends(current_user)):
    update = {k: v for k, v in payload.model_dump().items() if v is not None}

    if update:
        await db.users.update_one({"id": user["id"]}, {"$set": update})

    fresh = await db.users.find_one({"id": user["id"]}, {"_id": 0})
    return {"user": to_public(fresh)}


@api.post("/profile/optimize-bio")
async def optimize_bio(req: BioOptimizeReq, user: dict = Depends(current_user)):
    target = {**user, "bio": req.bio if req.bio is not None else user.get("bio", "")}
    result = await agents.optimize_bio(target)

    await log_agent(user["id"], "profile_optimization")

    return result


# ------------------------- Discovery -------------------------
@api.get("/discover")
async def discover(user: dict = Depends(current_user)):
    swiped = await db.swipes.distinct("target_id", {"swiper_id": user["id"]})
    matched_docs = await db.matches.find({
        "$or": [{"user_a": user["id"]}, {"user_b": user["id"]}]
    }, {"_id": 0}).to_list(200)
    matched_ids = {
        m["user_b"] if m["user_a"] == user["id"] else m["user_a"]
        for m in matched_docs
    }

    query = {
        "id": {"$ne": user["id"], "$nin": swiped + list(matched_ids)},
        "onboarded": True,
    }
    if user.get("looking_for") and user.get("looking_for") != "any":
        query["gender"] = user["looking_for"]

    candidates = await db.users.find(query, {"_id": 0}).to_list(50)
    random.shuffle(candidates)

    enriched = []
    for candidate in candidates[:12]:
        score = await agents.matchmaking_score(user, candidate)
        await log_agent(user["id"], "matchmaking")
        public = to_public(candidate)
        public["compatibility"] = score["score"]
        public["match_reason"] = score["reason"]
        enriched.append(public)

    return {"candidates": enriched}


@api.post("/swipe")
async def swipe(req: SwipeReq, user: dict = Depends(current_user)):
    if req.action not in {"like", "pass"}:
        raise HTTPException(400, "Swipe action must be like or pass")
    if req.target_id == user["id"]:
        raise HTTPException(400, "You cannot swipe on yourself")

    target = await db.users.find_one({"id": req.target_id}, {"_id": 0})
    if not target:
        raise HTTPException(404, "Profile not found")

    swipe_doc = {
        "id": str(uuid.uuid4()),
        "swiper_id": user["id"],
        "target_id": req.target_id,
        "action": req.action,
        "ts": datetime.now(timezone.utc).isoformat(),
    }
    await db.swipes.update_one(
        {"swiper_id": user["id"], "target_id": req.target_id},
        {"$set": swipe_doc},
        upsert=True,
    )

    if req.action != "like":
        return {"matched": False}

    reciprocal = await db.swipes.find_one({
        "swiper_id": req.target_id,
        "target_id": user["id"],
        "action": "like",
    }, {"_id": 0})

    # Demo profiles cannot swipe back, so let them auto-match to keep the app usable.
    if reciprocal or target.get("is_demo"):
        mid = match_id_for(user["id"], req.target_id)
        match = {
            "id": mid,
            "user_a": min(user["id"], req.target_id),
            "user_b": max(user["id"], req.target_id),
            "created_at": datetime.now(timezone.utc).isoformat(),
        }
        await db.matches.update_one({"id": mid}, {"$setOnInsert": match}, upsert=True)
        saved = await db.matches.find_one({"id": mid}, {"_id": 0})
        return {"matched": True, "match": saved}

    return {"matched": False}


# ------------------------- Matches and Chat -------------------------
@api.get("/matches")
async def list_matches(user: dict = Depends(current_user)):
    docs = await db.matches.find({
        "$or": [{"user_a": user["id"]}, {"user_b": user["id"]}]
    }, {"_id": 0}).sort("created_at", -1).to_list(200)

    matches = []
    for match in docs:
        other = await other_user_for_match(match, user["id"])
        last = await db.messages.find_one(
            {"match_id": match["id"]},
            {"_id": 0},
            sort=[("ts", -1)],
        )
        matches.append({
            "match_id": match["id"],
            "created_at": match.get("created_at"),
            "user": to_public(other),
            "last_message": last,
        })

    return {"matches": matches}


@api.get("/chat/{match_id}")
async def get_chat(match_id: str, user: dict = Depends(current_user)):
    match = await ensure_match(match_id, user["id"])
    other = await other_user_for_match(match, user["id"])
    messages = await db.messages.find(
        {"match_id": match_id},
        {"_id": 0},
    ).sort("ts", 1).to_list(500)
    return {"match": match, "other_user": to_public(other), "messages": messages}


@api.post("/chat/{match_id}/send")
async def send_message(match_id: str, req: SendMsgReq, user: dict = Depends(current_user)):
    text = req.text.strip()
    if not text:
        raise HTTPException(400, "Message cannot be empty")
    if len(text) > 1000:
        raise HTTPException(400, "Message is too long")

    await ensure_match(match_id, user["id"])
    safety = await agents.moderate_message(text)
    await log_agent(user["id"], "safety")
    if not safety["is_safe"]:
        await log_agent(user["id"], "safety_flag")
        raise HTTPException(400, safety["reason"] or "Message blocked by Safety")

    message = {
        "id": str(uuid.uuid4()),
        "match_id": match_id,
        "sender_id": user["id"],
        "text": text,
        "ts": datetime.now(timezone.utc).isoformat(),
    }
    await db.messages.insert_one(message)
    return {"message": message}


@api.post("/chat/{match_id}/suggest")
async def suggest(match_id: str, user: dict = Depends(current_user)):
    match = await ensure_match(match_id, user["id"])
    other = await other_user_for_match(match, user["id"])
    history = await db.messages.find({"match_id": match_id}, {"_id": 0}).sort("ts", 1).to_list(100)
    suggestions = await agents.suggest_replies(history, user, other)
    await log_agent(user["id"], "conversation")
    return {"suggestions": suggestions}


@api.post("/chat/{match_id}/icebreaker")
async def make_icebreaker(match_id: str, user: dict = Depends(current_user)):
    match = await ensure_match(match_id, user["id"])
    other = await other_user_for_match(match, user["id"])
    ice = await agents.icebreaker(user, other)
    await log_agent(user["id"], "conversation")
    return {"icebreaker": ice}


@api.get("/chat/{match_id}/insights")
async def chat_insights(match_id: str, user: dict = Depends(current_user)):
    match = await ensure_match(match_id, user["id"])
    other = await other_user_for_match(match, user["id"])
    history = await db.messages.find({"match_id": match_id}, {"_id": 0}).sort("ts", 1).to_list(100)
    insight = await agents.predict_engagement(history, user, other)
    await log_agent(user["id"], "behavior_prediction")
    return insight


# ------------------------- Premium and Insights -------------------------
@api.post("/premium/upgrade")
async def premium_upgrade(user: dict = Depends(current_user)):
    await db.users.update_one({"id": user["id"]}, {"$set": {"premium": True}})
    fresh = await db.users.find_one({"id": user["id"]}, {"_id": 0})
    return {"user": to_public(fresh)}


@api.get("/agents/insights")
async def agent_insights(user: dict = Depends(current_user)):
    likes_sent = await db.swipes.count_documents({"swiper_id": user["id"], "action": "like"})
    matches_count = await db.matches.count_documents({
        "$or": [{"user_a": user["id"]}, {"user_b": user["id"]}]
    })
    messages_sent = await db.messages.count_documents({"sender_id": user["id"]})
    safety_flags = await db.agent_logs.count_documents({"user_id": user["id"], "agent": "safety_flag"})

    logs = await db.agent_logs.aggregate([
        {"$match": {"user_id": user["id"]}},
        {"$group": {"_id": "$agent", "calls": {"$sum": 1}}},
    ]).to_list(50)
    counts = {row["_id"]: row["calls"] for row in logs}
    agent_names = [
        ("Matchmaking", "matchmaking"),
        ("Conversation", "conversation"),
        ("Safety", "safety"),
        ("Profile Optimization", "profile_optimization"),
        ("Behavior Prediction", "behavior_prediction"),
    ]

    return {
        "likes_sent": likes_sent,
        "matches": matches_count,
        "match_rate": round((matches_count / likes_sent) * 100) if likes_sent else 0,
        "messages_sent": messages_sent,
        "safety_flags": safety_flags,
        "agents": [
            {
                "name": display,
                "status": "active" if counts.get(key, 0) else "standby",
                "calls": counts.get(key, 0),
            }
            for display, key in agent_names
        ],
    }


# ------------------------- Boot -------------------------
app.include_router(api)

app.add_middleware(
    CORSMiddleware,
    allow_credentials=True,
    allow_origins=os.environ.get("CORS_ORIGINS", "*").split(","),
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.on_event("startup")
async def startup():
    try:
        await client.admin.command("ping")
        await db.users.create_index("email", unique=True)
        await db.users.create_index("id", unique=True)
        await db.swipes.create_index([("swiper_id", 1), ("target_id", 1)], unique=True)
        await db.matches.create_index("id", unique=True)
        await db.messages.create_index([("match_id", 1), ("ts", 1)])
        log.info("Lumora API ready")
    except OperationFailure as exc:
        log.error(
            "MongoDB authentication failed for DB '%s'. Check Atlas Database Access username/password, "
            "URL-encode special characters in the password, and ensure the user has access to this cluster. "
            "Atlas said: %s",
            DB_NAME,
            exc,
        )
    except ServerSelectionTimeoutError as exc:
        log.error(
            "MongoDB network/server selection failed for DB '%s'. Check Atlas Network Access IP allowlist "
            "and the cluster hostname. Details: %s",
            DB_NAME,
            exc,
        )
    except Exception as exc:
        log.warning("Lumora API started, but MongoDB is unavailable: %s", exc)


@app.on_event("shutdown")
async def shutdown():
    client.close()
