"""Décision de l'admin du 28.11 (question 1, choix b) : dans les jeux de l'app App Store (et de la BETA, sa copie), aucune
RÉPONSE écrite par un joueur n'est montrée aux autres : réponses choisies parmi des propositions (Fantôme de L'Intrus),
Tu me connais ? et Le Masque (texte écrit) cachés. Décision du 30.11 : les PRÉNOMS reviennent au fonctionnement d'avant
(surnom du compte, ou prénom tapé filtré + « Signaler » + « Joueur N » s'il est refusé ou signalé).

Test discriminant : une chaîne sentinelle (des lettres seulement, acceptée par tous les filtres) est envoyée dans CHAQUE
champ texte NON PRÉNOM de CHAQUE action de CHAQUE jeu gardé, depuis l'app ET depuis le web dans une partie où l'app est
entrée ; elle n'apparaît dans aucune réponse lue par l'app ni dans l'état de ces parties. Témoin : une partie du web la montre."""
import json
import re
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from app import games, main, quiz, store_app
from tests.test_features import admin  # noqa: F401 (fixture)

# Version 1.0 de l'app App Store (16.12) : ni Jeux ni Musique dans l'app ; leur code « en mode App Store » reste,
# dormant : porte rouverte ici pour le vérifier (tests/conftest.py, store_doors_open).
pytestmark = pytest.mark.usefixtures("store_doors_open")

STORE_UA = "Mozilla/5.0 (iPhone) AppleWebKit/605.1.15 PartyApp-iOS/1.0.0 PartyStore"
WEB_UA = "Mozilla/5.0 Safari"
SENT = "Zorblax"  # sentinelle : lettres seules, sous 20 signes (roulette), passe le filtre de l'app d'avant le 28.11
KEPT = [k for k in games.GAMES if k not in store_app.HIDDEN_GAMES]
# Toutes les actions des jeux (main.perform_game_action), sauf « end » (qui ferme la partie avant la fin du test).
ACTIONS = ["join", "vote", "guess", "start", "vote_start", "close_vote", "eliminate", "skip_guess", "next", "restart", "up",
           "down", "names", "spin", "dnext", "djoker", "dback", "dheart", "tanswer", "tjudge", "addguest", "mvote", "rvote",
           "pause", "resume", "tq", "treveal", "treport", "finish", "qset", "qans", "qjoker", "qstop", "qpause", "hset",
           "nset", "nteam", "prplay", "prpass", "prexchange", "lkset", "lkvote", "lkskip", "lkswap", "psyans", "psysub",
           "psyreveal", "dbset", "dbvote", "dbskip", "dbswap", "dbrevote", "dbpropose", "dbaccept", "dbrefuse", "dbreport",
           "msset", "mswrite", "msswap", "msshow", "msguess", "mshide", "msreveal", "msreport", "rfset", "rfpick", "rfswap",
           "rfvote", "rfskip", "nreport", "remove", "ban", "handover"]
SETTINGS = {"q": SENT, "a": SENT, "i": SENT, "bet": SENT, "picks": {SENT: SENT}, "unmask": SENT, "team": SENT, "cup": SENT,
            "pid": SENT, "mode": SENT, "themes": [SENT], "packs": [SENT], "cats": [SENT], "public": SENT, "name": SENT,
            "text": SENT, "title": SENT}


def test_the_sentinel_passed_every_filter_before_the_decision():
    assert main.name_refusal(SENT, True) == "" and not store_app.name_refused(SENT)
    assert games.shown_text(SENT, "answer", store=True) == SENT and games.shown_text(SENT, "name", store=True) == SENT



@pytest.fixture(autouse=True)
def isolated(monkeypatch, tmp_path):
    monkeypatch.setattr(main.store.session, "games", {})
    monkeypatch.setattr(main, "save_games", lambda *a, **k: None)
    monkeypatch.setattr(main, "notify_admin", lambda *a, **k: None)
    monkeypatch.setattr(main.journal, "record", lambda *a, **k: None)
    monkeypatch.setattr(quiz, "STATS_PATH", tmp_path / "quiz_stats.json")
    main._game_creations.clear()


class Reader:
    """Un téléphone : toutes les réponses lues sont gardées (celles de l'app sont ensuite fouillées)."""

    def __init__(self, ua):
        self.c = TestClient(main.app, headers={"User-Agent": ua}, raise_server_exceptions=False)
        self.read: list[str] = []

    def get(self, path, **params):
        r = self.c.get(path, params=params)
        self.read.append(r.text)
        return r

    def post(self, path, body):
        main._game_creations.clear()
        r = self.c.post(path, json=body)
        self.read.append(r.text)
        return r


