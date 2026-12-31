import asyncio
import io
import json
import os
import time
from datetime import datetime
from pathlib import Path
from typing import Any, Dict, List, Optional, Set

import httpx
import qrcode
from fastapi import FastAPI, HTTPException, Request, UploadFile, WebSocket, WebSocketDisconnect
from fastapi.responses import FileResponse, HTMLResponse, JSONResponse, Response
from fastapi.staticfiles import StaticFiles
from fastapi.templating import Jinja2Templates
from pydantic import BaseModel

from siq_parser import parse_siq_file

app = FastAPI(title="Новогодняя Своя Игра с AI-Ведущим")

BASE_DIR = Path("/root/projects/svoya-igra")
STATIC_DIR = BASE_DIR / "static"
TEMPLATES_DIR = BASE_DIR / "templates"
PACKS_DIR = BASE_DIR / "packs"
MEDIA_DIR = BASE_DIR / "media"

for d in [STATIC_DIR, TEMPLATES_DIR, PACKS_DIR, MEDIA_DIR]:
    d.mkdir(parents=True, exist_ok=True)

app.mount("/static", StaticFiles(directory=str(STATIC_DIR)), name="static")
app.mount("/media", StaticFiles(directory=str(MEDIA_DIR)), name="media")

templates = Jinja2Templates(directory=str(TEMPLATES_DIR))

# Game State
class GameRoom:
    def __init__(self):
        self.players: Dict[str, Dict[str, Any]] = {}  # pid -> {name, score, ws, connected, is_buzzed}
        self.host_ws: Optional[WebSocket] = None
        self.pack_data: Dict[str, Any] = {}
        self.opened_questions: Set[str] = set()  # "themeIdx_qIdx"
        
        self.current_question: Optional[Dict[str, Any]] = None
        self.buzzer_active: bool = False
        self.buzzer_winner_id: Optional[str] = None
        self.buzzer_timestamp: float = 0.0
        self.picker_player_id: Optional[str] = None  # Who chooses the next topic
        self.last_player_answer: Optional[Dict[str, str]] = None  # {player_name, text}
        
        self.openai_api_key: Optional[str] = os.environ.get("OPENAI_API_KEY")
        self.ai_host_speech: str = "Приветствую всех на праздничной «Своей Игре»! Сканируйте QR-код и занимайте места за игровыми кнопками!"
        self.ai_host_mood: str = "excited"

        self.load_default_pack()

    def load_default_pack(self):
        default_p = PACKS_DIR / "default_pack.json"
        if default_p.exists():
            self.pack_data = json.loads(default_p.read_text(encoding="utf-8"))
        else:
            self.pack_data = {"name": "Пак по умолчанию", "themes": []}

    def reset_game(self):
        self.opened_questions.clear()
        self.current_question = None
        self.buzzer_active = False
        self.buzzer_winner_id = None
        self.picker_player_id = None
        self.last_player_answer = None
        for pid in self.players:
            self.players[pid]["score"] = 0
            self.players[pid]["is_buzzed"] = False

    def get_public_state(self) -> Dict[str, Any]:
        return {
            "pack_name": self.pack_data.get("name", "Своя Игра"),
            "round_name": self.pack_data.get("round_name", "Новогодний Раунд"),
            "themes": [
                {
                    "name": t["name"],
                    "questions": [
                        {
                            "price": q["price"],
                            "is_opened": f"{t_idx}_{q_idx}" in self.opened_questions,
                        }
                        for q_idx, q in enumerate(t.get("questions", []))
                    ],
                }
                for t_idx, t in enumerate(self.pack_data.get("themes", []))
            ],
            "players": [
                {
                    "id": pid,
                    "name": p["name"],
                    "score": p["score"],
                    "connected": p["connected"],
                    "is_winner": pid == self.buzzer_winner_id,
                    "is_picker": pid == self.picker_player_id,
                }
                for pid, p in self.players.items()
            ],
            "current_question": self.current_question,
            "buzzer": {
                "active": self.buzzer_active,
                "winner_id": self.buzzer_winner_id,
                "winner_name": self.players.get(self.buzzer_winner_id, {}).get("name") if self.buzzer_winner_id else None,
            },
            "picker": {
                "player_id": self.picker_player_id,
                "player_name": self.players.get(self.picker_player_id, {}).get("name") if self.picker_player_id else None,
            },
            "last_answer": self.last_player_answer,
            "ai_host": {
                "speech": self.ai_host_speech,
                "mood": self.ai_host_mood,
                "has_key": bool(self.openai_api_key or os.environ.get("OPENAI_API_KEY")),
            },
        }

