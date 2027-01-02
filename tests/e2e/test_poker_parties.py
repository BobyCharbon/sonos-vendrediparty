"""Poker : des parties entières en vrai navigateur (390 x 844). Chaque joueur a son propre contexte et touche les vrais
boutons : il s'assied en touchant une place, l'animateur choisit sa table dans « Choisis ta table » et la lance, puis
chacun joue à son tour d'après les boutons qu'il voit. Rien ne passe par l'API pour jouer.

Le serveur est lancé avec des donnes truquées à la demande (fichier DATA_DIR/rig/<code>-<n° de main>.json, lu par le
lanceur ci-dessous, qui remplace seulement le paquet mélangé d'une main ; le code de l'app n'est pas modifié) : les
abattages qui doivent montrer un full « deux brelans », un carré, une quinte flush royale ou la fin d'un tournoi sont
ainsi toujours les mêmes."""
import json
import os
import subprocess
import sys
import time

import httpx
import pytest

pytest.importorskip("playwright.sync_api")
from playwright.sync_api import expect  # noqa: E402

from helpers import ROOT, Phone, Server

LAUNCH = r'''
import json, os, random, sys
sys.path.insert(0, os.getcwd())
import app.poker as P

RIG = os.path.join(os.environ["DATA_DIR"], "rig")


class Rigged(random.Random):
    """Donne truquée : cartes de chacun (par nom) et tableau ; le reste du paquet reste mélangé."""
    def __init__(self, g, spec):
        super().__init__()
        self.g, self.spec = g, spec

    def shuffle(self, x):
        if len(x) != 52 or not all(isinstance(c, str) for c in x):
            return super().shuffle(x)
        s, g = self.g["poker"], self.g
        per = P.VARIANTS[s["variant"]][1]
        names = {p["id"]: p.get("name") for p in g["players"]}
        want = self.spec.get("players") or {}
        board = list(self.spec.get("board") or [])
        used = {c for v in want.values() for c in v} | set(board)
        rest = [c for c in x if c not in used]
        super().shuffle(rest)
        draw = []
        for r in range(per):
            for gid in s["dealt"]:
                w = want.get(names.get(gid)) or []
                draw.append(w[r] if r < len(w) else rest.pop())
        for n in (3, 1, 1):
            if s["burn"]:
                draw.append(rest.pop())
            for _ in range(n):
                draw.append(board.pop(0) if board else rest.pop())
        x[:] = rest + list(reversed(draw))


_orig = P._new_hand


def _new_hand(g, rng=None):
    path = os.path.join(RIG, f"{g.get('code', '')}-{g['poker']['hand_no'] + 1}.json")
    if os.path.exists(path):
        rng = Rigged(g, json.load(open(path)))
    return _orig(g, rng)


P._new_hand = _new_hand
import uvicorn
uvicorn.run("app.main:app", host="127.0.0.1", port=int(sys.argv[1]), log_level="warning")
'''


class RigServer(Server):
    def _launch(self):
        self._env["GUEST_GAMES_BEFORE_ACCOUNT"] = "1000"
        self.proc = subprocess.Popen([sys.executable, "-c", LAUNCH, str(self.port)], cwd=ROOT, env=self._env,
                                     stdout=self.log, stderr=subprocess.STDOUT)
        for _ in range(600):
            try:
                if httpx.get(self.url + "/", timeout=1).status_code == 200:
                    return
            except httpx.HTTPError:
                time.sleep(0.1)
        raise RuntimeError("Le serveur de test n'a pas démarré")

    def rig(self, code, hand_no, players, board):
        d = os.path.join(self.data, "rig")
        os.makedirs(d, exist_ok=True)
        tmp = os.path.join(d, f".{code}-{hand_no}")
        with open(tmp, "w") as f:
            json.dump({"players": players, "board": board}, f)
        os.replace(tmp, os.path.join(d, f"{code}-{hand_no}.json"))


@pytest.fixture(scope="module")
def server():
    s = RigServer()
    yield s
    s.stop()


