import urllib.request
import urllib.parse
import json
from pathlib import Path

AUDIO_DIR = Path("/root/projects/svoya-igra/static/audio")
AUDIO_DIR.mkdir(parents=True, exist_ok=True)

TRACKS = [
    ("track_1.mp3", "МакSим Знаешь ли ты"),
    ("track_2.mp3", "Король и Шут Кукла колдуна"),
    ("track_3.mp3", "Бумбокс Вахтерам"),
    ("track_4.mp3", "Скриптонит Положение"),
    ("track_5.mp3", "Miyagi I Got Love"),
    ("track_6.mp3", "Big Baby Tape Million"),
    ("track_7.mp3", "Инстасамка За деньги да"),
    ("track_8.mp3", "Oxxxymiron Город под подошвой"),
]

def download_tracks():
    for filename, query in TRACKS:
        target = AUDIO_DIR / filename
        if target.exists() and target.stat().st_size > 1000:
            print(f"[OK] {filename} already exists")
            continue

        print(f"Searching Deezer for: {query}...")
        url = f"https://api.deezer.com/search?q={urllib.parse.quote(query)}&limit=1"
        req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"})
        try:
            with urllib.request.urlopen(req, timeout=10) as resp:
                data = json.loads(resp.read().decode("utf-8"))
                items = data.get("data", [])
                if items:
                    preview_url = items[0]["preview"]
                    title = items[0]["title"]
                    artist = items[0]["artist"]["name"]
                    print(f"  Downloading: {artist} - {title} -> {filename}")
                    
                    audio_req = urllib.request.Request(preview_url, headers={"User-Agent": "Mozilla/5.0"})
                    with urllib.request.urlopen(audio_req, timeout=15) as a_resp:
                        target.write_bytes(a_resp.read())
                    print(f"  Saved {filename} ({target.stat().st_size} bytes)")
        except Exception as e:
            print(f"  Error downloading {query}: {e}")

if __name__ == "__main__":
    download_tracks()