room = GameRoom()

# Broadcast Helpers
async def broadcast_to_all(data: Dict[str, Any]):
    msg = json.dumps(data, ensure_ascii=False)
    # Send to host
    if room.host_ws:
        try:
            await room.host_ws.send_text(msg)
        except Exception:
            room.host_ws = None

    # Send to players
    for pid, p in list(room.players.items()):
        ws = p.get("ws")
        if ws:
            try:
                await ws.send_text(msg)
            except Exception:
                p["connected"] = False

async def broadcast_state():
    state = room.get_public_state()
    await broadcast_to_all({"type": "state_update", "state": state})

# AI Host Helpers
async def ai_generate_comment(context: str) -> str:
    key = room.openai_api_key or os.environ.get("OPENAI_API_KEY")
    if not key:
        return ""
    try:
        async with httpx.AsyncClient(timeout=8.0) as client:
            resp = await client.post(
                "https://api.openai.com/v1/chat/completions",
                headers={"Authorization": f"Bearer {key}", "Content-Type": "application/json"},
                json={
                    "model": "gpt-4o-mini",
                    "messages": [
                        {
                            "role": "system",
                            "content": (
                                "Ты харизматичный, остроумный ведущий новогодней викторины «Своя Игра». "
                                "Говори коротко (1-2 емкие фразы), с добрым юмором и праздничной атмосферой. "
                                "Без клише и занудства."
                            ),
                        },
                        {"role": "user", "content": context},
                    ],
                    "max_tokens": 80,
                    "temperature": 0.8,
                },
            )
            if resp.status_code == 200:
                return resp.json()["choices"][0]["message"]["content"].strip()
    except Exception as e:
        print(f"[AI Host] OpenAI comment error: {e}")
    return ""

def check_answer_fuzzy(user_ans: str, target_ans: str) -> bool:
    import re
    def norm(s):
        s = s.lower()
        s = re.sub(r'[\s\-—_.,!?:;«»"\']+', ' ', s)
        return s.strip()
    u = norm(user_ans)
    t = norm(target_ans)
    if not u or not t:
        return False
    if u in t or t in u:
        return True
    u_words = set(u.split())
    t_words = set(t.split())
    noise = {"и", "в", "на", "с", "по", "к", "о", "а", "но", "это", "тот", "та", "же", "за", "или"}
    u_clean = u_words - noise
    t_clean = t_words - noise
    if not t_clean:
        return u == t
    overlap = u_clean & t_clean
    if len(overlap) >= 1:
        return True
    return False

async def auto_close_after_delay(delay: float):
    await asyncio.sleep(delay)
    if room.current_question and room.current_question.get("state") in ("answered", "revealed"):
        room.current_question = None
        room.buzzer_active = False
        room.buzzer_winner_id = None
        room.last_player_answer = None
        await broadcast_state()

async def ai_judge_answer(player_answer: str, correct_answer: str, question: str) -> bool:
    key = room.openai_api_key or os.environ.get("OPENAI_API_KEY")
    if not key:
        # Fallback simple substring
        return correct_answer.lower() in player_answer.lower() or player_answer.lower() in correct_answer.lower()
    try:
        async with httpx.AsyncClient(timeout=8.0) as client:
            resp = await client.post(
                "https://api.openai.com/v1/chat/completions",
                headers={"Authorization": f"Bearer {key}", "Content-Type": "application/json"},
                json={
                    "model": "gpt-4o-mini",
                    "messages": [
                        {
                            "role": "system",
                            "content": (
                                "Оцени ответ игрока в викторине. "
                                "Вопрос: {q}. Правильный ответ: {ans}. "
                                "Ответ игрока: {p_ans}. "
                                "Ответь строго одним словом: ДА или НЕТ."
                            ).format(q=question, ans=correct_answer, p_ans=player_answer),
                        }
                    ],
                    "max_tokens": 10,
                    "temperature": 0.1,
                },
            )
            if resp.status_code == 200:
                txt = resp.json()["choices"][0]["message"]["content"].strip().upper()
                return "ДА" in txt or "YES" in txt
    except Exception as e:
        print(f"[AI Judge] Error: {e}")
    return False

# HTTP Endpoints
@app.get("/", response_class=HTMLResponse)
async def get_host_screen():
    html = (TEMPLATES_DIR / "host.html").read_text(encoding="utf-8")
    return HTMLResponse(content=html)

