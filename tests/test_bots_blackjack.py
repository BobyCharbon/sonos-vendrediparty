"""Bots du Blackjack (en jetons seulement) : cerveau app/bots/blackjack.py, parties complètes par la vraie route."""
import copy
import random
from types import SimpleNamespace

import pytest

from app import bots, games, main
from app.bots import blackjack as brain
from tests.bots_kit import HUMAN, Clock, act, bot_ids, bots_env, no_cheat, play_out, poll, table  # noqa: F401

pytestmark = pytest.mark.usefixtures("bots_env")
ROUNDS = 3


# ───────────────────────────── stratégie ─────────────────────────────
@pytest.mark.parametrize("cards,up,can,expected", [
    (["6S", "5H"], 10, True, "double"), (["6S", "5H"], 11, True, "hit"), (["6S", "5H"], 6, False, "hit"),
    (["6S", "4H"], 9, True, "double"), (["6S", "4H"], 10, True, "hit"), (["5S", "4H"], 6, True, "hit"),
    (["TS", "2H"], 4, True, "stand"), (["TS", "2H"], 7, True, "hit"), (["TS", "6H"], 10, True, "hit"),
    (["TS", "7H"], 10, True, "stand"), (["AS", "6H"], 6, True, "hit"), (["AS", "7H"], 10, True, "stand"),
    (["AS", "5H", "TD"], 9, True, "hit"), (["TS", "5H", "2D"], 3, True, "stand"), (["9S", "2H", "QD"], 10, True, "stand"),
])
def test_basic_strategy(cards, up, can, expected):
    assert brain.advice(cards, up, can) == expected


# ───────────────────────────── partie complète ─────────────────────────────
def human_player(clock, rounds=ROUNDS, sit_out=()):
    """Téléphone honnête : mise 10 (ou recharge), carte sous 15 ; l'animateur passe à la main suivante 4 s après les
    résultats, jusqu'à `rounds` mains."""
    seen = {}

    def play(g, gid):
        v = games.view(g, gid)
        t, me = v["bj"], v.get("me") or {}
        seat = next((s for s in t["seats"] if s["pid"] == me.get("pid")), None)
        if gid in sit_out:  # ne mise pas ; l'animateur distribue dès que les bots ont misé
            bettors = [s for s in t["seats"] if s["hand"]]
            if g["phase"] == "bet" and gid == HUMAN and len(bettors) == len(bot_ids(g)):
                return {"action": "deal"}
            if g["phase"] != "results":
                return None
        if g["phase"] == "bet" and seat and not seat["hand"] and not me.get("away"):
            return {"action": "rebuy"} if seat["chips"] < t["min_bet"] else {"action": "bet", "amount": min(10, seat["chips"])}
        if g["phase"] == "play" and t["my_turn"]:
            return {"action": "hit" if seat["hand"]["total"] < 15 else "stand"}
        if g["phase"] == "results" and gid == HUMAN:
            at = seen.setdefault(g["round"], clock.t)
            if clock.t - at >= 4:
                return {"action": "next"} if g["round"] < rounds else None
        return None
    return play


