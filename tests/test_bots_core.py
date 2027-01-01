"""Socle des bots (app/bots, main.bots_tick) : ajout, vue seule, secret, reprise de place, rythme, attente, salle, comptes."""
import ast
import copy
import json
import pathlib
import random
from types import SimpleNamespace

import pytest
from fastapi import HTTPException

from app import bots, games, main, pet_reactions, quiz, seat_rename, store_app
from app.bots import president as pbrain
from tests.bots_kit import HUMAN, Clock, Spy, act, bot_ids, bots_env, no_cheat, play_out, poll, request, table  # noqa: F401

pytestmark = pytest.mark.usefixtures("bots_env")


def fake(actions=("qans",), move=None, **extra):
    """Faux cerveau (tests seulement, décision D17) : joue `move(view, ctx)`."""
    return SimpleNamespace(ACTIONS=set(actions), decide=move or (lambda view, ctx: None), **extra)


@pytest.fixture
def brains():
    posed = []

    def put(kind, module):
        posed.append(kind)
        bots.register(kind, module)
    yield put
    for kind in posed:
        bots.register(kind, None)


def refused(fn, code=409):
    with pytest.raises(HTTPException) as e:
        fn()
    assert e.value.status_code == code
    return e.value.detail


# ───────────────────────────── ajout, retrait, niveau ─────────────────────────────
def test_add_remove_and_level_are_for_the_host_only():
    g = table("president", humans=2, bots=1)
    bot = games.player(g, bot_ids(g)[0])
    assert bot["name"] == "Bip 🤖" and not bot.get("manual") and bot["id"].startswith("bot:")
    assert refused(lambda: act(g, "human-00000001", "addbot"), 403)
    assert refused(lambda: act(g, "human-00000001", "removebot", target=bot["pid"]), 403)
    act(g, HUMAN, "botlevel", target=bot["pid"], guess="fort")
    assert bot["bot"]["level"] == "fort"
    assert refused(lambda: act(g, HUMAN, "botlevel", target=bot["pid"], guess="expert")) == "Niveau indisponible."
    assert refused(lambda: act(g, HUMAN, "removebot", target=games.player(g, "human-00000001")["pid"])) == "Ce joueur n'est pas un bot."
    act(g, HUMAN, "removebot", target=bot["pid"])
    assert not bot_ids(g)


def test_limits_phase_games_and_sips():
    g = table("president", humans=1, bots=5)
    assert len(bot_ids(g)) == 5 and len(g["players"]) == 6
    assert refused(lambda: act(g, HUMAN, "addbot")) == "Plus de place pour un bot à cette table."
    g = table("president", humans=1, bots=2, code="4243")
    act(g, HUMAN, "start")
    assert refused(lambda: act(g, HUMAN, "addbot")) == "Ajoute les bots avant de lancer la partie."
    g = table("divan", humans=1, bots=0, code="4244")
    assert refused(lambda: act(g, HUMAN, "addbot")) == "Pas de bots dans ce jeu."
    g = table("blackjack", humans=1, bots=0, code="4245", sips=2)
    bots.register("blackjack", fake(("bet",)))
    try:
        assert "gorgées" in refused(lambda: act(g, HUMAN, "addbot"))
    finally:
        bots.register("blackjack", None)


@pytest.mark.parametrize("kind", sorted(set(games.GAMES) - {"room"}))
def test_addbot_is_never_action_unavailable(kind):
    g = table(kind, humans=1, bots=0, code="5151")
    try:
        act(g, HUMAN, "addbot")
        assert bots.brain(kind) and bot_ids(g)
    except HTTPException as e:
        assert e.status_code == 409 and e.detail in ("Pas de bots dans ce jeu.",), e.detail


