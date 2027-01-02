"""Bots du Casino (roulette, en jetons seulement) : parties complètes jouées avec des humains simulés, horloge injectée.

Le Casino ne finit jamais seul : une partie = quelques tours (« Nouveau tour » de l'animateur une fois la bille arrêtée),
puis « Terminer ». Chaque coup de bot passe par un espion de main.bot_play (qui, quoi, quand, humains prêts ou non)."""
import random

import pytest
from fastapi import HTTPException

from app import bots, games, main
from app.bots import casino as brain
from tests.bots_kit import HUMAN, Clock, act, bot_ids, bots_env, no_cheat, poll, table  # noqa: F401

pytestmark = pytest.mark.usefixtures("bots_env")
SPIN_SECS = 7.2   # la roue de games.js tourne 7 s (renderCasino : left = 7 - age), puis le résultat s'affiche
STEP = 0.5
THINK_MIN = bots.THINK["evident"][0]


def humans_ready(g):
    c = g["casino"]
    return all(p["id"] in c.get("ready", []) for p in g["players"] if not bots.is_bot(p) and games.here(p))


@pytest.fixture
def moves(monkeypatch):
    """Chaque coup de bot : heure, bot, coup, humains tous prêts à cet instant, refus éventuel du moteur."""
    log = []
    real = main.bot_play

    def spy(g, gid, move):
        row = {"t": games.time.time(), "gid": gid, "move": dict(move), "ready": humans_ready(g), "round": g["round"],
               "error": None}
        log.append(row)
        try:
            return real(g, gid, move)
        except Exception as e:
            row["error"] = str(getattr(e, "detail", e))
            raise
    monkeypatch.setattr(main, "bot_play", spy)
    return log


def payout(bets, n):
    won = sum(b["amount"] * (games.CASINO_PAYOUTS[b["kind"]][0] + 1) for b in bets if games.casino_wins(b["kind"], b["target"], n))
    return won - sum(b["amount"] for b in bets)