class Ledger:
    """Invariants de chaque main : jetons conservés (mise retirée à la donne, rendue selon le résultat), 312 cartes, et
    chaque main de bot jouée selon la stratégie de base, carte après carte."""

    def __init__(self, g):
        self.g, self.open, self.checked = g, None, set()

    def watch(self, g):
        bj = g["bj"]
        if g["phase"] == "bet" and self.open != g["round"]:
            self.open, self.chips, self.rebuys = g["round"], dict(bj["chips"]), dict(bj["rebuys"])
        if g["phase"] == "results" and g["round"] not in self.checked:
            self.checked.add(g["round"])
            self.settle(g)

    def settle(self, g):
        bj = g["bj"]
        assert bj["seats"], "main sans joueur"
        up = games.bj_value(bj["dealer"][:1])[0]
        for gid in bj["chips"]:
            start = games.BJ_START_CHIPS if bj["rebuys"].get(gid, 0) > self.rebuys.get(gid, 0) else self.chips.get(gid, games.BJ_START_CHIPS)
            h = bj["hands"].get(gid) if gid in bj["seats"] else None
            assert bj["chips"][gid] == start + (h["delta"] if h else 0) and bj["chips"][gid] >= 0
            if h and bots.is_bot(gid):
                bet = h["bet"] // (2 if h["doubled"] else 1)
                self.check_bot_hand(h, up, start - bet >= bet)
        cards = len(bj["shoe"]) + len(bj["dealer"]) + sum(len(bj["hands"][i]["cards"]) for i in bj["seats"])
        assert cards <= 312

    @staticmethod
    def check_bot_hand(h, up, could_double):
        c = h["cards"]
        if h["status"] == "blackjack":
            assert len(c) == 2
            return
        if h["doubled"]:
            assert len(c) == 3 and brain.advice(c[:2], up, True) == "double"
            return
        for i in range(2, len(c)):
            assert brain.advice(c[:i], up, could_double and i == 2) == "hit", (c, up)
        total = games.bj_value(c)[0]
        if total < 21 and h["status"] == "stand":
            assert brain.advice(c, up, could_double and len(c) == 2) == "stand", (c, up)


def full_game(humans, n_bots, seed, sit_out=()):
    random.seed(seed)  # sabot rejouable (la route de jeu bat les cartes avec le hasard du module random)
    with Clock() as clock:
        g = table("blackjack", humans=humans, bots=n_bots, code=f"{seed % 10000:04d}", seed=seed)
        phones = [p["id"] for p in g["players"] if not bots.is_bot(p)]
        act(g, HUMAN, "start")
        ledger, human = Ledger(g), human_player(clock, sit_out=sit_out)

        def watched(g, gid):
            ledger.watch(g)
            return human(g, gid)
        play_out(g, clock, humans=phones, human=watched, max_steps=4000, until=lambda g: len(ledger.checked) == ROUNDS)
        assert not g.get("bots_fail"), "coup de bot refusé"
        act(g, HUMAN, "end")
        return g


GAMES = [(h, b, s) for h in (1, 2, 3) for b in range(1, 6) if h + b >= 2 for s in range(20)]


@pytest.mark.parametrize("humans,n_bots,seed", GAMES)
def test_full_game_against_bots(humans, n_bots, seed):
    full_game(humans, n_bots, 1000 * humans + 100 * n_bots + seed)


@pytest.mark.parametrize("n_bots,seed", [(b, s) for b in range(1, 6) for s in range(6)])
def test_full_game_where_only_the_bots_play(n_bots, seed):
    """L'animateur ne mise pas : il distribue (« Distribuer ») dès que les bots ont misé, seuls les bots jouent.
    (Un animateur levé, « Je me lève », met les bots en attente : socle, humans_online.)"""
    g = full_game(1, n_bots, 7000 + 10 * n_bots + seed, sit_out=(HUMAN,))
    assert HUMAN not in g["bj"]["hands"]


def test_broke_bots_rebuy_and_keep_playing():
    with Clock() as clock:
        g = table("blackjack", humans=1, bots=2, code="5151")
        act(g, HUMAN, "start")
        for b in bot_ids(g):
            g["bj"]["chips"][b] = 3
        human = human_player(clock, rounds=2)
        play_out(g, clock, human=human, until=lambda g: g["phase"] == "play", max_steps=200)
        assert all(g["bj"]["rebuys"].get(b) == 1 for b in bot_ids(g))
        assert all(g["bj"]["hands"][b]["bet"] >= 5 for b in bot_ids(g))


# ───────────────────────────── rythme ─────────────────────────────
def test_bets_fall_one_by_one_after_a_human_delay_and_deal_when_all_in():
    with Clock() as clock:
        g = table("blackjack", humans=1, bots=4, code="5252")
        act(g, HUMAN, "start")
        opened, at = clock.t, {}
        for _ in range(20):
            clock(0.5)
            poll(g)
            for b in bot_ids(g):
                if b in g["bj"]["hands"]:
                    at.setdefault(b, clock.t)
        assert len(at) == 4 and g["phase"] == "bet"  # la table attend la mise de l'humain
        assert min(at.values()) - opened >= bots.THINK["normal"][0] and max(at.values()) - opened <= 3.5
        assert len(set(at.values())) > 1  # chacun à sa propre échéance
        act(g, HUMAN, "bet", amount=10)
        assert g["phase"] == "play"