def test_a_robot_is_refused_in_a_human_name_and_bot_names_pass_the_filters():
    assert main.name_refusal("Léa 🤖", False) == "Le 🤖 est réservé aux bots."
    g = table("president", humans=1, bots=0)
    assert refused(lambda: act(g, "guest-aaaaaaaa", "join", name="Bip 🤖"), 400)
    for n in bots.BOT_NAMES:
        assert main.name_refusal(n, True) == ""
        assert not store_app.name_refused(n + bots.MARK)
        assert not store_app.DRINK_RE.search(n + bots.MARK)


# ───────────────────────────── vue seule, pas de triche ─────────────────────────────
def test_the_brain_only_ever_receives_the_view_of_its_own_phone(brains):
    spy = Spy(pbrain)
    brains("president", spy)
    with Clock() as clock:
        g = table("president", humans=1, bots=2)
        act(g, HUMAN, "start")
        play_out(g, clock)
    assert spy.views
    for v in spy.views:
        assert {"players", "phase", "president", "is_host"} <= set(v), "le cerveau a reçu autre chose qu'une vue"
        assert not v["is_host"] and "hands" not in json.dumps(v) and "president" in v


def test_no_cheat_other_hands_never_change_the_move():
    with Clock():
        no_cheat_president()


def no_cheat_president():
    g = table("president", humans=1, bots=2)
    games.start(g)
    s = g["president"]
    bot = next(b for b in bot_ids(g) if b != s["turn"]) if s["turn"] != HUMAN else bot_ids(g)[0]
    s["turn"] = bot  # à lui de jouer, ouverture
    for level in bots.LEVELS:
        def scramble(x):
            hs = x["president"]["hands"]
            others = [i for i in hs if i != bot]
            pool = [c for i in others for c in hs[i]]
            random.Random(3).shuffle(pool)
            for i in others:
                n = len(hs[i])
                hs[i], pool = sorted(pool[:n], key=lambda c: (games.president.rank(c), c)), pool[n:]
            x["president"]["deal"] = x["president"]["deal"]  # même donne, mêmes jetons
        move = no_cheat(g, bot, scramble, pbrain, level)
        assert move and move["action"] in pbrain.ACTIONS


def test_the_host_never_sees_a_bot_hand_nor_plays_for_it():
    g = table("president", humans=2, bots=1)
    games.start(g)
    bot = bot_ids(g)[0]
    hand = g["president"]["hands"][bot]
    seen = json.dumps(main.full_view(g, HUMAN))
    assert not any(f'"{c}"' in seen for c in hand)
    row = next(p for p in main.full_view(g, HUMAN)["players"] if p.get("bot"))
    assert row["online"] and not row["manual"] and "seen_ago" not in row and "twin" not in row


def test_who_a_bot_answers_for_the_host_himself(brains):
    brains("quiz", fake(("qans",)))
    g = table("quiz", humans=1, bots=1)
    act(g, HUMAN, "start")
    bot = bot_ids(g)[0]
    act(g, HUMAN, "qans", amount=0, who=games.player(g, bot)["pid"])
    assert set(g["quiz"]["cur"]["answers"]) == {HUMAN}, "l'animateur a répondu pour le bot"


def test_handover_away_succession_reclaim_attach_and_rename_refuse_a_bot():
    g = table("president", humans=1, bots=2)
    b = games.player(g, bot_ids(g)[0])
    assert refused(lambda: act(g, HUMAN, "handover", target=b["pid"])) == "Choisis un joueur présent avec son téléphone"
    assert refused(lambda: act(g, HUMAN, "away", target=b["pid"])) == "Un bot ne se lève pas"
    assert main.reclaim_seat(g, "guest-bbbbbbbb", b["name"], "10.0.0.9") == "guest-bbbbbbbb"
    assert not seat_rename.can_rename(g, b["id"], "guest-bbbbbbbb")
    assert refused(lambda: act(g, HUMAN, "nreport", target=b["pid"])) == "Un bot ne se signale pas : son nom vient de Party."
    assert main.is_online(g, b["id"]) and main.gate_free(b["id"])
    games.leave(g, HUMAN)
    assert not g["host"], "la succession de l'animateur ne choisit jamais un bot"


