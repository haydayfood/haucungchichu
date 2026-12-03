"""Prepare a self-contained GitHub Pages site with same-origin item icons."""
import concurrent.futures
import json
import pathlib
import re
import shutil
import urllib.parse
import urllib.request
import time
import hashlib
import functools
from html.parser import HTMLParser
import threading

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
                "mussel-meat": ["Mussel Meat.png"], "chicken-pho": ["Noodle Soup.png"],
                "coin": ["Coins.png", "Coin.png"], "golden-voucher": ["Golden Voucher.png", "Gold Voucher.png"],
                "chick-voucher": ["Chick Voucher.png", "Chick Voucher Farm Pass.png"]}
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

# The wiki file names are case sensitive. Direct CDN paths avoid FilePath redirects.
def wiki_urls(filename):
    name = filename.replace(" ", "_")
    digest = hashlib.md5(name.encode("utf-8")).hexdigest()
    path = urllib.parse.quote(name)
    yield f"https://static.wikia.nocookie.net/hayday/images/{digest[0]}/{digest[:2]}/{path}/revision/latest"
    yield f"https://static.wikia.nocookie.net/hayday/images/{digest[0]}/{digest[:2]}/{path}"
    yield "https://hayday.fandom.com/wiki/Special:FilePath/" + path

def norm_name(name):
    return re.sub(r"[^a-z0-9]", "", name.lower())

class ItemImages(HTMLParser):
    def __init__(self, base):
        super().__init__(convert_charrefs=True)
        self.base = base
        self.images = {}
    def handle_starttag(self, tag, attrs):
        if tag != "img":
            return
        a = dict(attrs)
        key = norm_name(a.get("alt") or a.get("title") or "")
        if not key:
            return
        for v in (a.get("data-src"), a.get("data-original"), a.get("src")):
            if v and not v.startswith("data:"):
                url = urllib.parse.urljoin(self.base, v)
                if urllib.parse.urlparse(url).scheme == "https":
                    self.images.setdefault(key, []).append(url)

page_lock = threading.Lock()
@functools.lru_cache(maxsize=8)
def page_images(url):
    try:
        req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0", "Accept": "text/html"})
        with urllib.request.urlopen(req, timeout=15) as response:
            parser = ItemImages(response.geturl())
            parser.feed(response.read(8_000_000).decode("utf-8", errors="replace"))
        return parser.images
    except Exception:
        return {}

def named_images(item):
    # Never substitute a differently named image or use search-result thumbnails.
    keys = [norm_name(item["en"])]
    if item["id"] == "coin":
        keys += ["coins"]
    if item["id"] == "golden-voucher":
        keys += ["goldvoucher"]
    if item["id"] == "mussel-meat":
        pages = ["https://haydayinfo.com/en/items/", "https://haydayinfo.com/en/ratio/", "https://haydayinfo.com/en/recipe/"]
    elif item.get("currency"):
        pages = ["https://hayday.fandom.com/wiki/Currencies", "https://hayday.fandom.com/wiki/Voucher"]
    elif item.get("seasonal"):
        pages = ["https://hayday.fandom.com/wiki/Gift_Wrapping_Station", "https://hayday.fandom.com/wiki/Easter_Egg_Maker"]
    else:
        pages = ["https://haydayinfo.com/en/items/"]
    for page in pages:
        with page_lock:
            images = page_images(page)
        for k in keys:
            yield from images.get(k, [])

def urls(item):
    key = item["id"]
    yield from tool_sources.get(key, [])
    if key in mapping:
        source, path = mapping[key]
        if source in repos:
            yield f"https://raw.githubusercontent.com/{repos[source]}/main/{urllib.parse.quote(path)}"
            yield f"https://cdn.jsdelivr.net/gh/{repos[source]}@main/{urllib.parse.quote(path)}"
        elif source == "wiki":
            yield from wiki_urls(path)
    for filename in wiki_aliases.get(key, [item["en"] + ".png"]):
        yield from wiki_urls(filename)
    yield from named_images(item)
def get(item):
    for url in dict.fromkeys(urls(item)):
        try:
            req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0 (compatible; HayDayFoodList/2.5 fan-site asset build)", "Accept": "image/*"})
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
            print(f"Icon {item['id']}: {url}", flush=True)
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
(OUT / "assets" / "icon-report.json").write_text(json.dumps({"total":len(catalog), "verified":len(local), "missing":missing, "missing_ids":[i["id"] for i in catalog if not results.get(i["id"])]}, ensure_ascii=False, indent=2), encoding="utf-8")
