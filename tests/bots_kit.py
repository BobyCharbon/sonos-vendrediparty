"""Kit commun des tests de bots (socle et cerveaux) : fausse horloge, table prête, lectures et coups comme un téléphone.

    with Clock() as clock:
        g = table("president", humans=1, bots=2, start=True)
        log = play_out(g, clock)           # jusqu'à la fin de la manche ; l'humain suit le conseil de sa vue

Aucun serveur ni disque : store.save est neutralisé par la fixture `bots_env` (à mettre dans le test ou en autouse)."""
import copy
import json
import random

import pytest
from starlette.requests import Request

from app import bots, games, main, poker

HUMAN = "human-00000000"


class Clock:
    """Même fausse horloge pour bots.now, time.time (donc games, president, quiz, main) et poker._now."""

    def __init__(self, t=1_000_000.0):
        self.t = t

    def __enter__(self):
        self._saved = bots.now, games.time.time, poker._now
        bots.now = poker._now = games.time.time = lambda: self.t
        return self

    def __exit__(self, *exc):
        bots.now, games.time.time, poker._now = self._saved
        return False

    def __call__(self, dt):
        self.t += dt


@pytest.fixture
def bots_env(monkeypatch):
    monkeypatch.setattr(main.store.session, "games", {})
    monkeypatch.setattr(main.store, "save", lambda notify=True: None)
    yield


def request() -> Request:
    return Request({"type": "http", "method": "GET", "path": "/", "headers": [], "query_string": b"",
                    "client": ("10.0.0.9", 5000)})


def act(g, gid, action, **kw):
    """Coup d'un téléphone par la vraie route (POST /api/games/{code})."""
    return main.game_action(g["code"], main.GameAction(guest_id=gid, name=kw.pop("name", (games.player(g, gid) or {}).get("name", "x")), action=action, **kw), request())


def poll(g, gid=HUMAN):
    """Lecture d'un téléphone par la vraie route (GET, donc le vrai tick) ; le téléphone est en ligne."""
    main.store.last_seen[gid] = games.time.time()
    return main.game_state(g["code"], request(), guest_id=gid)


def table(kind, humans=1, bots=2, start=False, code="4242", seed=7, sips=0):
    """Partie avec `humans` téléphones (HUMAN anime) et `bots` bots ajoutés par l'animateur (addbot)."""
    g = games.new_game(kind, HUMAN, "Ana", code=code, sips=sips)
    games.join(g, HUMAN, "Ana")
    for i in range(1, humans):
        games.join(g, f"human-{i:08d}", f"Humain{i}")
    main.store.session.games[code] = g
    main.store.last_seen.update({p["id"]: games.time.time() for p in g["players"]})
    for i in range(bots):
        act(g, HUMAN, "addbot")
        g["players"][-1]["bot"]["seed"] = f"{seed:04x}{i:04x}"  # rejouable : même graine, mêmes coups
    if start and kind == "president":
        games.start(g)  # les tests de cerveau peuvent aussi passer par president.start(g, random.Random(seed))
    return g


def bot_ids(g):
    return [p["id"] for p in g["players"] if bots.is_bot(p)]


def human_president(g, gid):
    """Un humain qui suit le conseil de sa vue (prplay / prpass / prexchange), ou None s'il n'a rien à faire."""
    v = games.view(g, gid)["president"]
    if g["phase"] == "exchange":
        ex = v["exchange"]
        if ex["count"] and not ex["automatic"] and not ex["sent"]:
            return {"action": "prexchange", "values": ex["hint"], "guess": ex["token"]}
        return None
    if g["phase"] != "play" or not v["my_turn"] or not v["hint"]:
        return None
    h = v["hint"]
    return {"action": "prpass", "guess": v["token"]} if h.get("pass") else {"action": "prplay", "values": h["cards"], "guess": v["token"]}


def play_out(g, clock, humans=(HUMAN,), human=human_president, until=lambda g: g["phase"] == "end", step=0.5, max_steps=20000):
    """Avance l'horloge et lit comme les téléphones jusqu'à `until(g)` ; rend le journal (qui, action) des coups."""
    log = []
    for _ in range(max_steps):
        if until(g):
            return log
        clock(step)
        for gid in humans:
            before = json.dumps(g, sort_keys=True, default=str)
            poll(g, gid)
            if json.dumps(g, sort_keys=True, default=str) != before:
                log.append(("tick", gid))
            if (move := human(g, gid)) is not None:
                act(g, gid, **copy.deepcopy(move))
                log.append((gid, move["action"]))
    raise AssertionError(f"partie bloquée : phase {g['phase']}")


class Spy:
    """Espion de decide : garde chaque vue passée au cerveau (preuve qu'il ne reçoit que la vue de son téléphone)."""

    def __init__(self, brain):
        self.brain, self.views = brain, []

    def __getattr__(self, name):
        return getattr(self.brain, name)

    def decide(self, view, ctx):
        self.views.append(copy.deepcopy(view))
        return self.brain.decide(view, ctx)


def no_cheat(g, bot_id, scramble, brain, ctx_level="normal"):
    """Deux parties identiques sauf les secrets des AUTRES (scramble(copie) les change) : même vue du bot, même coup,
    même hasard. Rend le coup."""
    other = copy.deepcopy(g)
    scramble(other)
    assert other != g, "scramble n'a rien changé"
    v1, v2 = (json.loads(json.dumps(games.view(x, bot_id))) for x in (g, other))
    assert v1 == v2, "la vue du bot dépend des secrets des autres"
    p1, p2 = (copy.deepcopy(games.player(x, bot_id)) for x in (g, other))
    for p in (p1, p2):
        p["bot"].update(level=ctx_level, since=-1000.0)  # armé depuis longtemps : le coup part, on le compare
    m1, m2 = bots.consult(brain, p1, v1, 0.0), bots.consult(brain, p2, v2, 0.0)
    assert m1 == m2 and p1["bot"] == p2["bot"]
    return m1


def seeded(seed):
    return random.Random(seed)