class Table:
    """Les humains d'une partie (téléphones et joueurs sans téléphone de l'animateur) et les contrôles de chaque tour.

    style : « play » (misent puis « prêt »), « host » (l'animateur ne mise pas, il se dit prêt : les bots jouent seuls),
    « lazy » (les humains misent sans jamais se dire prêts : l'animateur lance la bille au bout de 12 s)."""

    def __init__(self, g, clock, rnd, style="play", rounds=3, phones=(HUMAN,), manual=()):
        self.g, self.clock, self.rnd, self.style, self.rounds = g, clock, rnd, style, rounds
        self.phones, self.manual = list(phones), list(manual)
        self.state, self.last_ready, self.net = {}, {}, {}
        self.spins = set()
        self.opened = {}
        self.finished, self.chips = False, {}

    def actor_move(self, gid, r):
        g, t = self.g, self.clock.t
        s = self.state.setdefault((gid, r), None)
        if s is None:
            lo = 0 if self.style == "host" else self.rnd.randint(1, 2)
            s = self.state[(gid, r)] = {"bet_at": t + self.rnd.uniform(1, 6), "bets": lo, "done": 0}
            s["ready_at"] = s["bet_at"] + self.rnd.uniform(0.5, 5)
        c = g["casino"]
        chips, staked = c["chips"].get(gid, 100), sum(b["amount"] for b in c["bets"].get(gid, []))
        if chips < 1 and not staked:
            return {"action": "crebuy"}
        if s["done"] < s["bets"] and t >= s["bet_at"] and chips - staked >= 1:
            s["done"] += 1
            s["bet_at"] = t + 1
            kind = self.rnd.choice(list(games.CASINO_TARGETS))
            cell = f"{kind}:{self.rnd.choice(games.CASINO_TARGETS[kind])}" if self.rnd.random() < 0.9 else f"n:{self.rnd.randrange(37)}"
            return {"action": "cbet", "target": cell, "amount": min(chips - staked, self.rnd.choice((1, 5, 10, 25)))}
        if self.style != "lazy" and gid not in c.get("ready", []) and t >= s["ready_at"] \
                and (s["done"] >= s["bets"] or chips - staked < 1):
            self.last_ready[r] = t
            return {"action": "cready"}
        return None

    def human(self, gid):
        g = self.g
        if g["phase"] == "results":
            self.check_spin()
            sp = g["casino"]["spin"]
            if gid == HUMAN and self.clock.t - sp["at"] >= SPIN_SECS:
                if g["round"] < self.rounds:
                    return {"action": "next"}
                self.chips = {p["id"]: (g["casino"]["chips"][p["id"]], g["casino"]["rebuys"].get(p["id"], 0)) for p in g["players"]}
                self.finished = True
                return {"action": "end"}
            return None
        if g["phase"] != "bet":
            return None
        r = g["round"]
        self.opened.setdefault(r, self.clock.t)
        for actor in [gid] + (self.manual if gid == HUMAN else []):
            if (m := self.actor_move(actor, r)) is not None:
                if actor != gid:
                    m["who"] = games.player(g, actor)["pid"]
                return m
        if gid == HUMAN and self.style == "lazy" and self.clock.t - self.opened[r] >= 12 and any(g["casino"]["bets"].values()):
            return {"action": "cspin"}
        return None

    def check_spin(self):
        """À chaque bille : gains recalculés, et chaque bot a posé 1 ou 2 mises, au plus 20 % de son tapis."""
        c = self.g["casino"]
        if c["spin"]["id"] in self.spins:
            return
        self.spins.add(c["spin"]["id"])
        n = c["spin"]["number"]
        for gid, bets in c["bets"].items():
            if not bets:
                continue
            net = payout(bets, n)
            assert c["results"][gid]["net"] == net
            self.net[gid] = self.net.get(gid, 0) + net
            if bots.is_bot(gid):
                before = c["chips"][gid] - net
                assert 1 <= len(bets) <= 2 and len({(b["kind"], b["target"]) for b in bets}) == len(bets)
                assert sum(b["amount"] for b in bets) <= max(1, before // 5)
        for gid in bot_ids(self.g):
            assert c["bets"].get(gid), "un bot n'a pas misé avant la bille"

    def play(self, max_steps=4000):
        g = self.g
        for _ in range(max_steps):
            if self.finished:
                return
            self.clock(STEP)
            for gid in self.phones:
                poll(g, gid)
                if (m := self.human(gid)) is not None:
                    act(g, gid, **m)
                if self.finished:
                    return
        raise AssertionError(f"partie bloquée : phase {g['phase']}, tour {g['round']}")


def check_game(t: Table, log):
    g = t.g
    assert t.finished and g["round"] == t.rounds and g["code"] not in main.store.session.games  # « Terminer » : partie close
    assert "bots_fail" not in g, "un coup de bot a été refusé ou un cerveau a planté"
    assert all(row["error"] is None for row in log), [row for row in log if row["error"]]
    assert {row["move"]["action"] for row in log} <= brain.ACTIONS
    for gid, (chips, rebuys) in t.chips.items():
        assert chips == 100 * (1 + rebuys) + t.net.get(gid, 0)
    for row in log:
        if row["move"]["action"] == "cready":
            assert row["ready"], "un bot s'est dit prêt avant un humain"
            if t.last_ready.get(row["round"]) is not None:
                assert row["t"] - t.last_ready[row["round"]] >= THINK_MIN
    if t.style == "lazy":
        assert not any(row["move"]["action"] == "cready" for row in log)
    per = {}
    for row in log:
        k = (row["gid"], row["round"], row["move"]["action"])
        per[k] = per.get(k, 0) + 1
    assert all(n <= (2 if a == "cbet" else 1) for (_, _, a), n in per.items()), per


def setup(seed, humans=1, nbots=2, manual=0, away=False, style="play", rounds=3):
    random.seed(seed)  # la bille (casino_ready / casino_spin) tire dans le hasard du module
    g = table("casino", humans=humans, bots=0, seed=seed)
    for i in range(manual):
        act(g, HUMAN, "addguest", guess=f"Invité{i}")
    for i in range(nbots):
        act(g, HUMAN, "addbot")
        g["players"][-1]["bot"]["seed"] = f"{seed:04x}{i:04x}"
    phones = [p["id"] for p in g["players"] if not bots.is_bot(p) and not p.get("manual")]
    if away:
        act(g, phones[-1], "away")
        phones = phones[:-1]
    act(g, HUMAN, "start")
    manuals = [p["id"] for p in g["players"] if p.get("manual")]
    return g, phones, manuals


def run(seed, moves, clock, **kw):
    rnd = random.Random(seed)
    style, rounds = kw.pop("style", "play"), kw.pop("rounds", 3)
    g, phones, manuals = setup(seed, style=style, rounds=rounds, **kw)
    t = Table(g, clock, rnd, style=style, rounds=rounds, phones=phones, manual=manuals)
    t.play()
    check_game(t, moves)
    return t


@pytest.mark.parametrize("style", ["play", "host", "lazy"])
@pytest.mark.parametrize("nbots", [1, 2, 5])
def test_full_game_against_bots(moves, style, nbots):
    with Clock() as clock:
        t = run(11 + nbots, moves, clock, nbots=nbots, style=style, rounds=3)
    assert len(t.spins) == 3
    assert any(row["move"]["action"] == "cbet" for row in moves)


@pytest.mark.parametrize("chunk", range(7))
def test_bench_350_games(monkeypatch, chunk):
    """350 parties au hasard : 1 à 3 téléphones (un levé parfois), 0 à 2 joueurs sans téléphone, 1 à 5 bots, 1 à 4 tours."""
    for seed in range(chunk * 50, chunk * 50 + 50):
        main.store.session.games.clear()
        log = []
        real = main.bot_play

        def spy(g, gid, move, log=log, real=real):
            row = {"t": games.time.time(), "gid": gid, "move": dict(move), "ready": humans_ready(g), "round": g["round"],
                   "error": None}
            log.append(row)
            try:
                return real(g, gid, move)
            except Exception as e:
                row["error"] = str(getattr(e, "detail", e))
                raise
        monkeypatch.setattr(main, "bot_play", spy)
        r = random.Random(f"bench:{seed}")
        humans = r.randint(1, 3)
        kw = dict(humans=humans, nbots=r.randint(1, 5), manual=r.randint(0, 2), away=humans > 1 and r.random() < 0.4,
                  style=r.choices(["play", "host", "lazy"], [6, 2, 1])[0], rounds=r.randint(1, 4))
        with Clock() as clock:
            run(seed, log, clock, **kw)
        monkeypatch.setattr(main, "bot_play", real)


def test_no_ready_before_the_humans_then_the_ball_goes(moves):
    """L'humain mise et tarde 30 s : les bots misent, attendent ; il se dit prêt, la bille part après leur délai."""
    with Clock() as clock:
        g, _, _ = setup(3, humans=2, nbots=3)
        other = "human-00000001"
        act(g, HUMAN, "cbet", target="color:red", amount=10)
        act(g, other, "cbet", target="dozen:2", amount=5)
        act(g, HUMAN, "cready")
        for _ in range(60):
            clock(STEP)
            poll(g, HUMAN)
        assert g["phase"] == "bet" and all(g["casino"]["bets"].get(b) for b in bot_ids(g))
        assert not any(b in g["casino"]["ready"] for b in bot_ids(g))
        act(g, other, "cready")
        t0 = clock.t
        while g["phase"] == "bet":
            clock(STEP)
            poll(g, HUMAN)
            assert clock.t - t0 < 4
        assert clock.t - t0 >= THINK_MIN
        assert all(row["ready"] for row in moves if row["move"]["action"] == "cready")


def test_a_human_who_bets_again_is_no_longer_ready_and_the_bots_wait_again(moves):
    with Clock() as clock:
        g, _, _ = setup(4, nbots=2)
        for _ in range(20):
            clock(STEP)
            poll(g, HUMAN)
        act(g, HUMAN, "cbet", target="half:low", amount=5)
        act(g, HUMAN, "cready")
        act(g, HUMAN, "cbet", target="half:low", amount=5)   # une mise de plus : plus prêt
        for _ in range(20):
            clock(STEP)
            poll(g, HUMAN)
        assert g["phase"] == "bet" and not any(b in g["casino"]["ready"] for b in bot_ids(g))
        act(g, HUMAN, "cready")
        for _ in range(10):
            clock(STEP)
            poll(g, HUMAN)
        assert g["phase"] == "results"
        assert [r["move"]["action"] for r in moves].count("cready") == 2   # jamais de « prêt » qui s'annule


def test_an_empty_bot_rebuys_and_a_small_stack_bets_one_chip(moves):
    with Clock() as clock:
        g, _, _ = setup(5, nbots=2)
        empty, small = bot_ids(g)
        g["casino"]["chips"][empty] = 0
        g["casino"]["chips"][small] = 3
        for _ in range(20):
            clock(STEP)
            poll(g, HUMAN)
        c = g["casino"]
        assert c["rebuys"][empty] == 1 and c["chips"][empty] == 100 and c["bets"][empty]
        assert sum(b["amount"] for b in c["bets"][small]) == 1
        assert [r["move"]["action"] for r in moves if r["gid"] == small] == ["cbet"]


def test_no_bot_in_a_casino_with_sips():
    g = table("casino", humans=1, bots=0, sips=2)
    with pytest.raises(HTTPException) as e:
        act(g, HUMAN, "addbot")
    assert e.value.status_code == 409 and "gorgées" in e.value.detail
    # Par sécurité, le cerveau ne mise jamais de gorgées même s'il en voyait.
    v = {"phase": "bet", "casino": {"drinks": 2, "me": {"chips": 100, "staked": 0, "bets": [], "ready": False}}}
    assert brain.decide(v, None) is None


def test_the_bot_never_sends_forbidden_moves_and_waits_in_results():
    assert brain.ACTIONS == {"cbet", "crebuy", "cready"} and not brain.ACTIONS & bots.BOT_FORBIDDEN
    assert brain.LEVELS == ("normal",)
    assert brain.pace({"phase": "bet"})["batch"] and not brain.pace({"phase": "results"}).get("batch")
    with Clock() as clock:
        g, _, _ = setup(6, nbots=1)
        act(g, HUMAN, "cbet", target="color:black", amount=5)
        act(g, HUMAN, "cready")
        while g["phase"] == "bet":
            clock(STEP)
            poll(g, HUMAN)
        bets = {k: list(v) for k, v in g["casino"]["bets"].items()}
        for _ in range(40):  # 20 s en résultats : le bot ne touche à rien
            clock(STEP)
            poll(g, HUMAN)
        assert g["phase"] == "results" and g["casino"]["bets"] == bets


def test_no_cheat_the_bot_sees_only_its_phone():
    with Clock():
        g, _, _ = setup(8, humans=2, nbots=1)
        other = "human-00000001"
        games.casino_bet(g, other, "color:red", 5)
        games.casino_bet(g, other, "color:red", 5)
        bot = bot_ids(g)[0]

        def scramble(x):
            x["casino"]["stack"][other] = [["color", "red", 10]]   # même mise, autre historique d'« Annuler »

        move = no_cheat(g, bot, scramble, brain)
        assert move["action"] == "cbet"


def test_the_plan_is_fixed_for_a_round_and_stays_in_the_rules():
    for seed in range(400):
        for chips in (1, 3, 4, 5, 37, 100, 250, 1000):
            p = brain.plan(f"{seed:08x}", seed % 9, chips)
            assert p == brain.plan(f"{seed:08x}", seed % 9, chips)
            assert 1 <= len(p) <= 2 and len({cell for cell, _ in p}) == len(p)
            assert all(a >= 1 for _, a in p) and sum(a for _, a in p) <= max(1, chips // 5)
            for cell, _ in p:
                kind, _, v = cell.partition(":")
                assert (kind == "n" and 0 <= int(v) <= 36) or v in games.CASINO_TARGETS[kind]


def test_in_a_room_each_new_casino_gets_new_bets_from_the_same_bot():
    """Dans une salle, le bot garde sa graine d'un Casino à l'autre : ses mises suivent aussi la partie (testeur, 02.01)."""
    with Clock() as clock:
        room = table("room", humans=1, bots=2, code="9090")
        first = []
        for _ in range(4):
            act(room, HUMAN, "launch", settings={"type": "casino"})
            child = main.store.session.games[room["current"]]
            act(child, HUMAN, "start")
            for _ in range(20):
                clock(STEP)
                poll(child, HUMAN)
            assert all(child["casino"]["bets"].get(b) for b in bot_ids(child))
            first.append(tuple(tuple((x["kind"], x["target"], x["amount"]) for x in child["casino"]["bets"][b])
                               for b in sorted(bot_ids(child))))
            act(child, HUMAN, "end")
        assert len(set(first)) > 1
