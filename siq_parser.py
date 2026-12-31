"""Reads SIGame .siq packs (zip + content.xml, format 4 and 5) into the game's pack structure."""
import hashlib
import shutil
import xml.etree.ElementTree as ET
import zipfile
from pathlib import Path
from urllib.parse import quote, unquote

FOLDERS = {"image": "Images", "audio": "Audio", "voice": "Audio", "video": "Video"}
FINAL_PRICE = 1000  # finals are bet-based in SIGame (price 0); we play them as normal questions


def parse_siq_file(siq_path: Path, media_dir: Path, media_url: str) -> dict:
    """Unpacks referenced media into media_dir and returns {name, rounds}."""
    with zipfile.ZipFile(siq_path) as z:
        root = ET.fromstring(z.read("content.xml"))
        for el in root.iter():  # drop XML namespaces
            el.tag = el.tag.split("}")[-1]
        entries = {unquote(n): n for n in z.namelist()}

        def block(kind: str, value: str, is_ref: bool):
            """One piece of content: {type, value}. None if empty or the file is missing."""
            kind = "audio" if kind == "voice" else (kind or "text")
            if kind not in FOLDERS:
                return {"type": "text", "value": value} if value else None
            if not is_ref:
                return {"type": kind, "value": value} if value.startswith(("http://", "https://")) else None
            entry = entries.get(f"{FOLDERS[kind]}/{value}") or entries.get(f"{FOLDERS[kind]}/{quote(value)}")
            if not entry:
                return None
            # hashed file name: nothing from the archive ever becomes a path or needs URL escaping
            name = hashlib.md5(entry.encode()).hexdigest() + Path(value).suffix.lower()
            target = media_dir / name
            if not target.exists():
                media_dir.mkdir(parents=True, exist_ok=True)
                part = target.with_suffix(".part")
                with z.open(entry) as src, open(part, "wb") as dst:
                    shutil.copyfileobj(src, dst)
                part.replace(target)
            return {"type": kind, "value": f"{media_url}/{name}"}

        def blocks(items):
            found = []
            for it in items:
                raw = (it.text or "").strip()
                is_ref = it.get("isRef", "").lower() == "true" or raw.startswith("@")
                found.append(block(it.get("type", ""), raw.lstrip("@"), is_ref))
            return [b for b in found if b]

        def question(q, final: bool):
            params = {p.get("name"): p for p in q.findall("params/param")}
            content, reveal, options = [], [], []
            if params:  # format 5
                content = blocks(params["question"].findall("item")) if "question" in params else []
                if "answer" in params:
                    reveal = blocks(params["answer"].findall("item"))
            else:  # format 4: everything after the "marker" atom belongs to the answer
                target = content
                for atom in q.findall("scenario/atom"):
                    if atom.get("type") == "marker":
                        target = reveal
                        continue
                    target.extend(blocks([atom]))

            right = [a.text.strip() for a in q.findall("right/answer") if a.text and a.text.strip()]
            answer_type = params["answerType"].text if "answerType" in params else "text"
            if answer_type == "select" and "answerOptions" in params:
                for p in params["answerOptions"].findall("param"):
                    parts = blocks(p.findall("item"))
                    text = " ".join(b["value"] for b in parts if b["type"] == "text")
                    options.append({"key": p.get("name"), "text": text or p.get("name")})
                    media = [b for b in parts if b["type"] != "text"]
                    if media:
                        content += [{"type": "text", "value": f"{p.get('name')}:"}] + media

            correct = next((o["text"] for o in options if right and o["key"] == right[0]), None)
            deviation = params["answerDeviation"].text if "answerDeviation" in params else 0
            price = int(q.get("price") or 0)
            tap = None
            image = next((b["value"] for b in content if b["type"] == "image"), None)
            if answer_type == "point" and right and image:  # "find it on the picture": right is "x,y,aspect"
                x, y, aspect = (float(v) for v in right[0].split(","))
                tap = {"image": image, "point": [x, y, aspect]}
                reveal = reveal + [{"type": "image", "value": image, "point": [x, y]}]
                correct = "место отмечено на картинке"
            return {
                "price": price if price > 0 else (FINAL_PRICE if final else 100),
                "content": content or [{"type": "text", "value": "Вопрос без содержимого"}],
                "reveal": reveal,
                "answer": correct or (right[0] if right else "Ответ показан на экране"),
                "accept": [correct] if correct else right,
                "options": [o["text"] for o in options],
                "answer_type": answer_type,
                "deviation": float(deviation or 0),
                "tap": tap,
            }

        rounds = []
        for r in root.findall("rounds/round"):
            final = r.get("type") == "final"
            themes = []
            for t in r.findall("themes/theme"):
                questions = [question(q, final) for q in t.findall("questions/question")]
                if questions:
                    themes.append({"name": t.get("name", "Тема"), "questions": questions})
            if themes:
                rounds.append({"name": r.get("name") or f"Раунд {len(rounds) + 1}", "themes": themes})

    if not rounds:
        raise ValueError(f"No questions found in {siq_path.name}")
    return {"name": root.get("name") or siq_path.stem, "rounds": rounds}