@pytest.fixture(scope="module")
def flat(browser_type, browser_type_launch_args):
    """Navigateur sans WebGL : repli 2D, les cartes qui volent sont dans le DOM (le rythme du flop se mesure)."""
    b = browser_type.launch(**{**browser_type_launch_args, "args": ["--disable-webgl", "--disable-3d-apis"]})
    yield b
    b.close()


QUIET = "".join(f'localStorage.setItem("{k}", "1");' for k in ("vp-poker-tuto", "vp-poker-tuto-omaha", "vp-poker-tuto-pine",
                                                               "vp-poker-tuto-fl", "vp-poker-tuto-host", "vp-poker-table-tip"))
# Ce que l'écran montre, horodaté : cartes du tableau (posées, et retournées dans le repli 2D), effets du verdict,
# plaques, lampe, phrase du pot, mes cartes.
AUDIT = r"""(() => {
  const A = window.__pkA = []; const L = {}; const FX = ['pk-up', 'pk-wave', 'pk-glow', 'pk-sheen', 'pk-gold']; const fly = new Set();
  const push = (k, d) => A.push({ k, t: Date.now(), ...d });
  function scan() {
    const r = document.querySelector('.pk-root'); if (!r) return;
    document.querySelectorAll('.pk-fly:not([hidden]) [data-card]').forEach((c) => { if (!fly.has(c.dataset.card)) { fly.add(c.dataset.card); push('fly', { id: c.dataset.card }); } });
    const hole = [...r.querySelectorAll('.pk-hole [data-card]')].map((c) => c.dataset.card).join(); if (hole !== L.hole) { L.hole = hole; push('hole', { v: hole }); if (!hole) fly.clear(); }
    const fx = [...r.querySelectorAll('[data-card]')].map((c) => FX.filter((x) => c.classList.contains(x)).join('+')).filter(Boolean).join(' ');
    if (fx !== L.fx) { L.fx = fx; push('fx', { v: fx }); }
    const sd = !!r.querySelector('.pk-board.pk-sd'); if (sd !== L.sd) { L.sd = sd; push('sd', { on: sd }); }
    const pl = r.querySelector('.pk-plaque.pk-on'); const p = pl ? [pl.querySelector('b')?.textContent || '', pl.querySelector('small')?.textContent || '', pl.classList.contains('pk-gold')] : null;
    if (JSON.stringify(p) !== L.pl) { L.pl = JSON.stringify(p); if (p) push('plaque', { v: p }); }
    const lamp = !!r.querySelector('.pk-lamp.pk-on'); if (lamp !== L.lamp) { L.lamp = lamp; push('lamp', { on: lamp }); }
    const victory = r.querySelector('canvas[data-victory]');
    if (victory && victory !== L.victory) { L.victory = victory; push('victory', { cat: +victory.dataset.victory }); }
    const royal = !!r.querySelector('.pk-royal.pk-on'); if (royal !== L.royal) { L.royal = royal; push('royal', { on: royal }); }
    const toast = r.dataset.award || ''; if (toast !== L.toast) { L.toast = toast; if (toast) push('toast', { v: toast }); }
    const line = r.querySelector('.pk-line')?.textContent || ''; if (line !== L.line) { L.line = line; push('line', { v: line }); }
    const n = r.querySelectorAll('.pk-board [data-card]').length; if (n !== L.n) { L.n = n; push('board', { n }); }
  }
  const go = () => { new MutationObserver(scan).observe(document.documentElement, { subtree: true, childList: true, attributes: true, characterData: true }); setInterval(scan, 100); };
  document.documentElement ? go() : document.addEventListener('DOMContentLoaded', go);
})();"""


def player(browser, server, name, quiet=True):
    p = Phone(browser, server, name)
    if quiet:
        p.ctx.add_init_script(QUIET)
    p.ctx.add_init_script(AUDIT)
    p.bad = []
    p.page.on("response", lambda r: "/api/games" in r.url and r.status >= 500 and p.bad.append(f"{r.status} {r.url}"))
    return p


