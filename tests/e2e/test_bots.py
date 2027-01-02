"""Bots en vrai navigateur (demande du 01.01.2027) : pour chaque jeu du premier lot, l'animateur ajoute des bots depuis
l'écran (« ＋ Ajouter un bot », ou « Asseoir un bot ici » sur une place vide du poker), lance, et la partie va à son terme
sans que personne ne joue pour eux. L'humain joue ses propres coups par la route de jeu (comme son téléphone) ; les bots
jouent seuls, au tick des lectures du vrai serveur. Captures : E2E_SHOTS (sinon test-results/shots)."""
import random
import time

import pytest

pytest.importorskip("playwright.sync_api")
from playwright.sync_api import expect  # noqa: E402

from tests.e2e.helpers import Phone, Server, wait_state  # noqa: E402


def nbots(s):
    return sum(1 for p in s["players"] if p.get("bot"))


def add_bots_from_screen(phone, n):
    """Touche « ＋ Ajouter un bot » n fois ; le didacticiel s'ouvre au premier ajout seulement, et se passe."""
    for k in range(n):
        before = nbots(phone.state())
        phone.tap("[data-botadd]")
        wait_state(phone, lambda s: nbots(s) == before + 1)
        tuto = phone.page.locator(".g-bot-tuto")
        if k == 0:
            expect(tuto).to_be_visible()
            phone.shot(f"bots-{phone.code}-didacticiel")
            phone.page.locator('.g-bot-tuto [data-tuto="skip"]').first.click()
        expect(tuto).to_have_count(0)


def bots_visible(phone, n):
    """Chaque bot se voit : son nom « … 🤖 » et la tête de robot à la place de l'initiale."""
    expect(phone.page.locator(".qs-av-bot, .g-pill-bot, .pk-av-bot").locator("visible=true").first).to_be_visible()
    names = [p["name"] for p in phone.state()["players"] if p.get("bot")]
    assert len(names) == n and all(x.endswith("🤖") for x in names), names


def play(phone, move, done, limit, every=0.4):
    """L'humain lit sa vue comme son téléphone et joue ses coups, jusqu'à done(s) ; rend le dernier état."""
    end = time.monotonic() + limit
    while time.monotonic() < end:
        s = phone.state()
        if done(s):
            return s
        m = move(s)
        if m:
            phone.act(m.pop("action"), **m)
        time.sleep(every)
    raise AssertionError(f"partie bloquée (phase={s.get('phase')}, round={s.get('round')})")


def finish(phone, server, name):
    phone.shot(name)
    assert not phone.errors, phone.errors
    assert not server.errors(), server.errors()[-3000:]


POKER_QUIET = "".join(f'localStorage.setItem("{k}", "1");' for k in ("vp-poker-tuto", "vp-poker-tuto-omaha", "vp-poker-tuto-pine",
                                                                     "vp-poker-tuto-fl", "vp-poker-tuto-host", "vp-poker-table-tip"))


@pytest.fixture
def table(gpu_browser):
    # Poker et Blackjack sont des tables 3D (poker-scene.js) : sans carte graphique, la 3D logicielle bloque le fil principal
    # quand la machine est chargée (suite en parallèle), et un toucher peut ne pas être pris à temps (conftest.GPU_ARGS).
    browser = gpu_browser
    made = []

    def make(kind, **options):
        server = Server()
        boby = Phone(browser, server, "Boby")
        made.append((boby, server))
        if kind == "poker":  # didacticiels du poker déjà vus (comme tests/e2e/test_poker_table.py) : ici, ceux des bots
            boby.ctx.add_init_script(POKER_QUIET)
        boby.create(kind, **options)
        if not boby.state().get("me"):
            boby.tap('[data-gact="join"]')
            wait_state(boby, lambda g: g.get("me"))
        return boby, server
    yield make
    for phone, server in made:
        phone.close()
        server.stop()


# ── Président : une manche complète à 3 (l'humain suit le conseil de sa vue) ──
def human_president(s):
    v = s["president"]
    if s["phase"] == "exchange":
        ex = v["exchange"]
        return {"action": "prexchange", "values": ex["hint"], "guess": ex["token"]} if ex["count"] and not ex["automatic"] and not ex["sent"] else None
    if s["phase"] != "play" or not v.get("my_turn") or not v.get("hint"):
        return None
    h = v["hint"]
    return {"action": "prpass", "guess": v["token"]} if h.get("pass") else {"action": "prplay", "values": h["cards"], "guess": v["token"]}


