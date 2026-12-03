# Copyright (C) 2026 ArtemNikov
#
"""Import SPD buff names/descriptions into the frontend locales.

For every buff icon spec (`app.engine.game.buff_icons`) with an SPD message
namespace, copies all `<namespace>.*` strings from SPD's actors/items message
bundles into `frontend/src/locales/<lang>/translation.json` under
`buffs.<effect key>.<message key>`. Strings keep SPD's Formatter syntax and
`_highlight_` markup; the client formats and renders them.

Run from backend/:  venv/bin/python scripts/export_buff_locales.py
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

BACKEND = Path(__file__).resolve().parents[1]
ROOT = BACKEND.parent
sys.path.insert(0, str(BACKEND))

from app.engine.game.buff_icons import BUFF_SPECS, FIELD_SPECS  # noqa: E402

MESSAGES = ROOT / "shattered-pixel-dungeon/core/src/main/assets/messages"
BUNDLES = ("actors/actors", "items/items", "plants/plants")
LANGS = {"en": "", "ru": "_ru"}
LOCALES = ROOT / "frontend/src/locales"

# Buffs that exist only in this port (no SPD class / message bundle).
PORT_ONLY = {
    "en": {
        "nourished": {
            "name": "nourished",
            "desc": "Nourished. Healing while standing still is doubled, and you slowly recover HP even in combat.",
        },
        "stagger": {
            "name": "staggered",
            "desc": "Staggered by a heavy blow, unable to act for a moment.",
        },
    },
    "ru": {
        "nourished": {
            "name": "сытость",
            "desc": "Сытость. Лечение в покое ускорено вдвое, а в бою вы медленно восстанавливаете здоровье.",
        },
        "stagger": {
            "name": "оглушение",
            "desc": "Оглушены тяжёлым ударом и на мгновение не можете действовать.",
        },
    },
}


def _unescape(value: str) -> str:
    out, i = [], 0
    while i < len(value):
        ch = value[i]
        if ch == "\\" and i + 1 < len(value):
            nxt = value[i + 1]
            if nxt == "n":
                out.append("\n")
            elif nxt == "t":
                out.append("\t")
            elif nxt == "u" and i + 5 < len(value):
                out.append(chr(int(value[i + 2:i + 6], 16)))
                i += 4
            else:
                out.append(nxt)
            i += 2
            continue
        out.append(ch)
        i += 1
    return "".join(out)


def load_properties(suffix: str) -> dict:
    props: dict = {}
    for bundle in BUNDLES:
        path = MESSAGES / f"{bundle}{suffix}.properties"
        if not path.exists():
            continue
        for line in path.read_text(encoding="utf-8").splitlines():
            line = line.strip()
            if not line or line.startswith("#") or "=" not in line:
                continue
            key, value = line.split("=", 1)
            props[key.strip()] = _unescape(value)
    return props


def spec_namespaces() -> dict:
    out: dict = {}
    for spec in list(BUFF_SPECS.values()) + [f.spec for f in FIELD_SPECS]:
        if spec.msg:
            out[spec.key] = spec.msg
    return out


def build(lang: str, suffix: str, english: dict) -> dict:
    props = load_properties(suffix)
    result: dict = {}
    for key, ns in sorted(spec_namespaces().items()):
        prefix = ns + "."
        entries = {k[len(prefix):]: v for k, v in english.items() if k.startswith(prefix) and "." not in k[len(prefix):]}
        if not entries:
            raise SystemExit(f"no SPD strings for {key} ({ns})")
        result[key] = {sub: props.get(prefix + sub, en_value) for sub, en_value in sorted(entries.items())}
    for key, strings in PORT_ONLY[lang].items():
        result[key] = dict(strings)
    return result


def main() -> None:
    english = load_properties("")
    for lang, suffix in LANGS.items():
        path = LOCALES / lang / "translation.json"
        data = json.loads(path.read_text(encoding="utf-8"))
        data["buffs"] = build(lang, suffix, english)
        data.pop("buff", None)
        path.write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        print(f"{lang}: {len(data['buffs'])} buffs -> {path}")


if __name__ == "__main__":
    main()