def view(server, code, p):
    return httpx.get(f"{server.url}/api/games/{code}", params={"guest_id": p.gid}, timeout=10).json()


def poker(server, code, p):
    return view(server, code, p).get("poker") or {}


def tap(p, sel, done, timeout=8.0):
    """Touche un bouton visible jusqu'à ce que done() (le début d'un tour arme les boutons 350 ms)."""
    end = time.monotonic() + timeout
    while time.monotonic() < end:
        el = p.page.locator(sel).locator("visible=true").first
        try:
            if el.count() and el.is_enabled():
                el.click(timeout=2000)
        except Exception:
            pass
        for _ in range(5):
            time.sleep(0.1)
            if done():
                return
    raise AssertionError(f"{p.name} : le toucher de {sel} n'a pas été pris")


class Game:
    """Une table : l'animateur (players[0]) et les joueurs, chacun dans son navigateur."""

    def __init__(self, server, players):
        self.server, self.players, self.host = server, players, players[0]
        r = httpx.post(f"{server.url}/api/games", json={"type": "poker", "guest_id": self.host.gid, "name": self.host.name}, timeout=10)
        assert r.status_code == 200, r.text
        self.code = r.json()["code"]
        self.sent = []
        self.host.page.on("request", lambda q: q.method == "POST" and '"pkset"' in (q.post_data or "") and self.sent.append(q.post_data))
        for p in players:
            p.join(self.code)
        self.seat = {}

    def p(self, who):
        return poker(self.server, self.code, who)

    def sit_all(self, who=None):
        for p in who or self.players:
            p.page.wait_for_timeout(1200)  # la page relit la partie chaque seconde : la place prise juste avant est à jour
            seated = lambda: self.p(p).get("me", {}).get("seat") is not None  # noqa: E731
            sheet = p.page.locator('.pk-sheet:not([hidden]) [data-go="sit"]')
            tap(p, '.pk-seat [data-pk="sit"]:not([disabled])', lambda: seated() or sheet.count() > 0)
            if not seated():  # animateur qui peut ajouter un bot : feuille « M'asseoir ici » / « Asseoir un bot ici »
                tap(p, '.pk-sheet:not([hidden]) [data-go="sit"]', seated)

    def choose(self, card):
        page = self.host.page
        if not page.locator(".pk-pc").locator("visible=true").count():
            tap(self.host, '.pk-actions [data-pk="tables"]', lambda: page.locator(".pk-pc").locator("visible=true").count() > 0)
        page.locator(f'.pk-pc[data-id="{card}"]').click()
        expect(page.locator(f'.pk-pc[data-id="{card}"]')).to_have_attribute("aria-checked", "true", timeout=6000)

    def launch(self):
        page = self.host.page
        if page.locator(".pk-sheet:not([hidden]) .pk-sheet-x").count():
            page.locator(".pk-sheet:not([hidden]) .pk-sheet-x").first.click()
        tap(self.host, '.pk-actions [data-pk="start"]', lambda: view(self.server, self.code, self.host).get("phase") == "play")
        self.seats()

    def seats(self):
        self.seat = {}
        for p in self.players:
            s = self.p(p).get("me", {}).get("seat")
            if s is not None:
                self.seat[s] = p

    def act(self, p, policy):
        """Le joueur dont c'est le tour lit SES boutons, attend un temps de réaction humain, puis touche."""
        v0 = self.p(p)
        tok = v0["token"]
        moved = lambda: (lambda q: q["token"] != tok or not q["me"].get("my_turn"))(self.p(p))
        end = time.monotonic() + 12
        while time.monotonic() < end:
            names = p.page.evaluate("""() => [...document.querySelectorAll('.pk-actions [data-pk]')].filter((b) => b.offsetParent && !b.disabled).map((b) => b.dataset.pk)""")
            if {"fold", "check", "call", "raise", "allinraise", "flraise"} & set(names):
                break
            if moved():
                return
            time.sleep(0.2)
        else:
            raise AssertionError(f"{p.name} : son tour, mais aucun bouton d'action pendant 12 s")
        time.sleep(0.5)
        kind = policy(set(names))
        confirm = lambda: p.page.locator(".pk-actions .pk-confirm").locator("visible=true").count() > 0
        if kind == "shove":
            tap(p, '.pk-actions [data-pk="raise"]', lambda: p.page.locator('.pk-actions [data-pk="send"]').count() > 0 or moved())
            time.sleep(0.5)  # le réglage de la relance s'arme 350 ms : un toucher plus tôt serait ignoré
            tp = p.page.locator('.pk-actions [data-pk="preset"]', has_text="Tapis").locator("visible=true")
            if tp.count():
                tp.first.click()
            tap(p, '.pk-actions [data-pk="send"]', lambda: moved() or confirm())
        else:
            tap(p, f'.pk-actions [data-pk="{kind}"]', lambda: moved() or confirm())
        if not moved() and confirm():
            tap(p, ".pk-actions .pk-confirm", moved)
        assert moved(), (p.name, kind)

    def discard(self):
        for p in self.players:
            me = self.p(p).get("me") or {}
            d = me.get("discard")
            if d and not d.get("done") and len(me.get("hole") or []) == 3:
                cards = p.page.locator(".pk-hole .pk-pick")
                expect(cards).to_have_count(3, timeout=8000)
                cards.first.click()
                tap(p, '.pk-actions [data-pk="discard"]', lambda: (self.p(p)["me"].get("discard") or {}).get("done") or len(self.p(p)["me"].get("hole") or []) == 2)

    def play(self, policy, done, timeout=120):
        """Chacun joue à son tour jusqu'à done(vue de l'animateur)."""
        end = time.monotonic() + timeout
        hand = None
        while time.monotonic() < end:
            v = view(self.server, self.code, self.host)
            pk = v.get("poker") or {}
            if done(v):
                return v
            if pk.get("hand_no") != hand:
                hand = pk.get("hand_no")
                self.seats()
            if pk.get("street") == "discard":
                self.discard()
            p = self.seat.get(pk.get("to_act"))
            if p is not None and self.p(p)["me"].get("my_turn"):
                self.act(p, policy)
                continue
            time.sleep(0.25)
        raise AssertionError(f"état attendu non atteint (main {hand}, {pk.get('street')})")

    def events(self, p):
        return p.page.evaluate("window.__pkA || []")


