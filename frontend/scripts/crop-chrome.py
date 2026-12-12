from pathlib import Path
from PIL import Image

ROOT = Path(__file__).resolve().parent.parent
SRC = ROOT / "src/assets/pixel-dungeon/interfaces/chrome.png"
OUT = ROOT / "src/assets/pixel-dungeon/interfaces/chrome"

PATCHES = {
    "window": (0, 0, 20, 20),
    "window_silver": (86, 0, 22, 22),
    "toast": (20, 0, 9, 9),
    "toast_tr": (20, 9, 9, 9),
    "toast_tr_heavy": (29, 9, 9, 9),
    "toast_white": (29, 0, 9, 9),
    "red_button": (38, 0, 6, 6),
    "grey_button": (38, 6, 6, 6),
    "tag": (22, 18, 16, 14),
    "gem": (0, 32, 32, 32),
    "scroll": (32, 32, 32, 32),
    "tab_set": (64, 0, 20, 20),
    "tab_selected": (65, 22, 8, 13),
    "tab_unselected": (75, 22, 8, 13),
}

TAGS = {
    "tag_danger": (0xC0, 0x38, 0x38),
    "tag_resume": (0xA3, 0xA6, 0x95),
    "tag_loot": (0x18, 0x58, 0x98),
}

OUT.mkdir(parents=True, exist_ok=True)
sheet = Image.open(SRC).convert("RGBA")
for name, (x, y, w, h) in PATCHES.items():
    sheet.crop((x, y, x + w, y + h)).save(OUT / f"{name}.png")
    print(name)

tag = sheet.crop(PATCHES["tag"][0:2] + (PATCHES["tag"][0] + 16, PATCHES["tag"][1] + 14))
for name, (r, g, b) in TAGS.items():
    px = tag.copy()
    pix = px.load()
    for y in range(px.height):
        for x in range(px.width):
            pr, pg, pb, pa = pix[x, y]
            pix[x, y] = (pr * r // 255, pg * g // 255, pb * b // 255, pa)
    px.save(OUT / f"{name}.png")
    print(name)