def test_president_against_two_bots(table):
    boby, server = table("president")
    add_bots_from_screen(boby, 2)
    bots_visible(boby, 2)
    boby.shot("bots-president-salle")
    boby.tap('[data-gact="start"]')
    wait_state(boby, lambda s: s["phase"] != "lobby")
    boby.page.wait_for_timeout(2500)
    boby.shot("bots-president-partie")
    expect(boby.page.locator(".pr-avatar-bot").first).to_be_visible()  # tête de robot autour de la table, pas l'initiale
    assert boby.page.locator(".pr-avatar-bot").count() == 2
    s = play(boby, human_president, lambda s: s["phase"] == "end", 300)
    assert len(s["president"]["ranking"]) == 3
    finish(boby, server, "bots-president-fin")


# ── Quiz : 5 questions de 8 s contre 2 bots, jusqu'au classement final ──
def test_quiz_against_two_bots(table):
    boby, server = table("quiz")
    add_bots_from_screen(boby, 2)
    bots_visible(boby, 2)
    boby.act("qset", settings={"mode": "classic", "count": 5, "time": 8})
    boby.page.wait_for_timeout(1500)
    boby.shot("bots-quiz-salle")
    boby.tap('[data-gact="start"]')
    rnd = random.Random(3)

    def move(s):
        q = (s.get("quiz") or {}).get("q") or {}
        if s["phase"] == "q" and q.get("mine") is None and not q.get("locked") and q.get("dur", 0) - q.get("left", 0) > 2:
            return {"action": "qans", "amount": rnd.randrange(4), "guess": s["quiz"]["token"]}
        return None
    wait_state(boby, lambda s: s["phase"] == "q", timeout=15)
    boby.shot("bots-quiz-question")
    bot_names = {p["name"] for p in boby.state()["players"] if p.get("bot")}
    answered = set()

    def done(s):  # relève à chaque révélation qui a répondu : chaque bot doit avoir au moins une réponse comptée
        answered.update(r["name"] for r in ((s.get("quiz") or {}).get("q") or {}).get("res") or [])
        return s["phase"] == "end"
    play(boby, move, done, 240, every=0.3)
    assert bot_names <= answered, f"bots sans aucune réponse : {bot_names - answered}"
    finish(boby, server, "bots-quiz-fin")


# ── Blackjack : 3 mains contre 3 bots (l'humain mise 10, tire sous 15) ──
def test_blackjack_against_three_bots(table):
    boby, server = table("blackjack")
    add_bots_from_screen(boby, 3)
    bots_visible(boby, 3)
    boby.tap('[data-gact="start"]')
    # Sur le tapis aussi, chaque bot a sa tête de robot devant son prénom (pas seulement dans la liste sous la table).
    wait_state(boby, lambda s: s["phase"] == "bet")
    expect(boby.page.locator(".bj-table .bj-seat.bj-bot .qs-av-bot")).to_have_count(3)
    seen, rounds = {}, 3

    def move(s):
        t, me = s["bj"], s.get("me") or {}
        seat = next((x for x in t["seats"] if x["pid"] == me.get("pid")), None)
        if s["phase"] == "bet" and seat and not seat["hand"]:
            return {"action": "rebuy"} if seat["chips"] < t["min_bet"] else {"action": "bet", "amount": min(10, seat["chips"])}
        if s["phase"] == "play" and t["my_turn"]:
            return {"action": "hit" if seat["hand"]["total"] < 15 else "stand"}
        if s["phase"] == "results":
            at = seen.setdefault(s["round"], time.monotonic())
            if s["round"] == 1 and at == seen[1] and "shot" not in seen:
                seen["shot"] = 1
                boby.shot("bots-blackjack-resultats")
            if time.monotonic() - at >= 4 and s["round"] < rounds:
                return {"action": "next"}
        return None
    play(boby, move, lambda s: s["phase"] == "results" and s["round"] >= rounds and time.monotonic() - seen.get(s["round"], 1e12) > 3, 300)
    finish(boby, server, "bots-blackjack-fin")


# ── Casino (en jetons) : 3 tours contre 2 bots ; l'humain mise puis se dit prêt, la roue tourne ses 7 s ──
def test_casino_against_two_bots(table):
    boby, server = table("casino")
    add_bots_from_screen(boby, 2)
    bots_visible(boby, 2)
    boby.tap('[data-gact="start"]')
    spins, rounds, state = {}, 3, {}

    def move(s):
        c, pid = s["casino"], s["me"]["pid"]
        if s["phase"] == "results":
            at = spins.setdefault(s["round"], time.monotonic())
            if time.monotonic() - at >= 8.5 and s["round"] < rounds:
                return {"action": "next"}
            return None
        if s["phase"] != "bet":
            return None
        r = state.setdefault(s["round"], {"bet": False})
        if not r["bet"]:
            r["bet"] = True
            return {"action": "cbet", "target": "color:red", "amount": 5}
        if not c.get("me_ready") and pid not in (c.get("ready") or []) and not r.get("ready"):
            r["ready"] = True
            return {"action": "cready"}
        return None
    play(boby, move, lambda s: s["phase"] == "results" and s["round"] >= rounds and time.monotonic() - spins.get(s["round"], 1e12) > 8, 300)
    finish(boby, server, "bots-casino-fin")