def deal_times(ev):
    """Heures où mes cartes changent (une nouvelle main arrive à l'écran)."""
    out, last = [], ""
    for e in ev:
        if e["k"] == "hole" and e["v"] and e["v"] != last:
            if not set(e["v"].split(",")) & set(last.split(",")):  # Pineapple : la carte jetée n'est pas une nouvelle main
                out.append(e["t"])
            last = e["v"]
    return out


def calm(names):
    return "check" if "check" in names else "call"


def shove(names):
    return "allinraise" if "allinraise" in names else "shove" if "raise" in names else calm(names)


def hand_over(n):
    return lambda v: (v.get("poker") or {}).get("hand_no", 0) >= n and (v["poker"].get("street") == "between" or v["poker"]["hand_no"] > n)


def layout_problems(page):
    """Rien ne défile, aucun bouton d'action sous 44 px, aucun libellé d'action coupé."""
    return page.evaluate("""() => {
      const doc = document.scrollingElement, out = [];
      if (doc.scrollHeight - doc.clientHeight > 1) out.push('la page défile');
      document.querySelectorAll('.pk-actions button').forEach((b) => { if (!b.offsetParent) return; const r = b.getBoundingClientRect();
        if (r.height < 43.5 || r.width < 43.5) out.push('petit : ' + b.textContent.trim());
        if (b.scrollWidth > b.clientWidth + 1) out.push('coupé : ' + b.textContent.trim()); });
      const root = document.querySelector('.pk-root').getBoundingClientRect();
      if (root.right > innerWidth + 1 || root.bottom > innerHeight + 1) out.push('la table dépasse');
      return out; }""")


