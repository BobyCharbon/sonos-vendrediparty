"""Plusieurs téléphones interrogent ou jouent en même temps : chaque étape de jeu ne doit s'appliquer qu'une fois.

Régression (audit des jeux) : à la fin d'une question de quiz, les rafraîchissements simultanés de tous les
téléphones déclenchaient chacun la révélation ; en mode Survie, une seule question ratée retirait toutes les vies."""
import sys
import threading
import time

import pytest
from starlette.requests import Request

from app import games, main, quiz


@pytest.fixture(autouse=True)
def fast_thread_switching(monkeypatch):
    """Changements de fil très fréquents : rend la course visible à coup sûr si le verrou manque."""
    old = sys.getswitchinterval()
    sys.setswitchinterval(1e-6)
    monkeypatch.setattr(main.store.session, "games", {})
    monkeypatch.setattr(main.store, "save", lambda notify=True: None)  # pas d'écriture disque pendant le test
    yield
    sys.setswitchinterval(old)


def request() -> Request:
    return Request({"type": "http", "method": "GET", "path": "/", "headers": [], "query_string": b"",
                    "client": ("10.0.0.9", 5000)})


def all_at_once(fn, n=8):
    gate = threading.Barrier(n)
    errors = []

    def run():
        gate.wait()
        try:
            fn()
        except Exception as e:  # noqa: BLE001 - remonté par l'assertion du test
            errors.append(e)
    threads = [threading.Thread(target=run) for _ in range(n)]
    for t in threads:
        t.start()
    for t in threads:
        t.join()
    return errors


def survival_quiz() -> dict:
    g = games.new_game("quiz", "host-aaaaaaaa", "Hôte", code="1234")
    games.join(g, "guest-bbbbbbbb", "Bob")
    quiz.configure(g, {"mode": "survival", "lives": 3})
    games.start(g)
    main.store.session.games["1234"] = g
    return g


def test_simultaneous_polls_at_the_end_of_a_question_take_one_life_only():
    for _ in range(40):
        g = survival_quiz()
        g["quiz"]["cur"]["end"] = time.time() - 1  # le chrono vient d'arriver à zéro, personne n'a répondu
        assert not all_at_once(lambda: main.game_state("1234", request(), guest_id="host-aaaaaaaa"))
        lives = [s["lives"] for s in g["quiz"]["scores"].values()]
        assert lives == [2, 2], f"une question ratée a retiré {3 - min(lives)} vies"


def test_simultaneous_last_bets_deal_the_blackjack_hand_once(monkeypatch):
    deals = []
    real_deal = games.bj_deal
    monkeypatch.setattr(games, "bj_deal", lambda g, *a: (deals.append(1), real_deal(g, *a)))
    for _ in range(40):
        deals.clear()
        g = games.new_game("blackjack", "host-aaaaaaaa", "Hôte", code="4321")
        games.join(g, "guest-bbbbbbbb", "Bob")
        main.store.session.games["4321"] = g
        games.start(g)
        bet = lambda gid: main.game_action("4321", main.GameAction(guest_id=gid, name="x", action="bet", amount=10), request())  # noqa: E731
        errors = all_at_once(lambda: [bet(gid) for gid in ("host-aaaaaaaa", "guest-bbbbbbbb")], n=4)
        assert all(getattr(e, "status_code", None) == 409 for e in errors), errors  # mise refusée après la donne : normal
        assert len(deals) == 1, f"la main a été distribuée {len(deals)} fois"


def test_host_and_admin_tapping_next_together_move_on_one_question_only():
    """L'animateur et l'admin (animateur lui aussi) touchent « Question suivante » au même moment : la page envoie l'étape
    qu'elle voit (step = phase:manche) ; le second appui, arrivé après le premier, ne saute pas la nouvelle question."""
    for _ in range(40):
        g = games.new_game("whoof", "host-aaaaaaaa", "Hôte", code="5678")
        games.join(g, "guest-bbbbbbbb", "Bob")
        g["leads"] = ["guest-bbbbbbbb"]
        main.store.session.games["5678"] = g
        games.start(g)
        g["phase"] = "results"
        seen = f'{g["phase"]}:{g["round"]}'
        before = g["round"]
        nxt = lambda gid: main.game_action("5678", main.GameAction(guest_id=gid, name="x", action="next", step=seen), request())  # noqa: E731
        errors = all_at_once(lambda: nxt("host-aaaaaaaa" if threading.get_ident() % 2 else "guest-bbbbbbbb"), n=4)
        assert all(getattr(e, "status_code", None) == 409 for e in errors), errors
        assert g["round"] == before + 1, f"{g['round'] - before} questions passées d'un coup"


def test_simultaneous_reads_apply_one_bot_move_only(monkeypatch):
    """Bots (app/bots) : 8 téléphones lisent au même instant, le bot dont c'est le tour est dû : un seul coup appliqué."""
    from app import bots
    for _ in range(20):
        main.store.session.games.clear()
        g = games.new_game("president", "host-aaaaaaaa", "Hôte", code="2468")
        games.join(g, "host-aaaaaaaa", "Hôte")
        main.store.session.games["2468"] = g
        for _ in range(2):
            bots.add(g)
        games.start(g)
        s, past = g["president"], time.time() - 100
        s["turn"], s["turn_at"], g["updated_at"] = bots.in_game(g)[0]["id"], past, past
        s["turn_of"] = [s["turn"], s["trick"]]
        main.store.last_seen["host-aaaaaaaa"] = time.time()
        before, acts = s["revision"], len(s.get("acts", {}))
        assert not all_at_once(lambda: main.game_state("2468", request(), guest_id="host-aaaaaaaa"))
        assert s["revision"] == before + 1, f"{s['revision'] - before} coups de bots pour une seule échéance"
        assert len(s["acts"]) == acts + 1 or not s["pile"]  # un 2 ou un joker ferme le pli : les coups du pli repartent de zéro


def test_simultaneous_reads_in_a_batch_phase_play_one_move_per_bot(monkeypatch):
    """Phase simultanée (question du Quiz) : 3 bots dus, 8 lectures au même instant → exactement 3 réponses."""
    from types import SimpleNamespace
    from app import bots
    brain = SimpleNamespace(ACTIONS={"qans"}, pace=lambda view: {"gap": 0, "min_gap": 0, "batch": True},
                            decide=lambda view, ctx: {"action": "qans", "amount": 0} if view["phase"] == "q" else None)
    bots.register("quiz", brain)
    try:
        for _ in range(20):
            main.store.session.games.clear()
            g = games.new_game("quiz", "host-aaaaaaaa", "Hôte", code="1357")
            games.join(g, "host-aaaaaaaa", "Hôte")
            main.store.session.games["1357"] = g
            for _ in range(3):
                bots.add(g)
            games.start(g)
            main.store.last_seen["host-aaaaaaaa"] = time.time()
            assert not all_at_once(lambda: main.game_state("1357", request(), guest_id="host-aaaaaaaa"))
            assert sorted(g["quiz"]["cur"]["answers"]) == sorted(p["id"] for p in bots.in_game(g))
    finally:
        bots.register("quiz", None)
