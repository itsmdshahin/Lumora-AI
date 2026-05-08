import os
import json
import logging

try:
    from emergentintegrations.llm.chat import LlmChat, UserMessage
except ImportError:
    LlmChat = None
    UserMessage = None

logger = logging.getLogger(__name__)

EMERGENT_LLM_KEY = os.environ.get("EMERGENT_LLM_KEY")
MODEL_PROVIDER = "anthropic"
MODEL_NAME = "claude-sonnet-4-5-20250929"


def _make_chat(session_id: str, system: str) -> LlmChat:
    if LlmChat is None or UserMessage is None or not EMERGENT_LLM_KEY:
        raise RuntimeError("LLM provider is not configured")

    return LlmChat(
        api_key=EMERGENT_LLM_KEY,
        session_id=session_id,
        system_message=system,
    ).with_model(MODEL_PROVIDER, MODEL_NAME)


async def _ask_json(session_id: str, system: str, prompt: str, fallback: dict) -> dict:
    """Send a prompt expecting JSON. Falls back if parsing fails."""
    try:
        chat = _make_chat(
            session_id,
            system + "\nALWAYS respond with valid minified JSON only, no prose, no markdown."
        )
        resp = await chat.send_message(UserMessage(text=prompt))
        text = (resp or "").strip()

        if text.startswith("```"):
            text = text.strip("`")
            if text.lower().startswith("json"):
                text = text[4:]
            text = text.strip()

        return json.loads(text)

    except Exception as exc:
        logger.warning("Agent JSON parse failed (%s): %s", session_id, exc)
        return fallback


def _profile_brief(u: dict) -> str:
    return (
        f"name={u.get('name')}, age={u.get('age')}, gender={u.get('gender')}, "
        f"interests={', '.join(u.get('interests', []))}, mood={u.get('mood')}, "
        f"bio={u.get('bio')}"
    )


# ---------- Matchmaking ----------
async def matchmaking_score(viewer: dict, candidate: dict) -> dict:
    system = (
        "You are Lumora's Matchmaking Agent. Score compatibility 0-100 and give one short reason. "
        'Schema: {"score": int, "reason": str}'
    )

    prompt = f"VIEWER: {_profile_brief(viewer)}\nCANDIDATE: {_profile_brief(candidate)}"

    result = await _ask_json(
        f"match-{viewer.get('id')}-{candidate.get('id')}",
        system,
        prompt,
        {"score": 70, "reason": "Shared curiosity and complementary personalities."},
    )

    return {
        "score": max(0, min(100, int(result.get("score", 70)))),
        "reason": str(result.get("reason", ""))[:140],
    }


# ---------- Conversation ----------
async def suggest_replies(history: list, me: dict, them: dict) -> list:
    system = (
        "Suggest 3 short replies based on chat history. "
        'Schema: {"suggestions": [str, str, str]}'
    )

    convo = "\n".join(
        f"{'me' if m.get('sender_id') == me.get('id') else 'them'}: {m.get('text','')}"
        for m in history[-10:]
    ) or "(no messages yet)"

    prompt = f"ME: {_profile_brief(me)}\nTHEM: {_profile_brief(them)}\nHISTORY:\n{convo}"

    result = await _ask_json(
        f"conv-{me.get('id')}-{them.get('id')}",
        system,
        prompt,
        {
            "suggestions": [
                "What's been the highlight of your week?",
                "Tell me something unique about you.",
                "Where would you go for coffee right now?"
            ]
        },
    )

    return [str(s)[:200] for s in result.get("suggestions", [])][:3]


async def icebreaker(me: dict, them: dict) -> str:
    system = 'Create one personalized icebreaker. Schema: {"icebreaker": str}'

    result = await _ask_json(
        f"ice-{me.get('id')}-{them.get('id')}",
        system,
        f"ME: {_profile_brief(me)}\nTHEM: {_profile_brief(them)}",
        {
            "icebreaker": f"Hey {them.get('name','')}, what got you into {(them.get('interests') or ['travel'])[0]}?"
        },
    )

    return str(result.get("icebreaker", ""))[:200]


# ---------- Safety ----------
async def moderate_message(text: str) -> dict:
    system = 'Classify message safety. Schema: {"is_safe": bool, "severity": str, "reason": str}'

    result = await _ask_json(
        "safety",
        system,
        f"MESSAGE: {text}",
        {"is_safe": True, "severity": "none", "reason": ""},
    )

    return {
        "is_safe": bool(result.get("is_safe", True)),
        "severity": str(result.get("severity", "none")),
        "reason": str(result.get("reason", ""))[:200],
    }


# ---------- Profile ----------
async def optimize_bio(user: dict) -> dict:
    system = 'Rewrite bio and give tips. Schema: {"bio": str, "tips": [str]}'

    result = await _ask_json(
        f"optimize-{user.get('id')}",
        system,
        _profile_brief(user),
        {
            "bio": user.get("bio", ""),
            "tips": ["Add hobbies", "Show personality", "Ask a question"],
        },
    )

    return {
        "bio": str(result.get("bio", ""))[:240],
        "tips": [str(t)[:140] for t in result.get("tips", [])][:3],
    }


# ---------- Behavior ----------
async def predict_engagement(history: list, me: dict, them: dict) -> dict:
    system = 'Predict engagement. Schema: {"interest_level": int, "ghosting_risk": int, "note": str}'

    convo = "\n".join(
        f"{'me' if m.get('sender_id') == me.get('id') else 'them'}: {m.get('text','')}"
        for m in history[-20:]
    ) or "(no messages yet)"

    result = await _ask_json(
        f"predict-{me.get('id')}-{them.get('id')}",
        system,
        convo,
        {"interest_level": 60, "ghosting_risk": 30, "note": "Conversation is steady."},
    )

    return {
        "interest_level": max(0, min(100, int(result.get("interest_level", 60)))),
        "ghosting_risk": max(0, min(100, int(result.get("ghosting_risk", 30)))),
        "note": str(result.get("note", ""))[:200],
    }