def clean(players, server):
    errors = [e for p in players for e in p.errors + p.bad]
    assert not errors, errors
    assert not server.errors()


# ── Chaque préréglage : l'animateur le choisit, tout le monde joue une main entière à 390 px ──────────────────────
PRESETS = {
    "decouverte": {"format": "libre", "variant": "nlhe", "structure": "nl", "think": 0, "help": "all", "open_showdown": True},
    "classique": {"format": "libre", "variant": "nlhe", "structure": "nl", "think": 30, "help": "name", "open_showdown": False},
    "fl": {"format": "libre", "variant": "nlhe", "structure": "fl", "think": 0, "help": "all", "open_showdown": True},
    "tournoi": {"format": "tournoi", "variant": "nlhe", "structure": "nl", "start_stack": 1500, "think": 45, "help": "name"},
    "eclair": {"format": "eclair", "variant": "nlhe", "start_stack": 500, "speed": "fast", "rebuy_max": 0, "think": 30},
    "sprint": {"format": "sprint", "variant": "nlhe", "start_stack": 500, "rebuy_max": 0, "think": 15, "bank": 15, "size": 3},
    "omaha": {"format": "libre", "variant": "plo", "structure": "pl", "help": "all", "open_showdown": True},
    "pine": {"format": "libre", "variant": "pine", "discard_at": "flop", "help": "all", "open_showdown": True},
}
SUMMARY = {"decouverte": "Hold'em · 5/10 · Partie libre", "classique": "Hold'em · 5/10 · Partie libre", "fl": "Hold'em · Limite fixe · 5/10",
           "tournoi": "Hold'em · Tournoi · départ 10/20", "eclair": "Hold'em · Éclair · départ 10/20", "sprint": "Hold'em · Sprint à 3 · départ 10/20", "omaha": "Omaha · 5/10 · Partie libre",
           "pine": "Crazy Pineapple · 5/10 · Partie libre"}


@pytest.mark.parametrize("card", list(PRESETS))
def test_each_preset_is_chosen_by_its_card_and_plays_a_whole_hand(gpu_browser, flat, server, card):
    players = [player(gpu_browser, server, "Lea"), player(flat, server, "Hugo"), player(flat, server, "Ines")]
    try:
        g = Game(server, players)
        g.sit_all()
        g.choose(card)
        assert len(g.sent) == 1, g.sent  # une carte = un seul pkset
        table = g.p(g.host)["table"]
        assert {k: table[k] for k in PRESETS[card]} == PRESETS[card], table
        expect(g.host.page.locator(".pk-actions .pk-sum")).to_contain_text(SUMMARY[card])
        g.launch()
        hole = {"omaha": 4, "pine": 3}.get(card, 2)
        expect(g.host.page.locator(".pk-hole [data-card]")).to_have_count(hole, timeout=10000)
        checked = set()

        def done(v):
            pk = v["poker"]
            for s, p in g.seat.items():  # à mon tour : rien ne défile, rien n'est coupé
                if s == pk.get("to_act") and (pk["hand_no"], pk["street"], s) not in checked and p.page.locator('.pk-actions [data-pk="fold"]').count():
                    checked.add((pk["hand_no"], pk["street"], s))
                    probs = layout_problems(p.page)
                    assert not probs, (card, p.name, probs)
                    if card == "fl":  # limite fixe : une seule taille (« Miser 10 », « Relancer à 20 »), aucun raccourci de mise
                        assert not p.page.locator('.pk-actions [data-pk="preset"]').locator("visible=true").count()
                        assert not p.page.locator('.pk-actions [data-pk="raise"]:not([disabled])').count()
            return hand_over(1)(v)
        v = g.play(calm, done)
        r = v["poker"]["results"]
        assert r and r["hand_no"] == 1 and r["pots"], r
        clean(players, server)
    finally:
        for p in players:
            p.close()


