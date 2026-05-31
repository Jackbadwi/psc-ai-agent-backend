"""
PSC AI-Agent — FastAPI Backend  v1.1.0
────────────────────────────────────────
AI  : OpenRouter  (رایگان، OpenAI-compatible)
       https://openrouter.ai
HOST: Render      (رایگان، Dockerfile-based)
       https://render.com
DB  : Supabase    (بدون تغییر)
"""

from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel
from typing import Optional, List
import httpx, os, json, asyncio
from datetime import datetime

# ─── App ──────────────────────────────────────────────
app = FastAPI(
    title="PSC AI-Agent API",
    description="Backend — OpenRouter + Supabase",
    version="1.1.0",
)

# ─── CORS ─────────────────────────────────────────────
ALLOWED_ORIGINS = [
    "http://localhost:5173",
    "http://localhost:4173",
    os.getenv("FRONTEND_URL", "https://psc-ai-agent.vercel.app"),
]
app.add_middleware(
    CORSMiddleware,
    allow_origins=ALLOWED_ORIGINS,
    allow_origin_regex=r"https://.*\.vercel\.app",
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# ─── Environment Variables ────────────────────────────
# قبلاً: GROQ_API_KEY + GROQ_API_URL
# الان:  AI_API_KEY  + AI_API_URL  (اسم‌های عمومی‌تر)
AI_API_KEY   = os.getenv("AI_API_KEY", "")
AI_API_URL   = os.getenv("AI_API_URL",
               "https://openrouter.ai/api/v1/chat/completions")
AI_MODEL     = os.getenv("AI_MODEL",
               "meta-llama/llama-3.1-8b-instruct:free")

SUPABASE_URL = os.getenv("SUPABASE_URL", "")
SUPABASE_KEY = os.getenv("SUPABASE_ANON_KEY", "")

# ─── Pydantic Models ──────────────────────────────────
class Message(BaseModel):
    role: str
    content: str

class ChatRequest(BaseModel):
    messages: List[Message]
    system_prompt: str
    lang: str = "fa"
    user_id: Optional[str] = None

class ProfileSaveRequest(BaseModel):
    user_id: str
    profile: dict

# ─── Health ───────────────────────────────────────────
@app.get("/health")
async def health():
    """UptimeRobot / Render health-check endpoint."""
    return {
        "status": "ok",
        "version": "1.1.0",
        "timestamp": datetime.utcnow().isoformat(),
        "model": AI_MODEL,
        "ai_configured": bool(AI_API_KEY),
        "supabase_configured": bool(SUPABASE_URL),
    }

@app.get("/")
async def root():
    return {"service": "PSC AI-Agent API", "version": "1.1.0", "status": "running"}

# ─── Chat ─────────────────────────────────────────────
@app.post("/api/chat")
async def chat(req: ChatRequest):
    if not AI_API_KEY:
        raise HTTPException(500, "AI_API_KEY not configured on server")

    api_messages = [{"role": "system", "content": req.system_prompt}]
    for m in req.messages:
        api_messages.append({"role": m.role, "content": m.content})

    payload = {
        "model": AI_MODEL,
        "messages": api_messages,
        "max_tokens": 1024,
        "temperature": 0.7,
    }

    # OpenRouter needs these extra headers (Groq did not)
    headers = {
        "Authorization": f"Bearer {AI_API_KEY}",
        "Content-Type": "application/json",
        "HTTP-Referer": os.getenv("FRONTEND_URL", "https://psc-ai-agent.vercel.app"),
        "X-Title": "PSC AI-Agent",
    }

    async with httpx.AsyncClient(timeout=30.0) as client:
        try:
            res = await client.post(AI_API_URL, headers=headers, json=payload)
            res.raise_for_status()
            data = res.json()
            reply = data["choices"][0]["message"]["content"]

            if req.user_id and SUPABASE_URL:
                asyncio.create_task(
                    _save_log(req.user_id,
                              req.messages[-1].content, reply))

            return {"reply": reply, "model": AI_MODEL,
                    "usage": data.get("usage", {})}

        except httpx.HTTPStatusError as e:
            raise HTTPException(e.response.status_code,
                                f"AI API error: {e.response.text}")
        except httpx.TimeoutException:
            raise HTTPException(504, "AI API timeout — please retry")
        except Exception as e:
            raise HTTPException(500, str(e))

# ─── Profile (Supabase — بدون تغییر) ─────────────────
@app.post("/api/profile/save")
async def save_profile(req: ProfileSaveRequest):
    if not SUPABASE_URL:
        return {"saved": False, "reason": "Supabase not configured"}
    async with httpx.AsyncClient(timeout=10.0) as client:
        r = await client.post(
            f"{SUPABASE_URL}/rest/v1/profiles",
            headers={"apikey": SUPABASE_KEY,
                     "Authorization": f"Bearer {SUPABASE_KEY}",
                     "Content-Type": "application/json",
                     "Prefer": "resolution=merge-duplicates"},
            json={"user_id": req.user_id,
                  "profile_data": json.dumps(req.profile),
                  "updated_at": datetime.utcnow().isoformat()},
        )
        return {"saved": r.status_code in (200, 201)}

@app.get("/api/profile/{user_id}")
async def get_profile(user_id: str):
    if not SUPABASE_URL:
        raise HTTPException(503, "Supabase not configured")
    async with httpx.AsyncClient(timeout=10.0) as client:
        r = await client.get(
            f"{SUPABASE_URL}/rest/v1/profiles",
            headers={"apikey": SUPABASE_KEY,
                     "Authorization": f"Bearer {SUPABASE_KEY}"},
            params={"user_id": f"eq.{user_id}",
                    "select": "profile_data,updated_at"},
        )
        data = r.json()
        if data:
            return {"profile": json.loads(data[0]["profile_data"]),
                    "updated_at": data[0]["updated_at"]}
        raise HTTPException(404, "Profile not found")

# ─── Models list ──────────────────────────────────────
@app.get("/api/models")
async def list_models():
    return {
        "models": [
            {"id": "meta-llama/llama-3.1-8b-instruct:free",
             "name": "Llama 3.1 8B (Free)", "provider": "OpenRouter"},
            {"id": "meta-llama/llama-3.2-3b-instruct:free",
             "name": "Llama 3.2 3B (Free)", "provider": "OpenRouter"},
            {"id": "mistralai/mistral-7b-instruct:free",
             "name": "Mistral 7B (Free)",   "provider": "OpenRouter"},
            {"id": "google/gemma-2-9b-it:free",
             "name": "Gemma 2 9B (Free)",   "provider": "OpenRouter"},
            {"id": "qwen/qwen-2.5-7b-instruct:free",
             "name": "Qwen 2.5 7B (Free)",  "provider": "OpenRouter"},
        ],
        "current": AI_MODEL,
    }

# ─── Helper ───────────────────────────────────────────
async def _save_log(user_id, user_msg, ai_reply):
    if not SUPABASE_URL:
        return
    async with httpx.AsyncClient(timeout=5.0) as client:
        await client.post(
            f"{SUPABASE_URL}/rest/v1/chat_logs",
            headers={"apikey": SUPABASE_KEY,
                     "Authorization": f"Bearer {SUPABASE_KEY}",
                     "Content-Type": "application/json"},
            json={"user_id": user_id,
                  "user_message": user_msg[:500],
                  "ai_reply": ai_reply[:1000],
                  "created_at": datetime.utcnow().isoformat()},
        )