def body(gid, action, kind):
    # Prénoms (join, « + Ajouter », liste de prénoms) : tapés et filtrés depuis le 30.11, jamais la sentinelle.
    return {"guest_id": gid, "name": "Léa", "action": action, "target": SENT,
            "guess": "Tom" if action == "addguest" else SENT, "names": ["Tom", "Lina"],
            "who": SENT, "values": [SENT], "step": "", "terms": True, "amount": 0,
            "settings": {**SETTINGS, "type": "likely" if action == "launch" else SENT}}


def play(code, players, kind, rounds=2):
    """Chaque joueur envoie chaque action avec la sentinelle partout ; « start » / « next » font avancer les phases."""
    for _ in range(rounds):
        for reader, gid in players:
            for action in ACTIONS:
                reader.post(f"/api/games/{code}", body(gid, action, kind))
            reader.get(f"/api/games/{code}", guest_id=gid, name="Léa")


def app_side_text(app: Reader) -> str:
    return "\n".join(app.read)


def store_state() -> str:
    return json.dumps([g for g in main.store.session.games.values() if g.get("store")], ensure_ascii=False)


@pytest.mark.parametrize("kind", KEPT)
def test_no_text_typed_in_the_app_reaches_any_answer_it_reads(kind):
    app = Reader(STORE_UA)
    r = app.post("/api/games", {"guest_id": "zs-host-0001", "name": "Léa", "type": kind, "terms": True, "plays": True})
    assert r.status_code == 200, r.text
    code = r.json()["code"]
    phones = [(app, "zs-host-0001")] + [(Reader(STORE_UA), f"zs-app-{i:04d}") for i in range(3)]
    play(code, phones, kind)
    if kind == "room":  # un jeu lancé dans la salle, joué à son tour
        app.post(f"/api/games/{code}", {**body("zs-host-0001", "launch", kind), "settings": {"type": "likely"}})
        child = main.room_child(main.store.session.games[code])
        assert child and child.get("store")
        play(child["code"], phones, "likely", rounds=2)
    texts = app_side_text(app) + "".join(app_side_text(r) for r, _ in phones[1:])
    assert SENT not in texts
    assert SENT not in store_state()
    assert SENT not in json.dumps(quiz.leaderboard(store=True))


@pytest.mark.parametrize("kind", KEPT)
def test_no_text_typed_on_the_web_reaches_the_app_once_it_entered_the_game(kind):
    web, app = Reader(WEB_UA), Reader(STORE_UA)
    r = web.post("/api/games", {"guest_id": "zw-host-0001", "name": "Léa", "type": kind, "plays": True})
    assert r.status_code == 200, r.text
    code = r.json()["code"]
    # Le web écrit d'abord (prénoms, réponses) ; l'app entre ensuite (code ou QR) : tout est déjà réécrit pour elle.
    early = [(web, "zw-host-0001")] + [(Reader(WEB_UA), f"zw-web-{i:04d}") for i in range(2)]
    for reader, gid in early[1:]:
        reader.post(f"/api/games/{code}", body(gid, "join", kind))
    assert app.get(f"/api/games/{code}", guest_id="zw-app-0001").status_code == 200
    app.post(f"/api/games/{code}", {**body("zw-app-0001", "join", kind), "name": "Léa"})
    play(code, early + [(app, "zw-app-0001")], kind)
    if kind == "room":
        web.post(f"/api/games/{code}", {**body("zw-host-0001", "launch", kind), "settings": {"type": "likely"}})
        child = main.room_child(main.store.session.games[code])
        assert child and child.get("store")
        play(child["code"], early + [(app, "zw-app-0001")], "likely", rounds=2)
    assert SENT not in app_side_text(app)
    assert SENT not in store_state()
    # Le web lit la même partie : rien de la sentinelle non plus (la partie est celle de l'app).
    assert SENT not in web.get(f"/api/games/{code}", guest_id="zw-host-0001").text


def test_control_a_web_only_game_shows_the_sentinel():
    """Témoin : sans l'app, le web montre un dilemme proposé (le test ci-dessus ne passe pas pour rien) ; dans une
    partie de l'app, le même envoi est refusé."""
    for ua, shown in ((WEB_UA, True), (STORE_UA, False)):
        r = Reader(ua)
        code = r.post("/api/games", {"guest_id": "zc-host-0001", "name": "Léa", "type": "debate", "plays": True,
                                     "terms": True}).json()["code"]
        r.post(f"/api/games/{code}", body("zc-bob-00001", "join", "debate"))
        r.post(f"/api/games/{code}", {**body("zc-bob-00001", "dbpropose", "debate"), "guess": f"{SENT} ou pas"})
        assert (SENT in r.get(f"/api/games/{code}", guest_id="zc-host-0001").text) is shown