# ── L'effet du verdict suit la main gagnante (donnes truquées) ─────────────────────────────────────────────────────
HANDS = [  # (nom, catégorie, cartes, tableau, effets attendus, plaque, moment)
    ("full deux brelans", 6, {"Lea": ["7S", "7H"], "Hugo": ["AD", "QC"]}, ["7D", "KC", "KH", "KS", "2D"],
     {"pk-up"}, ["Full aux Rois par les 7", "deux brelans !", True], None),
    ("carré contre full", 7, {"Lea": ["QS", "QD"], "Hugo": ["8S", "8C"]}, ["QH", "QC", "5S", "8D", "3H"],
     {"pk-up"}, ["Carré de Dames", "", True], {"Full contre carré", "Carré contre full"}),  # dans l'ordre où les mains sont montrées
    ("royale", 9, {"Lea": ["AH", "KH"], "Hugo": ["4D", "9C"]}, ["QH", "JH", "10H", "4C", "4S"],
     {"pk-wave", "pk-sheen"}, ["Quinte flush royale", "", True], None),
    ("brelan contre brelan", 3, {"Lea": ["JS", "JD"], "Hugo": ["6C", "6D"]}, ["JC", "6H", "2S", "9D", "KC"],
     {"pk-up", "pk-glow"}, None, {"Brelan contre brelan"}),
]


def test_the_winning_hand_effect_follows_its_category_and_the_cards_take_their_time(gpu_browser, flat, server):
    lea, hugo = player(gpu_browser, server, "Lea"), player(flat, server, "Hugo")
    try:
        g = Game(server, [lea, hugo])
        for k, (_, _, who, board, *_rest) in enumerate(HANDS, 1):
            server.rig(g.code, k, who, board)
        g.sit_all()
        g.choose("decouverte")
        g.launch()
        g.play(calm, hand_over(len(HANDS)), timeout=60 * len(HANDS))
        lea.page.wait_for_timeout(5000)  # le dernier verdict et son pot se jouent à l'écran
        for p in (lea, hugo):
            ev = g.events(p)
            deals = deal_times(ev)
            assert len(deals) >= len(HANDS), (p.name, len(deals))
            for k, (name, cat, _, board, fx, plaque, moment) in enumerate(HANDS):
                t0, t1 = deals[k], deals[k + 1] if k + 1 < len(deals) else 1e15
                e = [x for x in ev if t0 <= x["t"] < t1]
                seen = set(c for x in e if x["k"] == "fx" for part in x["v"].split() for c in part.split("+"))
                assert seen == fx, (p.name, name, seen)
                plaques = [x["v"] for x in e if x["k"] == "plaque"]
                if plaque:
                    assert plaque in plaques, (p.name, name, plaques)
                else:
                    assert not any(x[2] for x in plaques), (p.name, name, plaques)  # aucune plaque dorée sous le full
                if moment:  # annonce des deux mains, avant le verdict et sa plaque dorée
                    i = next((j for j, x in enumerate(plaques) if x[0] in moment and not x[2]), None)
                    assert i is not None and i < (plaques.index(plaque) if plaque else 99), (name, plaques)
                assert any(x["k"] == "lamp" and x["on"] for x in e) == (cat >= 7), (p.name, name)
                assert [x["cat"] for x in e if x["k"] == "victory"] == [cat], (p.name, name)
                assert any(x["k"] == "royal" and x["on"] for x in e) == (cat == 9), (p.name, name)
                sd = next(x["t"] for x in e if x["k"] == "sd" and x["on"])
                pot = next(x["t"] for x in e if x["k"] == "toast" and "ramass" in x["v"])
                assert sd < pot, (name, "le verdict vient avant le pot")
                if t1 < 1e15:
                    assert t1 - pot >= 3500, (name, "la phrase du pot reste lisible avant la donne suivante", t1 - pot)
                if p is hugo:  # repli 2D : les 3 cartes du flop se retournent une à une
                    fly = {x["id"]: x["t"] for x in e if x["k"] == "fly"}
                    ts = [fly.get(c) for c in board[:3]]
                    assert None not in ts and all(b - a >= 150 for a, b in zip(ts, ts[1:])), (name, ts)
        clean([lea, hugo], server)
    finally:
        lea.close()
        hugo.close()