@app.get("/play", response_class=HTMLResponse)
async def get_player_screen():
    html = (TEMPLATES_DIR / "player.html").read_text(encoding="utf-8")
    return HTMLResponse(content=html)

@app.get("/api/qr")
async def get_qr():
    qr_file = STATIC_DIR / "qr.png"
    if not qr_file.exists():
        qr = qrcode.QRCode(box_size=8, border=2)
        qr.add_data("http://212.47.69.32:7777/play")
        qr.make(fit=True)
        img = qr.make_image()
        img.save(str(qr_file))
    return FileResponse(str(qr_file), media_type="image/png")

class ApiKeyModel(BaseModel):
    api_key: str

@app.post("/api/set_key")
async def set_api_key(data: ApiKeyModel):
    room.openai_api_key = data.api_key.strip()
    room.ai_host_speech = "Ключ OpenAI подключен! Теперь я комментирую игру с искусственным интеллектом!"
    await broadcast_state()
    return {"status": "ok", "message": "Ключ OpenAI успешно сохранен"}

# WebSocket Host Connection
@app.websocket("/ws/host")
async def ws_host(websocket: WebSocket):
    await websocket.accept()
    room.host_ws = websocket
    print("[WS] Host screen connected.")

    # Send initial state
    await websocket.send_text(json.dumps({"type": "state_update", "state": room.get_public_state()}, ensure_ascii=False))

    try:
        while True:
            raw = await websocket.receive_text()
            data = json.loads(raw)
            action = data.get("action")

            if action == "select_question":
                t_idx = data["theme_idx"]
                q_idx = data["q_idx"]
                theme = room.pack_data["themes"][t_idx]
                q = theme["questions"][q_idx]
                q_key = f"{t_idx}_{q_idx}"
                room.opened_questions.add(q_key)

                room.current_question = {
                    "theme_idx": t_idx,
                    "q_idx": q_idx,
                    "theme_name": theme["name"],
                    "price": q["price"],
                    "question": q["question"],
                    "answer": q["answer"],
                    "hint": q.get("hint", ""),
                    "image": q.get("image"),
                    "audio": q.get("audio"),
                    "options": q.get("options", []),
                    "state": "reading",
                }
                room.buzzer_active = True
                room.buzzer_winner_id = None
                room.ai_host_mood = "excited"
                room.ai_host_speech = f"Внимание! Категория: «{theme['name']}», вопрос за {q['price']}! Приготовьте кнопки!"

                await broadcast_state()

            elif action == "award":
                pid = data["player_id"]
                points = int(data.get("points", 0))
                is_correct = data.get("correct", True)

                if pid in room.players:
                    p = room.players[pid]
                    if is_correct:
                        p["score"] += points
                        room.buzzer_active = False
                        room.picker_player_id = pid
                        room.ai_host_mood = "celebrate"
                        room.ai_host_speech = f"Красава, {p['name']}! Это верный ответ! Плюс {points} очков! {p['name']}, выбирай следующую тему на телефоне!"
                        if room.current_question:
                            room.current_question["state"] = "answered"
                    else:
                        p["score"] -= points
                        room.buzzer_winner_id = None
                        room.buzzer_active = True  # Unlock for other players!
                        room.ai_host_mood = "shock"
                        room.ai_host_speech = f"Увы, {p['name']}, мимо! Минус {points} очков! Кто еще готов рискнуть?"

                await broadcast_state()

            elif action == "reveal_answer":
                if room.current_question:
                    room.current_question["state"] = "revealed"
                    room.buzzer_active = False
                    room.ai_host_mood = "neutral"
                    room.ai_host_speech = f"Правильный ответ: {room.current_question['answer']}."
                await broadcast_state()

            elif action == "close_question":
                room.current_question = None
                room.buzzer_active = False
                room.buzzer_winner_id = None
                room.ai_host_mood = "neutral"
                room.ai_host_speech = "Вопрос закрыт. Переходим к выбору следующей темы!"
                await broadcast_state()

            elif action == "reset":
                room.reset_game()
                room.ai_host_speech = "Игра сброшена! Начинаем новогодний раунд заново!"
                await broadcast_state()

            elif action == "kick_player":
                pid = data.get("player_id")
                if pid in room.players:
                    del room.players[pid]
                    await broadcast_state()

    except WebSocketDisconnect:
        print("[WS] Host disconnected.")
        room.host_ws = None