def test_the_fantome_picks_one_of_the_proposed_words_in_a_game_of_the_app():
    app = Reader(STORE_UA)
    code = app.post("/api/games", {"guest_id": "zu-host-0001", "name": "Léa", "type": "undercover", "terms": True,
                                   "white": True}).json()["code"]
    for i, n in enumerate(("Tom", "Zoé", "Hugo", "Lina")):
        assert app.post(f"/api/games/{code}", {**body(f"zu-p{i}-00001", "join", "undercover"), "name": n}).status_code == 200
    g = main.store.session.games[code]
    games.start(g)
    white = next(p for p in g["players"] if p["role"] == "white")
    g["phase"] = "vote"
    games.eliminate(g, white["id"])
    choices = g["last"]["choices"]
    assert len(choices) == games.WHITE_CHOICES and g["words"]["civil"] in choices and len(set(choices)) == len(choices)
    assert not [w for w in choices if store_app.drinky(w)]
    view = app.get(f"/api/games/{code}", guest_id=white["id"]).json()
    assert view["last"]["choices"] == choices
    r = app.post(f"/api/games/{code}", {**body(white["id"], "guess", "undercover"), "guess": SENT})
    assert r.status_code == 409 and "proposés" in r.json()["detail"]
    r = app.post(f"/api/games/{code}", {**body(white["id"], "guess", "undercover"), "guess": str(choices.index(g["words"]["civil"]))})
    assert r.status_code == 200 and g["winner"] == "white"


def test_names_are_the_account_nickname_or_the_typed_name_and_joueur_n_only_if_refused(monkeypatch):
    """Décision de l'admin du 30.11 : un compte Party joue sous son surnom ; un invité garde le prénom tapé s'il passe le
    filtre de l'app ; refusé, il est refusé à l'entrée (400) ; un prénom du web refusé par l'app devient « Joueur N »."""
    app = Reader(STORE_UA)
    code = app.post("/api/games", {"guest_id": "acct-zn-host1", "name": "Bobo", "type": "likely", "terms": True}).json()["code"]
    g = main.store.session.games[code]
    assert g["host_name"] == "Bobo" and games.player(g, "acct-zn-host1")["name"] == "Bobo"  # surnom du compte
    assert app.post(f"/api/games/{code}", {**body("zn-lucie-0001", "join", "likely"), "name": "Lucie"}).status_code == 200
    assert games.player(g, "zn-lucie-0001")["name"] == "Lucie"  # prénom tapé, hors de l'ancienne liste : gardé
    r = app.post(f"/api/games/{code}", {**body("zn-bad-00001", "join", "likely"), "name": "Vodka"})
    assert r.status_code == 400 and not games.player(g, "zn-bad-00001")
    # « + Ajouter » : prénom tapé gardé, refusé sinon.
    assert app.post(f"/api/games/{code}", {**body("acct-zn-host1", "addguest", "likely"), "guess": "Kenny"}).status_code == 200
    assert app.post(f"/api/games/{code}", {**body("acct-zn-host1", "addguest", "likely"), "guess": "Vodka"}).status_code == 400
    assert [p["name"] for p in g["players"] if p.get("manual")] == ["Kenny"]
    # Prénom du web refusé par le filtre de l'app (boisson) : « Joueur N » dès que l'app lit la partie.
    web = Reader(WEB_UA)
    wcode = web.post("/api/games", {"guest_id": "zn-web-host1", "name": "Léa", "type": "likely", "plays": True}).json()["code"]
    assert web.post(f"/api/games/{wcode}", {**body("zn-web-bob01", "join", "likely"), "name": "Vodka"}).status_code == 200
    names = [p["name"] for p in app.get(f"/api/games/{wcode}", guest_id="zn-app-0001").json()["players"]]
    assert "Vodka" not in names and "Léa" in names and any(store_app.ALIAS_RE.fullmatch(n) for n in names), names