def test_a_bot_waits_for_the_drawn_card_before_playing():
    """Chaque coup de bot en jeu tombe après le plancher du socle (1 s), son délai et l'animation de la carte tirée
    juste avant (CARD_SECS), ou des cartes de la donne (DEAL_SECS)."""
    with Clock() as clock:
        g = table("blackjack", humans=1, bots=3, code="5353")
        bot_pids = {games.player(g, b)["pid"] for b in bot_ids(g)}
        act(g, HUMAN, "start")
        human = human_player(clock, rounds=12, sit_out=(HUMAN,))  # il distribue : un bot joue en premier
        gaps = {"card": [], "deal": []}
        while g["round"] <= 11:
            log, changed, phase = list(g["bj"].get("log", [])), g["updated_at"], g["phase"]
            clock(0.5)
            poll(g)
            fresh = [e for e in g["bj"].get("log", []) if e["n"] > (log[-1]["n"] if log else 0)]
            if phase == "play" and fresh and fresh[0]["pid"] in bot_pids:
                if brain._just_dealt(log):
                    gaps["deal"].append(clock.t - changed)
                elif not log[-1]["text"].startswith("reste"):
                    gaps["card"].append(clock.t - changed)
            if (m := human(g, HUMAN)) is not None:
                act(g, HUMAN, **m)
        floor = bots.MIN_GAP + bots.THINK["evident"][0]
        assert gaps["card"] and gaps["deal"]
        assert min(gaps["card"]) >= floor + brain.CARD_SECS
        assert min(gaps["deal"]) >= floor + brain.DEAL_SECS


def test_the_first_move_after_the_deal_lets_the_cards_land():
    view = {"phase": "play", "me": {"pid": "p1"}, "bj": {
        "drinks": 0, "my_turn": True, "dealer_up": 10, "min_bet": 5, "max_bet": 1000,
        "seats": [{"pid": "p1", "chips": 90, "hand": {"cards": ["TS", "9H"], "bet": 10, "total": 19}}],
        "log": [{"n": 1, "pid": None, "text": "distribue et montre 10♠"}]}}
    ctx = SimpleNamespace(seed="ab", n=1, waited=0.0, level="normal", rng=random.Random(1), mem={}, now=0, seat=None)
    dealt = brain.decide(view, ctx)
    view["bj"]["log"].append({"n": 2, "pid": "p0", "text": "reste sur 18"})
    after_stand = brain.decide(view, ctx)
    view["bj"]["log"].append({"n": 3, "pid": "p0", "text": "tire 5♥ → 23 : sauté !"})
    after_card = brain.decide(view, ctx)
    assert dealt["action"] == after_stand["action"] == "stand"
    assert dealt["wait"] == pytest.approx(after_stand["wait"] + brain.DEAL_SECS)
    assert after_card["wait"] == pytest.approx(after_stand["wait"] + brain.CARD_SECS)


# ───────────────────────────── honnêteté et gorgées ─────────────────────────────
def test_the_bot_only_reads_its_own_phone():
    with Clock():  # même heure pour les deux vues (« elapsed »)
        g = table("blackjack", humans=1, bots=2, code="5454")
        games.bj_open_bets(g)
        rng = random.Random(11)
        for p in g["players"]:
            games.bj_bet(g, p["id"], 10, rng)
        assert g["phase"] == "play"
        # le tour passe au premier bot, pour comparer un vrai coup
        bj = g["bj"]
        first = next(i for i in bj["seats"] if bots.is_bot(i))
        for i in bj["seats"]:
            bj["hands"][i]["status"] = "playing" if i == first else "stand"
        bj["turn"] = bj["seats"].index(first)

        def scramble(x):
            xb = x["bj"]
            xb["dealer"][1] = "KS" if xb["dealer"][1] != "KS" else "2H"  # carte cachée du croupier
            xb["shoe"].reverse()  # les mains des joueurs sont sur la table, visibles de tous : seuls ces deux-là sont secrets
        move = no_cheat(g, first, scramble, brain, "normal")
        assert move["action"] in {"hit", "stand", "double"}