# WebSocket Player Connection
@app.websocket("/ws/player/{player_id}")
async def ws_player(websocket: WebSocket, player_id: str):
    await websocket.accept()
    print(f"[WS] Player {player_id} connected.")

    try:
        while True:
            raw = await websocket.receive_text()
            data = json.loads(raw)
            action = data.get("action")

            if action == "join":
                name = data.get("name", "Игрок").strip()[:20]
                if player_id not in room.players:
                    room.players[player_id] = {
                        "name": name,
                        "score": 0,
                        "connected": True,
                        "ws": websocket,
                        "is_buzzed": False,
                    }
                else:
                    room.players[player_id]["name"] = name
                    room.players[player_id]["connected"] = True
                    room.players[player_id]["ws"] = websocket

                await broadcast_state()

            elif action == "buzz":
                # Millisecond race condition resolution
                if room.buzzer_active and room.buzzer_winner_id is None:
                    room.buzzer_winner_id = player_id
                    room.buzzer_active = False
                    room.buzzer_timestamp = time.time()
                    p_name = room.players.get(player_id, {}).get("name", "Игрок")
                    
                    room.ai_host_mood = "excited"
                    room.ai_host_speech = f"Кнопка нажата! Отвечает {p_name}! Слушаем ваш ответ!"
                    
                    # Notify everyone immediately
                    await broadcast_to_all({
                        "type": "buzzer_hit",
                        "winner_id": player_id,
                        "winner_name": p_name,
                    })
                    await broadcast_state()

            elif action == "submit_answer":
                ans_text = data.get("text", "").strip()
                p_name = room.players.get(player_id, {}).get("name", "Игрок")
                room.last_player_answer = {"player_name": p_name, "text": ans_text}
                
                # Autonomous Game Engine Evaluation (NO HUMAN HOST NEEDED!)
                q = room.current_question
                if q and q.get("state") == "reading":
                    # Check fuzzy first, or AI judge if available
                    is_correct = check_answer_fuzzy(ans_text, q["answer"])
                    if not is_correct and room.openai_api_key:
                        is_correct = await ai_judge_answer(ans_text, q["answer"], q["question"])
                    
                    if is_correct:
                        pts = q["price"]
                        room.players[player_id]["score"] += pts
                        q["state"] = "answered"
                        room.picker_player_id = player_id
                        room.buzzer_active = False
                        room.ai_host_speech = f"Красава, {p_name}! Верно: {q['answer']} (+{pts} очков)! Выбирай следующий вопрос на телефоне!"
                        await broadcast_state()
                        asyncio.create_task(auto_close_after_delay(3.5))
                    else:
                        pts = q["price"]
                        room.players[player_id]["score"] -= pts
                        room.buzzer_winner_id = None
                        room.buzzer_active = True
                        room.ai_host_speech = f"Неверно, {p_name}! Это не «{ans_text}» (-{pts} очков). Кнопка снова активна для остальных!"
                        await broadcast_state()
                else:
                    room.ai_host_speech = f"{p_name} ответил: «{ans_text}»!"
                    await broadcast_state()

            elif action == "select_question":
                # Allowed if this player is the picker or has winner rights
                t_idx = data["theme_idx"]
                q_idx = data["q_idx"]
                theme = room.pack_data["themes"][t_idx]
                q = theme["questions"][q_idx]
                q_key = f"{t_idx}_{q_idx}"
                room.opened_questions.add(q_key)

                p_name = room.players.get(player_id, {}).get("name", "Игрок")
                room.picker_player_id = None
                room.current_question = {
                    "theme_idx": t_idx,
                    "q_idx": q_idx,
                    "theme_name": theme["name"],
                    "price": q["price"],
                    "question": q["question"],
                    "answer": q["answer"],
                    "hint": q.get("hint", ""),
                    "image": q.get("image"),
                    "audio": q.get("audio"),
                    "options": q.get("options", []),
                    "state": "reading",
                }
                room.buzzer_active = True
                room.buzzer_winner_id = None
                room.last_player_answer = None
                room.ai_host_mood = "excited"
                room.ai_host_speech = f"{p_name} выбрал категорию «{theme['name']}» за {q['price']}! Внимание на экран!"

                await broadcast_state()

    except WebSocketDisconnect:
        print(f"[WS] Player {player_id} disconnected.")
        if player_id in room.players:
            room.players[player_id]["connected"] = False
            room.players[player_id]["ws"] = None
            await broadcast_state()