def test_last_human_leaving_takes_the_bots_and_deletes_the_game():
    g = table("president", humans=1, bots=2)
    act(g, HUMAN, "leave")
    assert "4242" not in main.store.session.games and not g["players"]


# ───────────────────────────── rythme ─────────────────────────────
def test_pace_floors_one_move_per_read_and_the_pause_freezes_all(brains):
    plays = []

    def move(view, ctx):
        s = view["president"]
        if not s["my_turn"]:
            return None
        h = s["hint"]
        return {"action": "prpass", "guess": s["token"], "wait": 0} if h.get("pass") else {"action": "prplay", "values": h["cards"], "guess": s["token"], "wait": 0}
    brain = fake(pbrain.ACTIONS, move)
    real = main.bot_play
    brains("president", brain)
    with Clock() as clock:
        g = table("president", humans=1, bots=2)
        games.start(g, random.Random(5))
        main.bot_play = lambda g, gid, m: (plays.append(clock.t), real(g, gid, m))
        try:
            s = g["president"]
            s["turn"] = bot_ids(g)[0]
            g["updated_at"] = clock.t
            for _ in range(60):
                clock(0.25)
                n = len(plays)
                poll(g)
                assert len(plays) - n <= 1, "deux coups de bots dans une même lecture"
                if s["turn"] == HUMAN and g["phase"] == "play":
                    break
            assert plays and plays[0] - 1_000_000.0 >= bots.MIN_GAP, "un bot a joué avant le plancher de 1 s"
            assert all(b - a >= bots.GAP for a, b in zip(plays, plays[1:])), "deux coups de bots à moins de 1,2 s"
            g["paused"] = {"at": clock.t, "by": "Ana"}
            s["turn"], n = bot_ids(g)[0], len(plays)
            for _ in range(10):
                clock(1)
                poll(g)
            assert len(plays) == n, "un bot a joué pendant la pause"
        finally:
            main.bot_play = real


def test_the_president_bot_waits_for_the_trick_to_be_collected():
    with Clock() as clock:
        g = table("president", humans=1, bots=2)
        games.start(g, random.Random(5))
        s = g["president"]
        bot = bot_ids(g)[0]
        s.update(turn=bot, pile=None, closed={"key": "x", "reason": "two", "by": bot, "cards": []},
                 turn_at=clock.t, turn_of=[bot, s["trick"]])
        g["updated_at"], rev = clock.t, s["revision"]
        while s["revision"] == rev:
            clock(0.5)
            poll(g)
            assert clock.t - 1_000_000.0 < 10, "le bot n'a jamais rouvert le pli"
        assert clock.t - 1_000_000.0 >= pbrain.CLOSED_SECS + bots.THINK["normal"][0] - 0.5, "rouvert sous l'animation du pli ramassé"


def test_the_real_presence_path_lets_the_bots_play():
    """Sans écrire last_seen à la main : le téléphone qui lit (game_presence → store.seen) suffit."""
    with Clock() as clock:
        g = table("president", humans=1, bots=2)
        act(g, HUMAN, "start")
        main.store.last_seen.pop(HUMAN, None)
        s = g["president"]
        s["turn"], rev = bot_ids(g)[0], s["revision"]
        for _ in range(20):
            clock(0.5)
            main.game_state(g["code"], request(), guest_id=HUMAN, name="Ana")
        assert s["revision"] > rev