def test_no_bot_with_sips():
    g = table("blackjack", humans=1, bots=0, code="5555", sips=3)
    with pytest.raises(Exception) as e:
        act(g, HUMAN, "addbot")
    assert "gorgées" in str(getattr(e.value, "detail", e.value))
    assert not bot_ids(g)
    assert brain.refuse({"bj": {"drinks": 3}}) and brain.refuse({"bj": {"drinks": 0}}) is None


def test_a_sips_table_gives_the_bot_nothing_to_play():
    view = {"phase": "bet", "me": {"pid": "p1"}, "bj": {"drinks": 2, "seats": [{"pid": "p1", "chips": 100, "hand": None}]}}
    assert brain.decide(view, None) is None


def test_the_brain_never_plays_host_moves():
    assert brain.ACTIONS == {"bet", "hit", "stand", "double", "rebuy"}
    assert not brain.ACTIONS & (bots.BOT_FORBIDDEN | main.HOST_ACTIONS)
    assert copy.copy(brain.LEVELS) == ("normal",)


# ───────────────────────────── table agitée (testeur indépendant, 02.01) ─────────────────────────────
def oracle(move, before):
    """Règles écrites sans brain.advice : jamais de carte sur un dur ≥ 17, jamais rester sur ≤ 11, doubler seulement sur
    un dur 10 – 11 de 2 cartes avec assez de jetons, mise dans les bornes, recharge seulement sans jetons."""
    a, chips = move["action"], before["chips"]
    if a == "rebuy":
        assert chips < 5
    elif a == "bet":
        assert 5 <= move["amount"] <= min(chips, 1000)
    else:
        total, soft = games.bj_value(before["cards"])
        assert a != "hit" or (total < 21 and (soft or total < 17)), before
        assert a != "stand" or total > 11, before
        assert a != "double" or (len(before["cards"]) == 2 and not soft and total in (10, 11) and chips >= before["bet"]), before