def test_the_quiz_ranking_of_the_app_names_only_the_reader_and_the_web_keeps_every_name(monkeypatch):
    """Contrôle Apple du 15.12 : le « Classement général » du Quiz montrait à toute l'app les prénoms tapés par d'autres
    joueurs, sans « Signaler ». Partie de l'app : chaque autre joueur est « Joueur N » (records compris), celui qui
    regarde garde son prénom ; une partie du web garde tous les prénoms."""
    stats = {"players": {k: {"name": n, "pts": p, "games": 1, "wins": 0, "ok": 1, "n": 2, "best_streak": 1,
                             "records": {"classic": p}}
                         for k, n, p in (("zq-other-001", "Marc", 300), ("zq-host-0001", "Léa", 200),
                                         ("zq-other-002", "Zoé", 100))}}
    monkeypatch.setattr(quiz, "_load_stats", lambda: stats)

    def ranking(reader, code, gid):
        board = reader.get(f"/api/games/{code}", guest_id=gid).json()["quiz"]["leaderboard"]
        return [r["name"] for r in board["top"]], board["records"]["classic"]["name"]

    app = Reader(STORE_UA)
    code = app.post("/api/games", {"guest_id": "zq-host-0001", "name": "Léa", "type": "quiz", "terms": True,
                                   "plays": True}).json()["code"]
    assert ranking(app, code, "zq-host-0001") == (["Joueur 1", "Léa", "Joueur 2"], "Joueur 1")
    assert ranking(app, code, "zq-app-00001") == (["Joueur 1", "Joueur 2", "Joueur 3"], "Joueur 1")
    web = Reader(WEB_UA)
    wcode = web.post("/api/games", {"guest_id": "zq-web-host1", "name": "Léa", "type": "quiz", "plays": True}).json()["code"]
    assert ranking(web, wcode, "zq-web-host1") == (["Marc", "Léa", "Zoé"], "Marc")
    # La même partie lue par l'app (avant son début) devient une partie de l'app : plus aucun prénom d'un autre.
    assert ranking(app, wcode, "zq-app-00001") == (["Joueur 1", "Joueur 2", "Joueur 3"], "Joueur 1")


def test_the_music_keeps_the_typed_name_in_the_app(admin):  # noqa: F811
    """Décision du 30.11 : la Musique (écran natif ou page de l'app) garde le prénom tapé, filtré comme avant."""
    for headers in ({"X-Party-Native": "ios", "User-Agent": "Party/216 CFNetwork"}, {"User-Agent": STORE_UA}):
        c = TestClient(main.app, headers=headers)
        assert c.post("/api/join", json={"pin": main.store.session.guest_pin}).status_code == 200
        assert c.post("/api/hello", json={"guest_id": "mq-app-0001", "guest_name": "Lucie"}).status_code == 200
        assert main.store.session.guests["mq-app-0001"]["name"] == "Lucie"


def test_a_party_account_shows_no_photo_nor_profile_in_the_games_of_the_app(monkeypatch):
    monkeypatch.setattr(main.accounts, "photo", lambda gid: "https://example.test/p.jpg")
    monkeypatch.setattr(main.accounts, "is_linked", lambda gid: True)
    app, web = Reader(STORE_UA), Reader(WEB_UA)
    code = app.post("/api/games", {"guest_id": "zp-host-0001", "name": "Léa", "type": "likely", "terms": True}).json()["code"]
    seen = app.get(f"/api/games/{code}", guest_id="zp-host-0001").json()["players"][0]
    assert "photo" not in seen and "account" not in seen
    assert web.get(f"/api/games/{code}", guest_id="zp-host-0001").json()["players"][0]["photo"]


# ── La page de l'app : aucun champ de texte libre dans les jeux ──
STATIC = Path(__file__).resolve().parents[1] / "app" / "static"
GAME_SCRIPTS = ("games.js", "quiz.js", "likely.js", "debate.js", "psy.js", "reflet.js", "president.js", "president-fx.js",
                "neon.js", "island.js", "heist.js", "brain/core.js", "brain/stats.js", "profile-card.js")
TEXT_FIELD = re.compile(r"<textarea\b[^>]*>|<input\b(?![^>]*\btype=\"(?:checkbox|radio|hidden|range|search)\")[^>]*>|(?<!\.)\bprompt\(", re.I)
# Champs gardés : codes à chiffres (jeu, soirée), recherche de titres (Musique), message privé à l'hôte, avis à l'équipe.
ALLOWED = ('id="gCode"', 'id="pinInput"', 'id="msgText"', 'id="fbText"', 'id="fbAiMoreText"', 'class="fb-edit-text"',
           "installEvent.prompt(")
# Prénoms tapés (décision du 30.11) : jeux, « + Ajouter », Musique, prénom changé en haut à droite.
NAME_FIELDS = ('id="gNameInput"', 'name="manualName"', 'id="nameInput"', 'prompt("Ton prénom :"')


def store_page() -> dict[str, str]:
    c = TestClient(main.app, headers={"User-Agent": STORE_UA})
    out = {"index.html": c.get("/").text}
    for name in GAME_SCRIPTS:
        r = c.get(f"/static-store/{name}")
        assert r.status_code == 200, name
        out[name] = r.text
    return out