# ── Poker (Éclair) : l'animateur s'assoit, puis touche deux places vides → « Asseoir un bot ici » ; jusqu'au vainqueur ──
def human_poker(s):
    p = s["poker"]
    me = p.get("me") or {}
    if me.get("seat") is None or s["phase"] == "end":
        return None
    if me.get("return_choice") == "ask":
        return {"action": "pkreturn", "target": "post"}
    if me.get("discard") and not me["discard"].get("done"):
        return {"action": "pkdiscard", "target": me["discard"]["suggested"], "guess": p["token"]}
    if not me.get("my_turn") or not p.get("turn") or p["turn"]["secs"] < 0.5:
        return None
    return {"action": "pkcall" if me.get("to_call") else "pkcheck", "guess": p["token"]}


def test_poker_eclair_against_two_bots(table):
    boby, server = table("poker")
    page = boby.page
    boby.tap('.pk-actions [data-pk="tables"]')
    expect(page.locator('.pk-pc[data-id="eclair"]')).to_be_visible()
    page.locator('.pk-pc[data-id="eclair"]').click()
    expect(page.locator('.pk-pc[data-id="eclair"]')).to_have_attribute("aria-checked", "true", timeout=6000)
    page.locator(".pk-sheet:not([hidden]) .pk-sheet-x").first.click()
    boby.tap('.pk-seat [data-pk="sit"]:not([disabled])')
    # Pas encore assis, l'animateur a déjà le choix : « M'asseoir ici » (doré) ou « Asseoir un bot ici » (relecture du 02.01).
    expect(page.locator(".pk-sheet [data-botadd]")).to_be_visible()
    expect(page.locator(".pk-sheet h3")).to_have_text("Place libre")
    page.locator('.pk-sheet [data-go="sit"]').click()
    wait_state(boby, lambda s: s["poker"]["me"].get("seat") is not None)
    for k in range(2):
        page.wait_for_timeout(1200)
        before = nbots(boby.state())
        boby.tap('.pk-seat [data-pk="sit"]:not([disabled])')
        expect(page.locator(".pk-sheet [data-botadd]")).to_be_visible()
        if k == 0:
            boby.shot("bots-poker-place-vide")
        page.locator(".pk-sheet [data-botadd]").click()
        s = wait_state(boby, lambda s: nbots(s) == before + 1)
        if k == 0:
            tuto = page.locator(".g-bot-tuto")
            expect(tuto).to_be_visible()
            page.locator('.g-bot-tuto [data-tuto="skip"]').first.click()
    # Le bot s'assoit lui-même à la place demandée (addbot + amount), à son rythme.
    s = wait_state(boby, lambda s: sum(1 for x in s["poker"]["seats"] if not x.get("empty")) == 3, timeout=20)
    bots_visible(boby, 2)
    boby.tap('.pk-actions [data-pk="start"]')
    wait_state(boby, lambda s: s["phase"] == "play")
    page.wait_for_timeout(4000)
    boby.shot("bots-poker-main")
    s = play(boby, human_poker, lambda s: s["phase"] == "end", 600)
    finish(boby, server, "bots-poker-fin")


def test_poker_host_can_change_level_from_the_bot_seat(table):
    phone, server = table("poker")
    page = phone.page
    page.evaluate("localStorage.setItem('vp-bots-tuto','1')")
    phone.tap('.pk-seat [data-pk="sit"]:not([disabled])')
    phone.tap('.pk-sheet [data-botadd]')
    avatar = page.locator(".pk-av-bot").first
    expect(avatar).to_be_visible(timeout=15000)
    page.wait_for_timeout(1000)  # protection contre le toucher d'une place qui vient d'être prise
    avatar.click()
    page.locator('[data-botlevel="fort"]').click(timeout=5000)
    wait_state(phone, lambda s: any(p.get("bot_level") == "fort" for p in s["players"]))
    expect(page.locator('[data-botlevel="fort"]')).to_have_attribute("aria-checked", "true")
    assert not phone.errors
