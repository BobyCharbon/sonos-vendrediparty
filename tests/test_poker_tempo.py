"""Poker, la partition (SPEC-v3 § 5.1) : le serveur (app/poker.py) et l'écran (app/static/poker-fx.js) tiennent les
mêmes durées. Une valeur changée d'un seul côté : le serveur donnerait la main avant la fin des cartes, ou l'écran
couperait son animation."""
import json
import re
from pathlib import Path

from app import poker

FX = Path(__file__).resolve().parents[1] / "app" / "static" / "poker-fx.js"


def js_tempo():
    src = FX.read_text(encoding="utf-8")
    body = re.search(r"const TEMPO = (\{.*?\n\s*\});", src, re.S).group(1)
    return json.loads(re.sub(r"([{,]\s*)([a-z_]+):", r'\1"\2":', body).replace(",\n  }", "\n  }"))


def test_the_screen_and_the_server_hold_the_same_score():
    assert js_tempo() == poker.TEMPO