def test_no_human_online_everything_waits_even_when_the_tv_reads(brains):
    brains("quiz", fake(("qans",)))
    with Clock() as clock:
        g = table("quiz", humans=1, bots=1)
        act(g, HUMAN, "start")
        poll(g)
        cur, t0 = copy.deepcopy(g["quiz"]["cur"]), clock.t
        main.store.last_seen[HUMAN] = clock.t - 1000  # l'humain a fermé son téléphone ; la télé lit chaque seconde
        for _ in range(120):
            clock(1)
            main.tv_game(g["code"], request())
        assert g["quiz"]["cur"]["start"] == cur["start"] and g.get("bots_hold"), "la question a avancé sans humain"
        poll(g)  # il revient : les heures sont décalées, rien n'a couru
        assert not g.get("bots_hold") and g["phase"] == "q"
        assert g["quiz"]["cur"]["end"] - clock.t == pytest.approx(cur["end"] - t0, abs=1.5)


def test_a_broken_brain_never_breaks_the_read(brains):
    def boom(view, ctx):
        raise RuntimeError("cerveau cassé")
    brains("president", fake(pbrain.ACTIONS, boom))
    with Clock() as clock:
        g = table("president", humans=1, bots=2)
        games.start(g)
        clock(5)
        assert poll(g)["type"] == "president"
        assert g["bots_fail"] > clock.t


def test_a_game_survives_json_and_the_bot_plays_again():
    with Clock() as clock:
        g = table("president", humans=1, bots=2)
        act(g, HUMAN, "start")
        g2 = json.loads(json.dumps(g))
        main.store.session.games[g["code"]] = g2
        play_out(g2, clock)
        assert g2["phase"] == "end"


# ───────────────────────────── parties complètes (cerveau de référence) ─────────────────────────────
@pytest.mark.parametrize("level", bots.LEVELS)
@pytest.mark.parametrize("n_bots", [2, 3, 5])
def test_full_president_rounds_against_bots(level, n_bots):
    with Clock() as clock:
        g = table("president", humans=1, bots=n_bots, code=f"7{n_bots}{bots.LEVELS.index(level)}0")
        for b in bot_ids(g):
            act(g, HUMAN, "botlevel", target=games.player(g, b)["pid"], guess=level)
        for _ in range(3):  # trois manches : échanges compris
            act(g, HUMAN, "start")
            play_out(g, clock)
            s = g["president"]
            assert sorted(s["finished"]) == sorted(p["id"] for p in g["players"])
            assert sum(map(len, s["hands"].values())) + len(s["discard"]) + (len(s["pile"]["cards"]) if s["pile"] else 0) == 54


# ───────────────────────────── comptes ─────────────────────────────
def test_quiz_record_never_keeps_a_bot_and_one_human_never_wins(monkeypatch, tmp_path):
    monkeypatch.setattr(quiz, "STATS_PATH", tmp_path / "q.json")
    g = table("quiz", humans=1, bots=0)
    games.join(g, "bot:aaaaaaaaaaaa", "Bip 🤖")
    quiz.init(g)
    g["quiz"]["scores"] = {HUMAN: {"pts": 5, "ok": 1, "n": 1, "best": 1, "themes": {}},
                           "bot:aaaaaaaaaaaa": {"pts": 9, "ok": 2, "n": 2, "best": 2, "themes": {}}}
    monkeypatch.setattr(quiz, "_sc", lambda g, gid: g["quiz"]["scores"][gid])
    quiz.record(g)
    data = json.loads((tmp_path / "q.json").read_text())["players"]
    assert all("Bip" not in st["name"] for st in data.values())
    assert all(st["wins"] == 0 for st in data.values())


def test_zicou_needs_two_humans_when_bots_play():
    g = {"type": "president", "options": {}, "players": [{"id": HUMAN}, {"id": "bot:aaaaaaaaaaaa"}]}
    assert not pet_reactions.rewardable_game(g)
    g["players"].append({"id": "human-00000001"})
    assert pet_reactions.rewardable_game(g)
    assert pet_reactions.rewardable_game({"type": "quiz", "options": {}, "players": [{"id": HUMAN}]})


# ───────────────────────────── salle de jeux ─────────────────────────────
def room_with_bot(brains=None):
    room = table("room", humans=1, bots=2, code="9090")
    assert len(bot_ids(room)) == 2
    return room


