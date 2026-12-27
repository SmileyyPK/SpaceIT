"""Both languages have the same texts, with the same {placeholders}, and every key used in the code exists."""

import re
import string
from pathlib import Path

from spaceit import i18n
from spaceit.engine.categories import CATEGORIES
from spaceit.ui import files_page, suggest_page, tree_view, window

EN, PL = i18n.STRINGS["en"], i18n.STRINGS["pl"]


def placeholders(text):
    return {name for _, name, _, _ in string.Formatter().parse(text) if name}


def test_same_keys_and_placeholders():
    assert set(EN) == set(PL)
    for key in EN:
        assert placeholders(EN[key]) == placeholders(PL[key]), key
        assert PL[key].strip()


def test_every_key_in_code_exists():
    used = set()
    for path in Path(i18n.__file__).parent.rglob("*.py"):
        if path.name != "selfupdate.py":    # has its own texts
            used |= set(re.findall(r"""(?<!selfupdate\.)\bt\(\s*["']([a-z_]+\.[a-z0-9_.]+)["']""",
                                   path.read_text(encoding="utf-8")))
    used |= {f"type.{name}" for name in CATEGORIES} | {f"nav.{name}" for name in window.SECTIONS}
    used |= {f"col.{name}" for name in tree_view.COLUMNS + files_page.COLUMNS + suggest_page.COLUMNS}
    used |= {f"trash.err.{name}" for name in ("protected", "missing", "in_use", "cancelled", "long", "failed")}
    used |= {f"{kind}.{name}" for kind in ("trash", "forever")
             for name in ("title", "note", "confirm", "working", "done", "failed", "partly")}
    used |= {f"suggest.age_{days}" for days in suggest_page.AGES}
    used |= {f"suggest.{name}" for name in ("all", "programs", "folders")}
    for key in ("temp", "browsers", "shaders", "chat", "dumps", "dev", "bin"):
        used |= {f"clean.{key}", f"clean.{key}_text"}
    assert sorted(used - set(EN)) == []


def test_switching_and_fallback():
    i18n.set_language("pl")
    assert i18n.t("nav.map") == "Mapa dysku"
    i18n.set_language("xx")
    assert i18n.language() == "en" and i18n.t("no.such.key") == "no.such.key"
