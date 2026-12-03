"""Prepare a self-contained GitHub Pages site with same-origin item icons."""
import concurrent.futures
import json
import pathlib
import re
import shutil
import urllib.parse
import urllib.request
import time

ROOT = pathlib.Path(__file__).resolve().parents[1]
OUT = ROOT / "_site"
if OUT.exists():
    shutil.rmtree(OUT)
(OUT / "assets" / "icons").mkdir(parents=True)
html = (ROOT / "index.html").read_text(encoding="utf-8")
mapping = json.loads(re.search(r"const GAME_ICONS = (\{[^\n]+\});", html)[1])
catalog = json.loads(re.search(r"const CATALOG = (\[[^\n]+\]);", html)[1])
repos = {"tracker": "drarvindc/hayday-tracker", "trading": "03Kushagra/hayday-trading"}
wiki_aliases = {"tnt": ["TNT Barrel.png", "TNT.png"], "map-piece": ["Map Piece.png", "Map.png"],
                "mussel-meat": ["Mussel Meat.png", "Mussel.png", "Mussels.png"], "chicken-pho": ["Chicken Pho.png"]}
tool_sources = {
    "axe": [
        "https://haydayencyclopedia.weebly.com/uploads/6/1/9/8/61987563/203170.png",
        "https://www.helphome.net/hayday/icons/TID_AXE.png"
    ],
    "saw": [
        "https://haydayencyclopedia.weebly.com/uploads/6/1/9/8/61987563/7931198.png",
        "https://www.helphome.net/hayday/icons/TID_SAW.png"
    ],
    "dynamite": [
        "https://haydayencyclopedia.weebly.com/uploads/6/1/9/8/61987563/5252849.png",
        "https://www.helphome.net/hayday/icons/TID_DYNAMITE.png"
    ],
    "tnt": [
        "https://haydayencyclopedia.weebly.com/uploads/6/1/9/8/61987563/7439147.png",
        "https://www.helphome.net/hayday/icons/TID_DEMOLITION_CHARGE.png"
    ],
    "shovel": [
        "https://haydayencyclopedia.weebly.com/uploads/6/1/9/8/61987563/992818.png",
        "https://www.helphome.net/hayday/icons/TID_SHOVEL.png"
    ],
    "pickaxe": [
        "https://haydayencyclopedia.weebly.com/uploads/6/1/9/8/61987563/8059493.png",
        "https://www.helphome.net/hayday/icons/TID_TOOL_PICKAXE.png"
    ],
    "map-piece": [
        "https://haydayencyclopedia.weebly.com/uploads/6/1/9/8/61987563/3512074.png?130=",
        "https://www.helphome.net/hayday/icons/TID_TRAIN_ITEM_MAP_PIECE.png"
    ]
}

def urls(item):
    key = item["id"]
    yield from tool_sources.get(key, [])
    if key in mapping:
        source, path = mapping[key]
        if source in repos:
            yield f"https://raw.githubusercontent.com/{repos[source]}/main/{urllib.parse.quote(path)}"
            yield f"https://cdn.jsdelivr.net/gh/{repos[source]}@main/{urllib.parse.quote(path)}"
        elif source == "wiki":
            yield "https://hayday.fandom.com/wiki/Special:FilePath/" + urllib.parse.quote(path.replace(" ", "_"))
    for filename in wiki_aliases.get(key, [item["en"] + ".png"]):
        yield "https://hayday.fandom.com/wiki/Special:FilePath/" + urllib.parse.quote(filename.replace(" ", "_"))
def get(item):
    for url in dict.fromkeys(urls(item)):
        try:
            req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0 (compatible; HayDayFoodList/1.8 fan-site asset build)", "Accept": "image/*"})
            with urllib.request.urlopen(req, timeout=12) as res:
                data = res.read(3_000_001)
            if len(data) > 3_000_000:
                continue
            if data.startswith(b"\x89PNG\r\n\x1a\n"):
                ext = "png"
            elif data[:4] == b"RIFF" and data[8:12] == b"WEBP":
                ext = "webp"
            elif data.startswith(b"\xff\xd8\xff"):
                ext = "jpg"
            else:
                continue
            path = f"assets/icons/{item['id']}.{ext}"
            (OUT / path).write_bytes(data)
            return item["id"], path
        except Exception:
            continue
    return item["id"], None
with concurrent.futures.ThreadPoolExecutor(max_workers=12) as pool:
    results = dict(pool.map(get, catalog))
local = {k: v for k, v in results.items() if v}
missing = [i["en"] for i in catalog if not results.get(i["id"])]
print(f"Verified local images: {len(local)}/{len(catalog)}", flush=True)
print("Missing images:", ", ".join(missing), flush=True)
missing_tools = sorted(set(tool_sources) - set(local))
if missing_tools:
    raise SystemExit("Missing required tool icons: " + ", ".join(missing_tools))
if len(local) < 350:
    raise SystemExit("Too few verified images; refusing to deploy broken icon update")
html = html.replace("const LOCAL_ICONS = {};", "const LOCAL_ICONS = " + json.dumps(local, ensure_ascii=False) + ";", 1)
(OUT / "index.html").write_text(html, encoding="utf-8")
(OUT / ".nojekyll").touch()
(OUT / "assets" / "icon-report.json").write_text(json.dumps({"total":len(catalog), "verified":len(local), "missing":missing}, ensure_ascii=False, indent=2), encoding="utf-8")