def agitated_game(seed, monkeypatch, poor=False, rounds=4):
    """Humains capricieux autour des bots : mises au hasard, « Distribuer » avant tout le monde, « Passer » le tour d'un
    bot, pause, départ d'un joueur, participant sans téléphone (Léa) ; poor : tapis des bots tirés entre 0 et 30 à chaque
    main (tapis entier, recharge, pas de quoi doubler). Chaque coup de bot : accepté, au bon moment, selon l'oracle."""
    rng = random.Random(seed)
    random.seed(seed)
    with Clock() as clock:
        changed, moves = {}, []  # heure de chaque état du journal · coups des bots (avec l'état juste avant)

        def A(g, *a, **k):
            try:
                act(g, *a, **k)
            except Exception:  # noqa: BLE001 - coup humain au hasard refusé : sans importance
                pass
            changed.setdefault(g["bj"].get("log_n", 0), clock.t)
        g = table("blackjack", humans=rng.randint(1, 3), bots=rng.randint(1, 5), code=f"{seed % 10000:04d}", seed=seed)
        if rng.random() < 0.3:
            A(g, HUMAN, "addguest", guess="Léa")
        phones = [p["id"] for p in g["players"] if not bots.is_bot(p) and not p.get("manual")]
        lea = next((p["pid"] for p in g["players"] if p.get("manual")), None)
        real, opened = main.bot_play, [0.0]

        def spy(g2, gid, move):
            bj, h = g2["bj"], g2["bj"]["hands"].get(gid)
            moves.append((move, {"t": clock.t, "since": changed.get(bj.get("log_n", 0), g2["updated_at"]), "opened": opened[0],
                                 "phase": g2["phase"], "log": copy.deepcopy(bj.get("log", [])), "chips": bj["chips"].get(gid, 100),
                                 "cards": list(h["cards"]) if h else None, "bet": h and h["bet"]}))
            real(g2, gid, move)
        monkeypatch.setattr(main, "bot_play", spy)
        A(g, HUMAN, "start")
        opened[0], style = clock.t, {gid: rng.choice(("sage", "fou", "lent")) for gid in phones}
        done, res_at, paused_at, poor_round = 0, None, None, None
        for _ in range(6000):
            if done >= rounds:
                break
            if poor and g["phase"] == "bet" and poor_round != g["round"]:
                poor_round = g["round"]
                for b in bot_ids(g):
                    g["bj"]["chips"][b] = rng.randint(0, 30)
            clock(0.5)
            for gid in [x for x in phones if games.player(g, x)]:
                poll(g, gid)
                changed.setdefault(g["bj"].get("log_n", 0), clock.t)
                v = games.view(g, gid)
                t, host = v["bj"], gid == HUMAN
                seat = next(s for s in t["seats"] if s["pid"] == v["me"]["pid"])
                lea_seat = next((s for s in t["seats"] if s["pid"] == lea), None)
                if host and paused_at is not None:
                    if clock.t - paused_at > 5:
                        A(g, HUMAN, "resume")
                        paused_at = None
                elif host and g["phase"] == "play" and rng.random() < 0.002:
                    A(g, HUMAN, "pause")
                    paused_at = clock.t
                elif not host and rng.random() < 0.001:
                    A(g, gid, "leave")
                elif style[gid] == "lent" and rng.random() < 0.6:
                    pass
                elif g["phase"] == "bet":
                    if host and lea_seat and not lea_seat["hand"] and lea_seat["chips"] >= 5:
                        A(g, HUMAN, "bet", amount=5, who=lea)
                    elif host and rng.random() < 0.02 and any(s["hand"] for s in t["seats"]):
                        A(g, HUMAN, "deal")
                    elif not seat["hand"] and rng.random() < 0.5:
                        A(g, gid, "rebuy") if seat["chips"] < 5 else A(g, gid, "bet", amount=rng.randint(5, min(seat["chips"], 60)))
                elif g["phase"] == "play":
                    if host and lea and t["turn"] == lea:
                        A(g, HUMAN, "hit" if lea_seat["hand"]["total"] < 14 else "stand", who=lea)
                    elif host and any(p["pid"] == t["turn"] and bots.is_bot(p) for p in g["players"]) and rng.random() < 0.01:
                        A(g, HUMAN, "skip")
                    elif t["my_turn"] and rng.random() < 0.5:
                        h = seat["hand"]
                        if style[gid] == "fou" and len(h["cards"]) == 2 and seat["chips"] >= h["bet"] and rng.random() < 0.3:
                            A(g, gid, "double")
                        else:
                            A(g, gid, "hit" if h["total"] < rng.choice((13, 15, 17)) else "stand")
                elif g["phase"] == "results" and host:
                    res_at = res_at if res_at and res_at[0] == g["round"] else (g["round"], clock.t)
                    if clock.t - res_at[1] >= 3:
                        done += 1
                        if done < rounds:
                            A(g, HUMAN, "next")
                            opened[0] = clock.t
        else:
            raise AssertionError(f"partie bloquée : phase {g['phase']}")
        assert not g.get("bots_fail"), "coup de bot refusé"
        for move, b in moves:
            oracle(move, b)
            if move["action"] in ("bet", "rebuy"):
                assert b["phase"] == "bet" and b["t"] - b["opened"] >= bots.THINK["evident"][0]
                continue
            log = b["log"]
            extra = brain.DEAL_SECS if brain._just_dealt(log) else 0 if log[-1]["text"].startswith("reste") else brain.CARD_SECS
            # depuis le dernier changement de la table (une pause ne change rien : le bot reprend sa réflexion)
            assert b["phase"] == "play" and b["t"] - b["since"] >= bots.MIN_GAP + bots.THINK["evident"][0] + extra, (move, log[-1])
        return moves


@pytest.mark.parametrize("seed", range(60))
def test_bots_keep_their_pace_and_strategy_at_an_agitated_table(seed, monkeypatch):
    agitated_game(50_000 + seed, monkeypatch)


@pytest.mark.parametrize("seed", range(30))
def test_short_stacked_bots_go_all_in_rebuy_and_never_double_without_chips(seed, monkeypatch):
    agitated_game(80_000 + seed, monkeypatch, poor=True)