def test_the_store_page_has_no_free_text_field_in_the_games_but_the_names():
    found = {name: [m.group(0)[:90] for m in TEXT_FIELD.finditer(text) if not any(a in text[m.start():m.end() + 30]
                                                                                    for a in ALLOWED + NAME_FIELDS)]
             for name, text in store_page().items()}
    assert {k: v for k, v in found.items() if v} == {}
    js = store_page()["games.js"]
    assert 'id="guessInput"' not in js  # Fantôme : des mots proposés ; Tu me connais ? : caché
    # Les fichiers du Masque ne sont plus servis à l'app ; le web garde tout.
    c = TestClient(main.app, headers={"User-Agent": STORE_UA})
    assert c.get("/static-store/masque.js").status_code == 404
    web = TestClient(main.app, headers={"User-Agent": WEB_UA})
    assert 'id="gNameInput" class="grow" type="text"' in web.get("/static/games.js").text


def test_the_18_plus_box_says_the_name_is_seen():
    """Contrôle Apple du 28.11 (2.3) : la case des 18 ans de l'app ne dit plus que « ce que tu écris » ou « tes réponses »
    sont lus (aucune réponse écrite n'est montrée aux autres) ; seul le prénom est vu."""
    js = store_page()["games.js"]
    assert "ce que tu écris" not in js and "tes réponses sont lus" not in js and "choisi dans la liste" not in js
    assert "Ton prénom est vu par les autres joueurs : coche la case pour jouer avec eux." in js
    assert "coche d'abord la case : ton prénom est vu par les autres joueurs." in js


def test_the_store_page_asks_a_typed_name_again():
    """Décision du 30.11 : plus de liste de prénoms ; le champ prénom (jeux, « + Ajouter », Musique) revient."""
    page = store_page()
    js, html = page["games.js"], page["index.html"]
    for text in (js, html):
        assert "data-name-pick" not in text and "pickGameName" not in text and "/api/games/names" not in text
    assert 'id="gNameInput" class="grow" type="text"' in js and 'name="manualName"' in js and "<select" not in js
    # Version 1.0 (16.12) : la page de l'app n'a plus la Musique (ni son champ prénom) ; les jeux dormants gardent le leur.
    assert 'id="nameInput"' not in html and "data-wguess" in js and "masque.js" not in html
    # Compte Party : le surnom du compte est le prénom des jeux, sans question (useIdentity, champ caché).
    assert "if (name) { guestName = name;" in html and 'party-store")) { guestName' not in html
    assert '$("gNameForm").classList.toggle("hidden", named);' in js


@pytest.mark.parametrize("kind", ["quiz", "beerpong", "neon"])
def test_a_web_game_ended_before_the_app_came_shows_neither_the_host_name_nor_a_hidden_game(monkeypatch, kind):
    """Contrôle Apple du 28.11 : le 404 « Partie terminée » d'une partie du web ne montre à l'app ni le prénom tapé de
    l'hôte ni le nom d'un jeu caché (lecture, action, route 3D, QR)."""
    monkeypatch.setattr(main, "_ended_games", {})
    web, app = Reader(WEB_UA), Reader(STORE_UA)
    r = web.post("/api/games", {"guest_id": "ze-host-0001", "name": SENT, "type": kind, "plays": True})
    assert r.status_code == 200, r.text
    code = r.json()["code"]
    web.post(f"/api/games/{code}", {**body("ze-host-0001", "end", kind), "name": SENT})
    assert code not in main.store.session.games
    title = games.GAMES[kind]
    reads = [app.get(f"/api/games/{code}", guest_id="ze-app-0001"),
             app.post(f"/api/games/{code}", body("ze-app-0001", "join", kind)),
             app.get(f"/qr/game/{code}.svg")]
    if kind == "neon":
        reads.append(app.post(f"/api/games/{code}/neon", {"guest_id": "ze-app-0001"}))
    for r in reads:
        assert r.status_code == 404, r.text
        ended = r.json()["detail"]["ended"]
        assert SENT not in r.text and "host" not in ended
        assert ended["game"] == ("" if kind in store_app.HIDDEN_GAMES else title)
    # Témoin : le web garde le prénom de l'hôte et le nom du jeu.
    w = web.get(f"/api/games/{code}", guest_id="ze-web-0001")
    assert w.status_code == 404 and SENT in w.text and title in w.text


def test_the_store_page_never_shows_the_host_name_of_an_ended_game():
    js = store_page()["games.js"]
    shown = js[js.index("function showGameEnded"):js.index("const gInflight")]
    assert "info.host" not in shown and "par l'hôte" in shown
