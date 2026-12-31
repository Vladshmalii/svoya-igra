import urllib.request
from pathlib import Path

BASE_IMG = Path("/root/projects/svoya-igra/static/images")
(BASE_IMG / "movies").mkdir(parents=True, exist_ok=True)
(BASE_IMG / "cars").mkdir(parents=True, exist_ok=True)
(BASE_IMG / "memes").mkdir(parents=True, exist_ok=True)

IMAGES = [
    # Movies & TV
    ("movies/home_alone.jpg", "https://images.unsplash.com/photo-1543584756-8f40a80c7b4f?w=700&q=80"),
    ("movies/matrix.jpg", "https://images.unsplash.com/photo-1526374965328-7f61d4dc18c5?w=700&q=80"),
    ("movies/interstellar.jpg", "https://images.unsplash.com/photo-1451187580459-43490279c0fa?w=700&q=80"),
    ("movies/breaking_bad.jpg", "https://images.unsplash.com/photo-1532187863486-abf9dbad1b69?w=700&q=80"),
    ("movies/peaky_blinders.jpg", "https://images.unsplash.com/photo-1507679799987-c73779587ccf?w=700&q=80"),
    ("movies/godfather.jpg", "https://images.unsplash.com/photo-1485846234645-a62644f84728?w=700&q=80"),
    ("movies/boomer.jpg", "https://images.unsplash.com/photo-1555215695-3004980ad54e?w=700&q=80"),
    ("movies/brat2.jpg", "https://images.unsplash.com/photo-1518709268805-4e9042af9f23?w=700&q=80"),

    # Cars
    ("cars/audi.jpg", "https://images.unsplash.com/photo-1603584173870-7f23fdae1b7a?w=700&q=80"),
    ("cars/supra.jpg", "https://images.unsplash.com/photo-1617814076367-b759c7d7e738?w=700&q=80"),
    ("cars/gelik.jpg", "https://images.unsplash.com/photo-1520050206274-a1ae44613e6d?w=700&q=80"),
    ("cars/cybertruck.jpg", "https://images.unsplash.com/photo-1560958089-b8a1929cea89?w=700&q=80"),
    ("cars/bmw_m.jpg", "https://images.unsplash.com/photo-1555215695-3004980ad54e?w=700&q=80"),
    ("cars/kopeyka.jpg", "https://images.unsplash.com/photo-1511919884226-fd3cad34687c?w=700&q=80"),
    ("cars/lambo.jpg", "https://images.unsplash.com/photo-1544829099-b9a0c07fad1a?w=700&q=80"),
    ("cars/ae86.jpg", "https://images.unsplash.com/photo-1552519507-da3b142c6e3d?w=700&q=80"),

    # Memes
    ("memes/smudge_cat.jpg", "https://images.unsplash.com/photo-1514888286974-6c03e2ca1dba?w=700&q=80"),
    ("memes/bober.jpg", "https://images.unsplash.com/photo-1500485035595-cbe6f645feb1?w=700&q=80"),
    ("memes/roll_safe.jpg", "https://images.unsplash.com/photo-1534528741775-53994a69daeb?w=700&q=80"),
    ("memes/popcat.jpg", "https://images.unsplash.com/photo-1573865526739-10659fec78a5?w=700&q=80"),
    ("memes/ricardo.jpg", "https://images.unsplash.com/photo-1534438327276-14e5300c3a48?w=700&q=80"),
    ("memes/distracted_bf.jpg", "https://images.unsplash.com/photo-1517841905240-472988babdf9?w=700&q=80"),
    ("memes/doge_cheems.jpg", "https://images.unsplash.com/photo-1583511655857-d19b40a7a54e?w=700&q=80"),
    ("memes/sigma.jpg", "https://images.unsplash.com/photo-1506794778202-cad84cf45f1d?w=700&q=80"),
]

def download_images():
    for rel_path, url in IMAGES:
        dest = BASE_IMG / rel_path
        if dest.exists() and dest.stat().st_size > 1000:
            continue
        try:
            req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"})
            with urllib.request.urlopen(req, timeout=10) as resp:
                dest.write_bytes(resp.read())
            print(f"[OK] Downloaded {rel_path} ({dest.stat().st_size} bytes)")
        except Exception as e:
            print(f"[ERR] Failed {rel_path}: {e}")

if __name__ == "__main__":
    download_images()