# ── Un tournoi à 5, jusqu'au vainqueur ─────────────────────────────────────────────────────────────────────────────
def test_a_tournament_of_five_plays_to_the_winner_and_the_ranking_waits_for_the_river(gpu_browser, flat, server):
    names = ["Lea", "Hugo", "Ines", "Noah", "Jade"]
    players = [player(gpu_browser, server, names[0])] + [player(flat, server, n) for n in names[1:]]
    try:
        g = Game(server, players)
        # Main 1 : tout le monde à tapis, Lea a la quinte flush royale (départs égaux : les 4 autres sortent 2es ex aequo).
        server.rig(g.code, 1, {"Lea": ["AH", "KH"], "Hugo": ["AS", "AD"], "Ines": ["KS", "KD"], "Noah": ["QS", "QD"], "Jade": ["JS", "JD"]},
                   ["QH", "JH", "10H", "2C", "3D"])
        g.sit_all()
        g.choose("tournoi")
        g.launch()
        v = g.play(shove, lambda v: v.get("phase") == "end", timeout=90)
        rank = v["poker"]["ranking"]
        assert rank[0]["name"] == "Lea", rank
        page = g.host.page
        expect(page.locator(".pk-sheet .pk-ranks")).to_be_visible(timeout=30000)
        ev = g.events(g.host)
        b5 = next(x["t"] for x in ev if x["k"] == "board" and x["n"] == 5)
        pot = next(x["t"] for x in ev if x["k"] == "toast" and "ramass" in x["v"])
        lines = [x["v"] for x in ev if x["k"] == "line"]
        assert any("sortent 2es ex aequo" in x for x in lines), lines
        opened = page.evaluate("Date.now()")
        assert b5 < pot < opened, (b5, pot, opened)
        clean(players, server)
    finally:
        for p in players:
            p.close()


# ── Une table à 9 : chacun s'assied en touchant une place et joue une main ──────────────────────────────────────────
def test_a_table_of_nine_sits_by_touch_and_plays_a_hand(gpu_browser, flat, server):
    names = ["Lea", "Hugo", "Ines", "Noah", "Jade", "Louis", "Chloe", "Adam", "Zoe"]
    players = [player(gpu_browser, server, names[0])] + [player(flat, server, n) for n in names[1:]]
    try:
        g = Game(server, players)
        g.choose("decouverte")
        page = g.host.page
        page.locator(".pk-perso").click()
        plus = page.locator('.pk-sheet [data-k="size"][aria-label="Une place de plus"]')
        for _ in range(4):
            if g.p(g.host)["table"]["size"] >= 9:
                break
            plus.click()
            page.wait_for_timeout(500)
        assert g.p(g.host)["table"]["size"] == 9
        expect(plus).to_be_disabled()
        page.keyboard.press("Escape")
        # La place 0 (en bas de la table) n'est pas dessinée chez un spectateur : l'animateur s'assied, puis y change de
        # place (une fois assis, il la voit), pour que les 8 autres trouvent chacun une place libre à toucher.
        g.sit_all(g.players[:1])
        # Animateur assis : la place vide ouvre la feuille « Changer de place » / « Asseoir un bot ici » (bots, 02.01.2027).
        tap(g.host, '.pk-seat [data-pk="sit"][data-seat="0"]', lambda: g.host.page.locator('.pk-sheet [data-go="move"]').count() > 0)
        tap(g.host, '.pk-sheet [data-go="move"]', lambda: g.p(g.host)["me"].get("seat") == 0)
        g.sit_all(g.players[1:])
        g.launch()
        assert len(g.seat) == 9
        checked = set()

        def done(v):
            pk = v["poker"]
            p = g.seat.get(pk.get("to_act"))
            if p and p.name not in checked and p.page.locator('.pk-actions [data-pk="fold"]').count():
                checked.add(p.name)
                probs = layout_problems(p.page)
                assert not probs, (p.name, probs)
            return hand_over(1)(v)
        g.play(calm, done, timeout=240)
        clean(players, server)
    finally:
        for p in players:
            p.close()