@pytest.mark.parametrize("kind,follows", [("president", True), ("divan", False)])
def test_room_bots_follow_only_into_a_bot_game(kind, follows):
    room = room_with_bot()
    act(room, HUMAN, "launch", settings={"type": kind})
    child = main.store.session.games[room["current"]]
    assert bool(bot_ids(child)) == follows
    if not follows:
        assert child["bots_note"] == "Bip 🤖 et Pixel 🤖 ne jouent pas à ce jeu : ils attendront le suivant."
        assert main.full_view(child, HUMAN)["bots_note"] == child["bots_note"]
    games.room_merge(room, child)
    assert not any(i.startswith("bot:") for i in room["rpts"]) and all("🤖" not in r["name"] for r in games.room_view(room, HUMAN, None)["board"])


def test_room_bots_stay_out_of_a_game_with_sips(brains):
    brains("casino", fake(("cbet",)))
    room = room_with_bot()
    act(room, HUMAN, "launch", settings={"type": "casino", "sips": 2})
    child = main.store.session.games[room["current"]]
    assert not bot_ids(child) and child["bots_note"] == "Les bots ne jouent pas avec les gorgées : ils attendront le suivant."


def test_room_bots_never_block_a_launch_where_they_do_not_follow():
    room = table("room", humans=6, bots=3, code="9191")
    act(room, HUMAN, "launch", settings={"type": "neon"})
    child = main.store.session.games[room["current"]]
    assert not bot_ids(child) and len(child["players"]) == 6


def test_a_bot_added_in_a_game_of_the_room_is_in_both_and_leaves_both():
    room = room_with_bot()
    act(room, HUMAN, "launch", settings={"type": "president"})
    child = main.store.session.games[room["current"]]
    act(child, HUMAN, "addbot")
    new = [b for b in bot_ids(child) if b not in bot_ids(room)]
    assert not new and len(bot_ids(room)) == 3
    act(child, HUMAN, "removebot", target=games.player(child, bot_ids(child)[0])["pid"])
    assert len(bot_ids(room)) == len(bot_ids(child)) == 2


# ───────────────────────────── garde des cerveaux ─────────────────────────────
BRAIN_FILES = [f for f in (pathlib.Path(bots.__file__).parent).glob("*.py") if f.name != "__init__.py"]
BANNED_IMPORTS = {"app.main", "app.party", "app.game_lock", "app.store", "threading", "time", "socket", "httpx", "requests",
                  "subprocess", "os"}


@pytest.mark.parametrize("path", BRAIN_FILES, ids=lambda p: p.name)
def test_brain_files_read_the_view_only(path):
    tree = ast.parse(path.read_text())
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            assert not {a.name for a in node.names} & BANNED_IMPORTS
        if isinstance(node, ast.ImportFrom):
            mod = ("app." if node.level else "") + (node.module or "")
            assert mod not in BANNED_IMPORTS and not {f"app.{a.name}" for a in node.names} & BANNED_IMPORTS, mod
        if isinstance(node, ast.Name):
            assert node.id not in ("session", "open", "g", "GAMES_LOCK"), node.id
        if isinstance(node, ast.Attribute):
            assert node.attr not in ("session", "time"), node.attr
    mod = bots.brain(path.stem)
    assert mod is not None and mod.ACTIONS and not mod.ACTIONS & main.BOT_FORBIDDEN
    g = games.new_game(path.stem, HUMAN, "Ana")
    table_keys = main.action_table(g, main.GameAction(guest_id=HUMAN, action="x"), HUMAN, "", HUMAN, HUMAN)
    assert mod.ACTIONS <= set(table_keys)


def test_brains_on_disk_are_in_the_bot_games_list():
    # shortcut: tant que les 4 autres cerveaux ne sont pas livrés, ⊆ ; égalité stricte ensuite.
    assert {f.stem for f in BRAIN_FILES} <= bots.BOT_GAMES
