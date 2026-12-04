# Copyright (C) 2026 ArtemNikov
#
"""SPD BuffIndicator port: icon, tint, fade, text and order of buff icons."""

import pytest

from app.engine.game.buff_icons import collect_effects
from app.engine.game.buff_icons.spec import BI
from app.engine.manager import GameInstance


def _player():
    g = GameInstance("buff-icons")
    return g, g.add_player("p1", "Hero")


def _by_key(effects):
    return {e.key: e for e in effects}


def test_flavour_buff_icon_tint_fade_text():
    _, p = _player()
    p.add_buff("haste", duration=10.0)
    eff = _by_key(collect_effects(p))["haste"]
    assert eff.icon == BI.HASTE
    assert (eff.tint.rm, eff.tint.gm, eff.tint.bm) == (1.0, 0.8, 0.0)
    assert eff.fade == pytest.approx(0.5)
    assert eff.text == "10"
    assert eff.kind == "positive"
    assert eff.msg == "actors.buffs.haste"
    assert eff.desc[0].key == "desc" and eff.desc[0].args == [10]


def test_fade_never_negative_when_longer_than_duration():
    _, p = _player()
    p.add_buff("mind_vision", duration=40.0)
    assert _by_key(collect_effects(p))["mind_vision"].fade == 0.0


def test_hunger_icon_states():
    _, p = _player()
    p.hunger = 100.0
    assert "hunger" not in _by_key(collect_effects(p))
    p.hunger = 300.0
    eff = _by_key(collect_effects(p))["hunger"]
    assert eff.icon == BI.HUNGER
    assert [d.key for d in eff.desc] == ["desc_intro_hungry", "desc"]
    p.hunger = 450.0
    eff = _by_key(collect_effects(p))["hunger"]
    assert eff.icon == BI.STARVATION
    assert eff.desc[0].key == "desc_intro_starving"


def test_alias_keys_share_one_icon():
    _, p = _player()
    p.add_buff("chilled", duration=5.0)
    eff = _by_key(collect_effects(p))["chill"]
    assert eff.icon == BI.FROST
    assert eff.desc[0].args == [5, 50.0]


def test_poison_shows_turns_text_without_fade():
    _, p = _player()
    p.add_buff("poison", duration=7.0)
    eff = _by_key(collect_effects(p))["poison"]
    assert eff.icon == BI.POISON
    assert eff.text == "7"
    assert eff.fade == 0.0
    assert eff.kind == "negative"


def test_order_is_stable_and_new_icons_append():
    _, p = _player()
    p.add_buff("bless", duration=10.0)
    p.add_buff("haste", duration=10.0)
    p.active_effects = collect_effects(p)
    assert [e.key for e in p.active_effects] == ["bless", "haste"]
    p.buffs.reverse()
    p.add_buff("levitation", duration=10.0)
    effects = collect_effects(p, p.active_effects)
    assert [e.key for e in effects] == ["bless", "haste", "levitation"]


def test_ascension_tint_and_desc_follow_stacks():
    _, p = _player()
    p.add_buff("ascension", duration=99999.0, level=0)
    eff = _by_key(collect_effects(p))["ascension"]
    assert eff.icon == BI.AMULET
    assert (eff.tint.rm, eff.tint.gm, eff.tint.bm) == (0.5, 1.0, 0.0)
    assert [d.key for d in eff.desc] == ["desc", "desc_clear"]
    p.buffs[-1].level = 16
    eff = _by_key(collect_effects(p))["ascension"]
    assert (eff.tint.rm, eff.tint.gm, eff.tint.bm) == (1.0, 0.0, 0.0)
    assert [d.key for d in eff.desc] == ["desc", "desc_beckon", "desc_haste", "desc_slow", "desc_damage"]
    assert [d.sep for d in eff.desc][1:] == ["\n\n", "\n", "\n", "\n"]


def test_seal_icon_hidden_until_used():
    _, p = _player()
    p.add_buff("warrior_shield", duration=99999.0)
    assert "seal_shield" not in _by_key(collect_effects(p))
    p.get_buff("warrior_shield").state.cooldown = 75
    eff = _by_key(collect_effects(p))["seal_shield"]
    assert eff.icon == BI.SEAL_SHIELD
    assert eff.tint.rm == pytest.approx(0.3)
    assert eff.fade == pytest.approx(0.5)
    assert eff.text == "75"


def test_endure_hidden_while_enduring():
    _, p = _player()
    p.add_buff("endure_tracker", duration=12.0, level=1)
    assert "endure" not in _by_key(collect_effects(p))
    p.get_buff("endure_tracker").state.enduring = False
    assert _by_key(collect_effects(p))["endure"].icon == BI.ARMOR


def test_toxic_imbue_and_well_fed_text():
    _, p = _player()
    p.add_buff("toxic_imbue", duration=25.0)
    p.add_buff("well_fed", duration=225.0)
    effects = _by_key(collect_effects(p))
    assert effects["toxic_imbue"].fade == pytest.approx(0.5)
    assert effects["toxic_imbue"].text == "25"
    assert effects["well_fed"].text == "226"
    assert effects["well_fed"].fade == pytest.approx(0.5)


def test_mob_serialization_carries_effects():
    g, p = _player()
    floor = g.floors[p.floor_id]
    mob = next(iter(floor.mobs.values()), None)
    if mob is None:
        pytest.skip("no mob on generated floor")
    mob.add_buff("paralysis", duration=5.0)
    data = g._serialize_mob(mob)
    eff = next(e for e in data["effects"] if e["key"] == "paralysis")
    assert eff["icon"] == BI.PARALYSIS
    assert eff["fade"] == pytest.approx(0.5)


def test_every_spec_has_imported_spd_strings():
    import json
    from pathlib import Path

    from app.engine.game.buff_icons import BUFF_SPECS, FIELD_SPECS

    root = Path(__file__).resolve().parents[2] / "frontend/src/locales"
    specs = {s.key: s for s in list(BUFF_SPECS.values()) + [f.spec for f in FIELD_SPECS]}
    for lang in ("en", "ru"):
        strings = json.loads((root / lang / "translation.json").read_text(encoding="utf-8"))["buffs"]
        for key, spec in specs.items():
            entry = strings.get(key)
            assert entry, f"{lang}: no strings for {key}"
            if spec.name_key is None:
                assert entry.get("name"), f"{lang}: {key} has no name"
            if spec.desc is None:
                assert "desc" in entry, f"{lang}: {key} has no desc"