# ── Une partie libre jusqu'au bout : ☰ › Dernier tour, puis le classement ──────────────────────────────────────────
def test_a_free_game_ends_with_the_last_round_and_the_ranking(gpu_browser, flat, server):
    players = [player(gpu_browser, server, "Lea"), player(flat, server, "Hugo"), player(flat, server, "Ines")]
    try:
        g = Game(server, players)
        g.sit_all()
        g.choose("classique")
        g.launch()
        g.play(calm, hand_over(1))
        page = g.host.page
        page.locator('[data-gdrawer="open"]').locator("visible=true").first.click()
        page.locator('#gDrawer [data-pk="last"]').click()
        expect(page.locator("#gDrawer.open")).to_have_count(0, timeout=3000)
        assert g.p(g.host)["table"]["last_round"]
        g.play(calm, lambda v: v.get("phase") == "end", timeout=240)
        expect(page.locator(".pk-sheet .pk-ranks")).to_be_visible(timeout=30000)
        nets = [r.get("net", 0) for r in g.p(g.host)["ranking"]]
        assert sum(nets) == 0, nets  # jetons fictifs : ce que l'un ramasse, un autre l'a laissé
        clean(players, server)
    finally:
        for p in players:
            p.close()


# ── Le tableau fait la main des deux : « · à tous » une seule fois, aucun duel annoncé, pas de bouton qui ment ─────────
def test_a_board_straight_for_both_says_for_everyone_once_and_the_next_hand_comes_by_itself(gpu_browser, flat, server):
    lea, hugo = player(gpu_browser, server, "Lea"), player(flat, server, "Hugo")
    try:
        g = Game(server, [lea, hugo])
        server.rig(g.code, 1, {"Lea": ["2C", "3D"], "Hugo": ["2D", "3H"]}, ["5S", "6H", "7D", "8C", "9S"])
        g.sit_all()
        g.choose("decouverte")
        g.launch()
        g.play(calm, hand_over(1), timeout=60)
        made, nxt, later = set(), 0, 0
        split_seen = False
        end = time.monotonic() + 25
        while time.monotonic() < end and g.p(lea).get("hand_no") == 1:
            for p in (lea, hugo):
                made.add(p.page.evaluate("() => document.querySelector('.pk-made')?.firstElementChild?.textContent || ''"))
            row = lea.page.evaluate("() => [...document.querySelectorAll('.pk-actions [data-pk=\"next\"]')].filter((b) => b.offsetParent).length")
            nxt += row
            if lea.page.get_by_text("Prochaine main dans").locator("visible=true").count():
                later += 1
                split_seen |= lea.page.evaluate("""() => {
                  const banner = document.querySelector('.pk-banner.pk-result')?.textContent || '';
                  return ['Pot partagé', 'Hugo', 'Toi'].every(t => banner.includes(t)) &&
                    document.querySelectorAll('.pk-win').length === 2 &&
                    document.querySelectorAll('.pk-share b').length === 2;
                }""")
            time.sleep(0.25)
        assert g.p(lea).get("hand_no") == 2, "la main suivante part toute seule"
        assert any("à tous" in m for m in made), made
        assert all(m.count("à tous") <= 1 for m in made), made
        assert nxt == 0, "« Donne suivante » montrée après un abattage (le serveur la refuserait)"
        assert split_seen, "Les deux gagnants et leurs parts restent visibles pendant le décompte"
        assert later, "« Prochaine main dans N s » jamais affiché"
        plaques = [x["v"][0] for p in (lea, hugo) for x in g.events(p) if x["k"] == "plaque"]
        assert not any("contre" in x for x in plaques), plaques
        clean([lea, hugo], server)
    finally:
        lea.close()
        hugo.close()
