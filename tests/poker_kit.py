"""Outils des tests du poker : horloge réglable, partie toute prête, invariants du § 8 et contrôle de confidentialité."""
import json
import random
import re

from app import games, poker

CARD = re.compile(r"^(10|[2-9JQKA])[CDHS]$")


class Clock:
    def __init__(self, monkeypatch, t=1_000_000.0):
        self.t = t
        monkeypatch.setattr(poker, "_now", lambda: self.t)
        monkeypatch.setattr(games.time, "time", lambda: self.t)

    def __call__(self, dt):
        self.t += dt


def gid(i):
    return f"guest-{i:012d}"


def make(n=3, size=None, seed=1, start=True, **settings):
    """Partie de n joueurs (gid(0) anime), assis d'office ; paquet tiré par un random.Random(seed)."""
    poker.RNG = random.Random(seed)
    g = games.new_game("poker", host=gid(0), name="P0")
    for i in range(1, n):
        games.join(g, gid(i), f"P{i}")
    if size or settings:
        poker.configure(g, {**({"size": size} if size else {}), **settings})
    poker.seat_room(g) if not size else _seat_all(g)
    if start:
        games.start(g)
    return g


def _seat_all(g):
    s = g["poker"]
    for i, p in enumerate(g["players"]):
        if i < s["size"]:
            poker.sit(g, p["id"], i)


def rig(g, cards):
    """Donne truquée : cards = liste tirée dans l'ordre (pop() depuis la fin)."""
    def shuffle(deck):
        rest = [c for c in deck if c not in cards]
        deck[:] = rest + list(reversed(cards))
    poker.RNG.shuffle = shuffle


def play(g, gid_, kind, amount=0):
    poker.act(g, gid_, kind, poker._token(g["poker"]), amount)


def invariants(g, prev_payers=None):
    s = g["poker"]
    people = s["people"]
    total = sum(p["stack"] for p in people.values()) + sum(s["hand_commit"].values())
    assert total == sum(p["given"] for p in people.values()) - s["removed"], "jetons perdus ou créés"
    for p in people.values():
        assert isinstance(p["stack"], int) and p["stack"] >= 0 and p["stack"] % s["unit"] == 0, p
    for v in s["hand_commit"].values():
        assert v >= 0 and v % s["unit"] == 0
    seated = [x["gid"] for x in s["seats"] if x["gid"]]
    assert len(seated) == len(set(seated)) and len(s["seats"]) == s["size"]
    if s["to_act"]:
        assert s["to_act"] in s["dealt"] and s["to_act"] not in s["folded"] and s["to_act"] not in s["allin"]
    if g["phase"] == "play" and s["street"] not in ("idle",):
        assert s["to_act"] or s["due"] or s["next_at"], ("table bloquée", s["street"])
    assert json.loads(json.dumps(g)) == g
    if s["hand_no"]:
        assert all(isinstance(s[k], int) for k in ("button", "sb_seat", "bb_seat"))
        if s["street"] not in ("idle",) and s["dealt"]:
            if len(s["dealt"]) >= 3:
                assert len({s["button"], s["sb_seat"], s["bb_seat"]}) == 3
            elif len(s["dealt"]) == 2:
                assert s["button"] == s["sb_seat"] != s["bb_seat"]


def allowed_cards(g, reader):
    """Tableau et mains montrées (main en cours, et celles du journal : la main d'avant y reste) + mes cartes."""
    s = g["poker"]
    ok = set(s["board"]) | {c for cs in s["shown"].values() for c in cs}
    for e in s["log"]:
        assert "cards" not in e or e["k"] in ("board", "show"), e  # seuls le tableau et les mains montrées
        ok |= set(e.get("cards", []))
    if reader and reader in s["dealt"] and poker._seat_of(s, reader) is not None and not s["people"][reader]["leaving"]:
        ok |= set(s["hole"].get(reader, [])) | ({s["discarded"][reader]} if reader in s["discarded"] else set())
    return ok


def strings(node):
    if isinstance(node, dict):
        for v in node.values():
            yield from strings(v)
    elif isinstance(node, list):
        for v in node:
            yield from strings(v)
    elif isinstance(node, str):
        yield node


def private_ok(g, reader):
    s = g["poker"]
    v = poker.view(g, reader)
    seen = {x for x in strings(v) if CARD.match(x)}
    extra = seen - allowed_cards(g, reader)
    assert not extra, ("cartes vues", reader, extra)
    gids = set(s["people"]) | {p["id"] for p in g["players"]}
    blob = json.dumps(v)
    assert not any(x in blob for x in gids), "gid dans la vue"
    for key in ("deck", "burn_pile", "prev_payers", "guest_id"):
        assert f'"{key}"' not in blob, key
    return v
