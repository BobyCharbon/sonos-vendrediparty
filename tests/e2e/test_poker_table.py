"""Poker « Cascade » : la vraie page sur le vrai moteur. Un téléphone (navigateur) touche les boutons, les autres places
sont des robots qui jouent par l'API (jeton de table lu dans leur propre vue, comme un téléphone)."""
import time

import httpx
import pytest

pytest.importorskip("playwright.sync_api")
from playwright.sync_api import expect  # noqa: E402

from helpers import Phone, Server

SIZES = [(375, 667), (390, 844), (670, 950)]
CHIPS = 1000


@pytest.fixture(scope="module")
def server():
    s = Server()
    yield s
    s.stop()


class Table:
    """Partie créée par le téléphone (animateur), robots aux places 1…n-1."""

    def __init__(self, server, phone, n, size=None):
        self.server, self.phone = server, phone
        self.code = self.post_create()
        self.size = size or (5 if n <= 5 else 7 if n <= 7 else 9)
        assert self.api(phone.gid, "pkset", settings={"size": self.size}).status_code == 200
        self.bots = {}
        for i in range(1, n):
            gid = f"bot-{i:02d}-{self.code}-0000"
            self.api(gid, "join", name=f"Robot{i}")
            self.bots[i] = gid
        assert self.api(phone.gid, "pksit", amount=0).status_code == 200
        for i, gid in self.bots.items():
            assert self.api(gid, "pksit", amount=i).status_code == 200

    def post_create(self):
        r = httpx.post(f"{self.server.url}/api/games", json={"type": "poker", "guest_id": self.phone.gid, "name": self.phone.name}, timeout=10)
        assert r.status_code == 200, r.text
        return r.json()["code"]

    def api(self, gid, action, **kw):
        return httpx.post(f"{self.server.url}/api/games/{self.code}", json={"guest_id": gid, "action": action, **kw}, timeout=10)

    def view(self, gid=None):
        return httpx.get(f"{self.server.url}/api/games/{self.code}", params={"guest_id": gid or self.phone.gid}, timeout=10).json()

    def start(self):
        assert self.api(self.phone.gid, "start").status_code == 200
        self.phone.join(self.code)
        self.phone.page.evaluate(WATCH)
        expect(self.phone.page.locator(".pk-actions")).to_be_visible(timeout=10000)

    def bots_until(self, done, policy=None, timeout=25.0):
        """Fait jouer les robots (suivre / parole par défaut) jusqu'à done(vue du téléphone)."""
        end = time.monotonic() + timeout
        while time.monotonic() < end:
            v = self.view()
            if done(v):
                return v
            p = v["poker"]
            gid = self.bots.get(p.get("to_act"))
            if gid:
                bv = self.view(gid)["poker"]
                if bv.get("to_act") == bv["me"].get("seat"):
                    kind, amount = (policy or self.calm)(bv)
                    self.api(gid, kind, guess=bv["token"], **({"amount": amount} if amount else {}))
                    continue
            time.sleep(0.25)
        raise AssertionError(f"état attendu non atteint (street={self.view()['poker'].get('street')})")

    @staticmethod
    def calm(bv):
        return ("pkcall", 0) if bv["me"].get("to_call") else ("pkcheck", 0)

    def chips(self):
        p = self.view()["poker"]
        return sum(s.get("stack") or 0 for s in p["seats"]) + sum(s.get("bet") or 0 for s in p["seats"]) + p.get("pot_total", 0)


def my_turn(v):
    return v["poker"]["me"].get("my_turn")


def tap(phone, sel, until, timeout=8.0):
    """Touche un bouton de la zone d'actions jusqu'à ce que le serveur l'ait pris (armement de 350 ms au début du tour)."""
    end = time.monotonic() + timeout
    while time.monotonic() < end:
        el = phone.page.locator(sel).locator("visible=true").first
        if el.count() and el.is_enabled():
            el.click()
        for _ in range(4):
            time.sleep(0.15)
            if until():
                return
    raise AssertionError(f"le toucher de {sel} n'a pas été pris")


WATCH = """() => { window.__pkSaid = []; new MutationObserver(() => {
  const t = document.querySelector('#game')?.innerText || ''; const m = t.match(/[^\\n]*(ramasses?|gagne avec|partagez|partagent)[^\\n]*/);
  if (m && !window.__pkSaid.includes(m[0])) window.__pkSaid.push(m[0]); }).observe(document.body, { subtree: true, childList: true, characterData: true }); }"""


def winner_said(page, timeout=20.0):
    """La phrase du gagnant (« Léa ramasse 640 », « … gagne avec … ») est passée à l'écran, même brièvement."""
    end = time.monotonic() + timeout
    while time.monotonic() < end:
        said = page.evaluate("window.__pkSaid || []")
        if said:
            return said
        time.sleep(0.2)
    raise AssertionError("la phrase du gagnant n'est jamais apparue")


def no_scroll(page):
    return page.evaluate("""() => {
      const els = [document.scrollingElement, document.querySelector('#gamePlay')].filter(Boolean);
      const over = els.map((e) => e.scrollHeight - e.clientHeight);
      const cut = [...document.querySelectorAll('.pk-actions .pk-b, .pk-actions .pk-b *')].filter((b) => b.offsetParent && b.scrollWidth > b.clientWidth + 1)
        .map((b) => b.textContent.trim());
      const small = [...document.querySelectorAll('.pk-actions button')].filter((b) => b.offsetParent)
        .map((b) => b.getBoundingClientRect()).filter((r) => r.height < 43.5 || r.width < 43.5).length;
      return { over, cut, small };
    }""")


# Didacticiel et « Choisis ta table » : vus une fois par appareil. Les tests d'une partie les marquent comme vus (sinon la
# feuille couvre la table) ; seuls les tests du didacticiel et des réglages les laissent s'ouvrir.
QUIET = "".join(f'localStorage.setItem("{k}", "1");' for k in ("vp-poker-tuto", "vp-poker-tuto-omaha", "vp-poker-tuto-pine",
                                                               "vp-poker-tuto-fl", "vp-poker-tuto-host", "vp-poker-table-tip"))


def quiet(p):
    p.ctx.add_init_script(QUIET)
    return p


@pytest.fixture
def phone(gpu_browser, server):
    p = quiet(Phone(gpu_browser, server, "Lea"))
    yield p
    p.close()


@pytest.mark.parametrize("n", [5, 7, 9])
def test_nothing_scrolls_at_my_turn_on_three_sizes(phone, server, n):
    t = Table(server, phone, n)
    t.start()
    t.bots_until(my_turn)
    page = phone.page
    expect(page.locator('.pk-actions [data-pk="fold"]')).to_be_visible(timeout=8000)
    assert page.evaluate("window.__pkMode") in ("3d", "2d")
    for w, h in SIZES:
        page.set_viewport_size({"width": w, "height": h})
        page.wait_for_timeout(400)
        r = no_scroll(page)
        assert max(r["over"]) <= 0 and not r["cut"] and not r["small"], (w, h, r)
    # Réglage de la relance ouvert : rien ne défile non plus.
    tap(phone, '.pk-actions [data-pk="raise"]', lambda: page.locator('.pk-actions [data-pk="send"]').count() > 0)
    for w, h in SIZES:
        page.set_viewport_size({"width": w, "height": h})
        page.wait_for_timeout(300)
        r = no_scroll(page)
        assert max(r["over"]) <= 0 and not r["small"], ("relance", w, h, r)
    assert not phone.errors, phone.errors
    assert not server.errors()


def test_banner_and_seat_follow_the_same_player(phone, server):
    """Le bandeau suit le joueur actif, puis mon tour sans double surbrillance."""
    t = Table(server, phone, 5)
    t.start()
    page = phone.page
    t.bots_until(my_turn)
    expect(page.locator(".pk-banner.pk-mine")).to_contain_text("À toi de jouer")
    expect(page.locator(".pk-who.pk-turn")).to_have_count(1)
    expect(page.locator(".pk-seat.pk-turn")).to_have_count(0)
    tap(phone, '.pk-actions [data-pk="call"], .pk-actions [data-pk="check"]', lambda: not my_turn(t.view()))
    # Grosse blinde (bouton tiré au sort, 1 fois sur 5) : ma parole ferme le préflop, et personne n'a la parole pendant
    # la pause avant le flop (STREET_GAP) ; on attend le joueur suivant au lieu de lire une place vide.
    end = time.monotonic() + 5
    while (p := t.view()["poker"])["to_act"] is None and time.monotonic() < end:
        time.sleep(0.2)
    i = p["to_act"]
    assert i is not None and i != p["me"]["seat"], (p["street"], i)
    expect(page.locator(".pk-banner.pk-watching")).to_contain_text(p["seats"][i]["name"])
    expect(page.locator(".pk-seat.pk-turn")).to_have_attribute("data-seat", str(i))
    expect(page.locator(".pk-who.pk-turn")).to_have_count(0)
    assert not phone.errors, phone.errors


def test_a_full_hand_to_the_showdown_at_seven(phone, server):
    t = Table(server, phone, 7)
    t.start()
    page = phone.page
    hand = t.view()["poker"]["hand_no"]
    # Tout le monde suit puis fait parole jusqu'à l'abattage ; le téléphone joue par ses boutons.
    for _ in range(6):
        v = t.bots_until(lambda v: my_turn(v) or v["poker"]["street"] == "between" or v["poker"]["hand_no"] != hand)
        if not my_turn(v):
            break
        me = v["poker"]["me"]
        n0 = v["poker"]["token"]
        sel = '.pk-actions [data-pk="check"]' if me.get("can_check") else '.pk-actions [data-pk="call"]'
        tap(phone, sel, lambda: t.view()["poker"]["token"] != n0)
    v = t.view()["poker"]
    assert v["hand_no"] == hand and v["street"] == "between", v["street"]
    assert v["board"] and len(v["board"]) == 5
    assert any(x.get("shown") for x in v["seats"]), "aucune main montrée à l'abattage"
    assert t.chips() == 7 * CHIPS
    # La scène finit par montrer le tableau et la phrase du gagnant.
    expect(page.locator(".pk-board .pk-card:not(.pk-slot)").first).to_be_visible(timeout=12000)
    winner_said(page)
    assert not phone.errors, phone.errors
    assert not server.errors()


def test_all_in_and_side_pots(phone, server):
    t = Table(server, phone, 4)
    t.start()
    hand = t.view()["poker"]["hand_no"]

    # Main 1 : le premier robot à parler mise 300, un autre suit, le téléphone se couche → tapis inégaux.
    def first(bv):
        if bv["current_bet"] <= bv["table"]["blinds"]["bb"] and bv["street"] == "preflop":
            return "pkbet", 300
        return Table.calm(bv)
    while True:
        v = t.bots_until(lambda v: my_turn(v) or v["poker"]["hand_no"] != hand or v["poker"]["street"] == "between", first)
        if not my_turn(v):
            break
        n0 = v["poker"]["token"]
        tap(phone, '.pk-actions [data-pk="fold"]', lambda: t.view()["poker"]["token"] != n0)
        # Parole gratuite : « Se coucher ? » demande une confirmation.
        if t.view()["poker"]["token"] == n0:
            tap(phone, '.pk-actions [data-pk="fold"]', lambda: t.view()["poker"]["token"] != n0)
    t.api(phone.gid, "pknext")
    t.bots_until(lambda v: v["poker"]["hand_no"] != hand and v["poker"]["street"] == "preflop")
    stacks = sorted(s["stack"] + (s.get("bet") or 0) for s in t.view()["poker"]["seats"] if not s.get("empty") and s.get("name"))
    assert len(set(stacks)) >= 3, stacks

    # Main 2 : tout le monde à tapis ; le téléphone pousse son tapis (avec confirmation).
    def shove(bv):
        me = bv["me"]
        if me.get("can_raise"):
            return "pkbet", me["max_to"]
        return Table.calm(bv)
    hand = t.view()["poker"]["hand_no"]
    phone.page.evaluate("window.__pkSaid = []")  # la phrase de la main 1 ne compte pas
    pots_seen = 0
    for _ in range(4):
        v = t.bots_until(lambda v: my_turn(v) or v["poker"]["street"] in ("between",) or v["poker"]["hand_no"] != hand, shove)
        pots_seen = max(pots_seen, len(v["poker"].get("pots") or []))
        if not my_turn(v):
            break
        me, n0 = v["poker"]["me"], v["poker"]["token"]
        page = phone.page
        expect(page.locator('.pk-actions [data-pk="fold"]')).to_be_visible(timeout=8000)
        sel = '.pk-actions [data-pk="call"]'
        if me.get("can_raise") and page.locator('.pk-actions [data-pk="allinraise"]').count():
            sel = '.pk-actions [data-pk="allinraise"]'
        elif me.get("can_raise"):
            tap(phone, '.pk-actions [data-pk="raise"]', lambda: page.locator('.pk-actions [data-pk="send"]').count() > 0)
            tap(phone, '.pk-actions [data-pk="preset"] >> nth=-1', lambda: page.locator('.pk-actions [data-pk="preset"].pk-on').count() > 0)
            sel = '.pk-actions [data-pk="send"]'
        # Tapis : premier toucher = « Confirmer le tapis », second = joué.
        tap(phone, sel, lambda: t.view()["poker"]["token"] != n0 or phone.page.locator(".pk-actions .pk-confirm").count() > 0)
        if t.view()["poker"]["token"] == n0:
            tap(phone, ".pk-actions .pk-confirm", lambda: t.view()["poker"]["token"] != n0)
    v = t.bots_until(lambda v: v["poker"]["street"] == "between", timeout=30)["poker"]
    pots = [e for e in v["log"] if e["k"] == "award" and e.get("pot") is not None]
    assert len({e["pot"] for e in pots}) >= 2 or pots_seen >= 2, ("pas de pot secondaire", pots, pots_seen)
    assert t.chips() == 4 * CHIPS
    said = winner_said(phone.page)
    assert not any(x in " ".join(said) for x in ("undefined", "null", "NaN")), said
    assert not phone.errors, phone.errors
    assert not server.errors()


def test_stand_up_and_come_back(phone, server):
    t = Table(server, phone, 5)
    t.start()
    page = phone.page
    page.locator('[data-gdrawer="open"]').locator("visible=true").first.click()
    page.locator('[data-gact="away"]').locator("visible=true").first.click()
    expect(page.get_by_text("Tu es levé·e")).to_be_visible(timeout=8000)
    assert t.view()["me"]["away"]
    # La table continue sans moi : ma main est couchée pour moi quand mon tour vient.
    hand = t.view()["poker"]["hand_no"]
    t.bots_until(lambda v: v["poker"]["hand_no"] != hand or v["poker"]["street"] == "between")
    page.locator('[data-gact="back"]').locator("visible=true").first.click()
    expect(page.get_by_text("Tu es levé·e")).to_have_count(0, timeout=8000)
    assert not t.view()["me"]["away"]
    assert t.view()["poker"]["me"]["seat"] == 0
    assert not phone.errors, phone.errors
    assert not server.errors()


def test_join_a_running_table_and_sit_in_two_d(browser_type, browser_type_launch_args, gpu_browser, server):
    host = quiet(Phone(gpu_browser, server, "Lea"))
    flat = browser_type.launch(**{**browser_type_launch_args, "args": ["--disable-webgl", "--disable-3d-apis"]})
    late = quiet(Phone(flat, server, "Nora"))
    try:
        t = Table(server, host, 3, size=5)
        t.start()
        late.join(t.code)
        page = late.page
        expect(page.locator(".pk-actions")).to_be_visible(timeout=10000)
        assert page.evaluate("window.__pkMode") == "2d"
        # Ouvrir le lien de la partie fait entrer dans la partie (spectatrice) ; « Rejoindre la partie » sinon.
        if page.locator('[data-gact="join"]').locator("visible=true").count():
            page.locator('[data-gact="join"]').locator("visible=true").first.click()
        free = page.locator('[data-pk="sit"]:not([disabled])').locator("visible=true").first
        expect(free).to_be_visible(timeout=8000)
        free.click()
        page.locator('.pk-sheet [data-go="sit"]').click()
        end = time.monotonic() + 8
        while True:
            v = httpx.get(f"{server.url}/api/games/{t.code}", params={"guest_id": late.gid}, timeout=10).json()["poker"]
            if v["me"]["seat"] is not None or time.monotonic() > end:
                break
            time.sleep(0.2)
        assert v["me"]["seat"] is not None
        assert not v["me"].get("hole"), "servi au milieu d'une main"
        assert not late.errors and not host.errors, late.errors + host.errors
        assert not server.errors()
    finally:
        late.close()
        host.close()
        flat.close()


def test_ahead_actions_play_for_me(phone, server):
    phone.page.emulate_media(reduced_motion="reduce")
    t = Table(server, phone, 5)
    t.start()
    page = phone.page
    if my_turn(t.view()):  # bouton tiré au hasard : si je parle d'abord, je suis ; ma « Parole » d'avance ne servirait
        # plus dans cette rue (la parole ne me revient que sur une relance), l'avance se règle à la rue suivante, où je
        # ne parle pas le premier (à 5, le 1er avant le flop n'est jamais le 1er après)
        n0 = t.view()["poker"]["token"]
        tap(phone, '.pk-actions [data-pk="call"], .pk-actions [data-pk="check"]', lambda: t.view()["poker"]["token"] != n0)
        street = t.view()["poker"]["street"]
        t.bots_until(lambda v: v["poker"]["street"] not in (street, "between") and v["poker"]["to_act"] is not None)
    v = t.view()["poker"]
    assert not my_turn(t.view()) and v["to_act"] is not None
    # Aides « Toutes » (table par défaut) : les coups d'avance sont repliés derrière « Choisir mon coup d'avance ».
    link = page.locator('.pk-actions [data-pk="aheadopen"]')
    expect(link).to_be_visible(timeout=8000)
    link.click()
    box = page.locator('.pk-actions [data-pk="ahead"]').locator("visible=true")
    expect(box.first).to_be_visible(timeout=8000)
    r = no_scroll(page)
    assert not r["cut"], r
    pick = page.locator('.pk-actions [data-pk="ahead"]:is([data-kind="call"], [data-kind="callany"], [data-kind="check"])').first
    kind = pick.get_attribute("data-kind")
    last = max(e["n"] for e in t.view()["poker"]["log"])
    pick.click()
    expect(pick).to_have_attribute("aria-pressed", "true", timeout=5000)
    assert t.view()["poker"]["me"]["ahead"]["kind"] == kind
    # Les robots suivent ; à mon tour, le serveur joue pour moi sans toucher.
    t.bots_until(lambda v: any(e["n"] > last and e.get("seat") == 0 and e["k"] in ("call", "check") for e in v["poker"]["log"]))
    me = next(s for s in t.view()["poker"]["seats"] if s.get("me"))
    assert not me["folded"]
    assert not phone.errors, phone.errors
    assert not server.errors()


def test_presets_bet_what_they_show_and_confirmations_fit(phone, server):
    """Relecture du 30.12 : sur téléphone, « Tapis » misait 50 (index décalé) ; les libellés de confirmation étaient coupés."""
    phone.page.set_viewport_size({"width": 390, "height": 844})
    t = Table(server, phone, 3, size=5)
    t.start()
    page = phone.page
    v = t.bots_until(lambda v: my_turn(v) and v["poker"]["me"].get("can_raise"))
    me, n0 = v["poker"]["me"], v["poker"]["token"]
    expect(page.locator('.pk-actions [data-pk="preset"]').first).to_be_visible(timeout=8000)
    # Chaque raccourci affiche le montant qu'il misera (celui de me.presets à son index).
    for b in page.locator('.pk-actions [data-pk="preset"]').all():
        i = int(b.get_attribute("data-i"))
        assert b.locator("small").inner_text().replace("\u202f", " ").replace(" ", "") == str(me["presets"][i]["to"]), (i, me["presets"])
    # − / + tenus : la mise monte vite, puis s'arrête net au lâcher (le bouton n'est jamais recréé sous le doigt).
    tap(phone, '.pk-actions [data-pk="raise"]', lambda: page.locator('.pk-actions [data-pk="send"]').count() > 0)
    page.wait_for_timeout(400)
    send = page.locator('.pk-actions [data-pk="send"]')
    before = send.get_attribute("aria-label")
    box = page.locator('.pk-actions [data-pk="plus"]').bounding_box()
    page.mouse.move(box["x"] + box["width"] / 2, box["y"] + box["height"] / 2)
    page.mouse.down(); page.wait_for_timeout(1300); page.mouse.up()
    held = send.get_attribute("aria-label")
    page.wait_for_timeout(700)
    assert held != before and send.get_attribute("aria-label") == held, (before, held, send.get_attribute("aria-label"))
    tap(phone, '.pk-actions [data-pk="preset"] >> nth=-1', lambda: page.locator('.pk-actions [data-pk="preset"].pk-on').count() > 0)
    assert me["presets"][-1].get("allin")
    expect(page.locator('.pk-actions [data-pk="send"]')).to_contain_text("Tapis")
    tap(phone, '.pk-actions [data-pk="send"]', lambda: page.locator(".pk-actions .pk-confirm").count() > 0)
    # double appui : le 2e toucher, aussitôt après « Tapis ? », ne confirme jamais (350 ms d'armement)
    page.evaluate("document.querySelector('.pk-actions .pk-confirm').click()")
    r = no_scroll(page)
    assert not r["cut"] and not r["small"], ("confirmation du tapis", r)
    assert t.view()["poker"]["token"] == n0
    page.wait_for_timeout(400)
    page.locator(".pk-actions .pk-confirm").click()
    end = time.monotonic() + 8
    while t.view()["poker"]["token"] == n0 and time.monotonic() < end:
        time.sleep(0.2)
    mine = [e for e in t.view()["poker"]["log"] if e.get("seat") == 0 and e["k"] in ("bet", "raise")]
    assert mine and mine[-1].get("allin"), mine
    assert not phone.errors, phone.errors
    assert not server.errors()


@pytest.mark.parametrize("how", ["showdown", "folds"])
def test_the_pot_is_seen_going_to_the_winner(phone, server, how):
    """Le ramassage se voit, à l'abattage comme quand tout le monde se couche : la phrase reste au moins 1,2 s."""
    fold = (lambda bv: ("pkfold", 0) if bv["me"].get("to_call") else ("pkcheck", 0)) if how == "folds" else None
    t = Table(server, phone, 3, size=5)
    t.start()
    page = phone.page
    page.evaluate("""() => { window.__pkT = {}; window.__pkH = []; const t0 = performance.now();
      const h = window.haptic; window.haptic = (x) => { window.__pkH.push(x); try { return h?.(x); } catch {} };
      new MutationObserver(() => {
        const award = document.querySelector('.pk-root')?.dataset.award || '', w = window.__pkT;
        const hole = [...document.querySelectorAll('.pk-hole .pk-card')].map((c) => c.dataset.card).join();
        if (/ramasse/.test(award) && !w.said) { w.said = performance.now(); w.hole = hole; }
        if (w.said && !w.cleared && hole !== w.hole) w.cleared = performance.now();  // la main suivante a effacé la mienne
        const line = document.querySelector('.pk-line')?.textContent || '', L = window.__pkLine || (window.__pkLine = {});
        if (/ramass|gagne avec|partag/.test(line) && !L.at) L.at = performance.now();
        if (L.at && !L.gone && !/ramass|gagne avec|partag/.test(line)) L.gone = performance.now();
      }).observe(document.body, { subtree: true, childList: true, attributes: true, characterData: true }); }""")
    hand = t.view()["poker"]["hand_no"]
    for _ in range(8):
        v = t.bots_until(lambda v: my_turn(v) or v["poker"]["hand_no"] != hand or v["poker"]["street"] == "between", fold)
        if not my_turn(v):
            break
        n0 = v["poker"]["token"]
        if how == "folds" and v["poker"]["me"].get("can_raise"):  # je relance au minimum, les robots se couchent
            tap(phone, '.pk-actions [data-pk="raise"]', lambda: page.locator('.pk-actions [data-pk="send"]').count() > 0)
            tap(phone, '.pk-actions [data-pk="send"]', lambda: t.view()["poker"]["token"] != n0 or page.locator(".pk-actions .pk-confirm").count() > 0)
            continue
        sel = '.pk-actions [data-pk="check"]' if v["poker"]["me"].get("can_check") else '.pk-actions [data-pk="call"]'
        tap(phone, sel, lambda: t.view()["poker"]["token"] != n0)
    t.bots_until(lambda v: v["poker"]["hand_no"] != hand, fold, timeout=30)
    end = time.monotonic() + 15
    while time.monotonic() < end:
        w, line = page.evaluate("window.__pkT"), page.evaluate("window.__pkLine || {}")
        if w.get("said") and w.get("cleared") and line.get("gone"):
            break
        time.sleep(0.2)
    assert w.get("said"), w
    assert w["cleared"] - w["said"] >= 1200, w
    assert line.get("at") and line["gone"] - line["at"] >= 1200, line  # la phrase sous le tableau reste lisible, elle aussi
    # Une seule vibration courte, chez moi, quand MA pile se pose ; rien quand je perds.
    r = next(e for e in reversed(t.view()["poker"]["log"]) if e["k"] == "award")
    won = any(x["seat"] == 0 for x in r["winners"])
    if how == "folds":
        assert won
    assert page.evaluate("window.__pkH").count(18) == (1 if won else 0), (page.evaluate("window.__pkH"), won)
    assert not phone.errors, phone.errors
    assert not server.errors()


# ── Série v3 (01.01.2027) : réglages, didacticiel, rythme des cartes ─────────────────────────────────────────────────
TUTO_SEEN = "".join(f'localStorage.setItem("{k}", "1");' for k in ("vp-poker-tuto", "vp-poker-tuto-omaha", "vp-poker-tuto-pine",
                                                                   "vp-poker-tuto-fl", "vp-poker-tuto-host"))


def play_to_the_end(t, phone, hand, policy=None, timeout=40):
    """Les robots jouent, le téléphone touche Parole / Suivre jusqu'à la fin de la main."""
    page = phone.page
    for _ in range(10):
        v = t.bots_until(lambda v: my_turn(v) or v["poker"]["street"] == "between" or v["poker"]["hand_no"] != hand, policy, timeout=timeout)
        if not my_turn(v):
            return
        n0 = v["poker"]["token"]
        sel = '.pk-actions [data-pk="check"]' if v["poker"]["me"].get("can_check") else '.pk-actions [data-pk="call"]'
        tap(phone, sel, lambda: t.view()["poker"]["token"] != n0, timeout=12)


def test_choose_a_table_sends_one_pkset_and_the_card_follows(gpu_browser, server):
    """« Choisis ta table » s'ouvre une fois chez l'animateur ; une carte = un seul pkset ; la carte cochée suit la table."""
    phone = Phone(gpu_browser, server, "Lea")
    phone.ctx.add_init_script(TUTO_SEEN)
    try:
        t = Table(server, phone, 3, size=5)
        page = phone.page
        sent = []
        page.on("request", lambda r: r.method == "POST" and '"pkset"' in (r.post_data or "") and sent.append(r.post_data))
        phone.join(t.code)
        expect(page.locator('.pk-pc[data-id="decouverte"]')).to_have_attribute("aria-checked", "true", timeout=10000)
        assert page.locator(".pk-pc").count() == 8
        page.locator('.pk-pc[data-id="classique"]').click()
        expect(page.locator('.pk-pc[data-id="classique"]')).to_have_attribute("aria-checked", "true", timeout=5000)
        assert len(sent) == 1, sent
        tb = t.view()["poker"]["table"]
        assert (tb["think"], tb["bank"], tb["help"], tb["open_showdown"]) == (30, 60, "name", False), tb
        # Personnaliser › Aides « Toutes » : la table n'est plus Classique tout court (carte « Modifiée », lien Rétablir).
        page.locator(".pk-perso").click()
        page.locator('.pk-seg [data-k="help"][data-v="all"]').click()
        expect(page.locator('.pk-seg [data-k="help"][data-v="all"]')).to_have_attribute("aria-checked", "true", timeout=5000)
        page.locator(".pk-back").click()
        expect(page.locator(".pk-mod")).to_have_count(1, timeout=5000)
        page.locator('.pk-linkb[data-id]').click()
        expect(page.locator(".pk-mod")).to_have_count(0, timeout=5000)
        # Rien n'est coupé dans les cartes en 390 px ; la mention « 18 ans et plus » est là.
        cut = page.evaluate("() => [...document.querySelectorAll('.pk-pc, .pk-pc *')].filter((e) => e.scrollWidth > e.clientWidth + 1).map((e) => e.textContent)")
        assert not cut, cut
        expect(page.locator(".pk-sheet .pk-legal")).to_contain_text("18 ans et plus")
        # Une seule fois : revenir sur la table ne la rouvre pas ; le résumé la rouvre.
        page.locator(".pk-sheet-x").click()
        phone.join(t.code)
        expect(page.locator(".pk-sum")).to_be_visible(timeout=10000)
        page.wait_for_timeout(800)
        assert page.locator(".pk-sheet:not([hidden])").count() == 0
        expect(page.locator(".pk-sum")).to_contain_text("Hold'em · 5/10 · Partie libre")
        assert not phone.errors, phone.errors
        assert not server.errors()
    finally:
        phone.close()


def test_tutorial_opens_once_can_be_skipped_and_reopened(gpu_browser, server):
    phone = Phone(gpu_browser, server, "Lea")
    try:
        t = Table(server, phone, 2, size=5)
        page = phone.page
        phone.join(t.code)
        dlg = page.locator('.pk-tuto[role="dialog"]')
        expect(dlg).to_be_visible(timeout=10000)
        expect(page.locator(".pk-dots")).to_have_attribute("aria-label", "Carte 1 sur 5")  # 4 cartes + « Tu animes la table » (le reste dans « ? »)
        page.locator(".pk-tgo").click()
        expect(dlg.locator("h3")).to_have_text("Une main, 4 tours")
        page.keyboard.press("Escape")
        # Passé : « Choisis ta table » prend la suite chez l'animateur, une seule fois.
        expect(page.locator(".pk-pc").first).to_be_visible(timeout=5000)
        page.locator(".pk-sheet-x").click()
        phone.join(t.code)
        expect(page.locator(".pk-sum")).to_be_visible(timeout=10000)
        page.wait_for_timeout(800)
        assert page.locator(".pk-tuto").count() == 0
        # ☰ › Revoir le didacticiel
        page.locator('[data-gdrawer="open"]').locator("visible=true").first.click()
        page.locator('#gDrawer [data-pk="tuto"]').click()
        expect(dlg).to_be_visible(timeout=5000)
        assert not phone.errors, phone.errors
    finally:
        phone.close()


def test_the_flop_turns_card_by_card_and_the_verdict_comes_before_the_pot(phone, server):
    """Mouvement réduit : aucune animation de transform, mais le même rythme (les 3 cartes du flop apparaissent une à une,
    à 170 ms d'écart) ; le verdict (5 cartes levées) précède le pot ; une seule vibration, et seulement si je gagne."""
    phone.page.emulate_media(reduced_motion="reduce")
    t = Table(server, phone, 3, size=5)
    t.start()
    page = phone.page
    page.evaluate("""() => { const L = window.__pkV3 = { board: [], transforms: [], haptic: [] }, t0 = performance.now();
      const h = window.haptic; window.haptic = (x) => { L.haptic.push(x); try { return h?.(x); } catch {} };
      new MutationObserver(() => {
        const n = document.querySelectorAll('.pk-board .pk-card:not(.pk-slot)').length;
        if (n > (L.board.at(-1)?.n ?? 0)) L.board.push({ n, t: performance.now() - t0 });
        if (document.querySelector('.pk-banner.pk-result') && !L.result) L.result = n;
        if (document.querySelector('.pk-board.pk-sd') && !L.verdict) L.verdict = performance.now() - t0;
        if (document.querySelector('.pk-root')?.dataset.award && !L.pot) L.pot = performance.now() - t0;
        const pl = document.querySelector('.pk-plaque.pk-on'); if (pl) { const r = pl.getBoundingClientRect(); L.plaque = [r.left, r.right, innerWidth]; }
        document.getAnimations().forEach((a) => { const k = a.effect?.getKeyframes?.() || [];
          if (k.some((f) => (f.transform && f.transform !== 'none') || (f.translate && f.translate !== 'none')) || /transform|translate/.test(a.transitionProperty || ''))
            L.transforms.push((a.animationName || a.transitionProperty) + '@' + (a.effect?.target?.className || '')); });
      }).observe(document.body, { subtree: true, childList: true, attributes: true }); }""")
    hand = t.view()["poker"]["hand_no"]
    play_to_the_end(t, phone, hand)
    t.bots_until(lambda v: v["poker"]["street"] == "between" or v["poker"]["hand_no"] != hand)
    end = time.monotonic() + 20
    while time.monotonic() < end and not page.evaluate("window.__pkV3.pot"):
        time.sleep(0.2)
    L = page.evaluate("window.__pkV3")
    flop = [x["t"] for x in L["board"] if x["n"] <= 3]
    assert len(flop) == 3 and all(b - a >= 150 for a, b in zip(flop, flop[1:])), L["board"]
    assert L.get("verdict") and L.get("pot") and L["verdict"] < L["pot"], L
    assert L["result"] == 5, "Le gagnant ne doit être annoncé qu’après la river"
    assert not L["transforms"], L["transforms"]
    if L.get("plaque"):
        assert L["plaque"][0] >= 0 and L["plaque"][1] <= L["plaque"][2], L["plaque"]
    r = t.view()["poker"]["results"]
    won = any(w["seat"] == 0 for p in r["pots"] for w in p["winners"])
    assert L["haptic"].count(18) == (1 if won else 0), (L["haptic"], won)
    assert not phone.errors, phone.errors
    assert not server.errors()


def test_pineapple_discard_gesture(phone, server):
    t = Table(server, phone, 3, size=5)
    assert t.api(phone.gid, "pkset", settings={"variant": "pine", "discard_at": "preflop"}).status_code == 200
    t.start()
    page = phone.page
    hand = t.view()["poker"]["hand_no"]
    for _ in range(6):
        v = t.bots_until(lambda v: my_turn(v) or v["poker"]["street"] in ("discard", "between") or v["poker"]["hand_no"] != hand)
        if not my_turn(v):
            break
        n0 = v["poker"]["token"]
        tap(phone, '.pk-actions [data-pk="check"], .pk-actions [data-pk="call"]', lambda: t.view()["poker"]["token"] != n0)
    assert t.view()["poker"]["street"] == "discard"
    cards = page.locator(".pk-hole .pk-pick")
    expect(cards).to_have_count(3, timeout=8000)
    assert all(c.bounding_box()["height"] >= 44 for c in cards.all())
    expect(page.locator('.pk-actions [data-pk="discard"]')).to_be_disabled()
    pick = cards.nth(2).get_attribute("data-card")
    cards.nth(2).click()
    expect(cards.nth(2)).to_have_attribute("aria-pressed", "true")
    page.locator('.pk-actions [data-pk="discard"]').click()
    end = time.monotonic() + 8
    while time.monotonic() < end:
        me = t.view()["poker"]["me"]
        if (me.get("discard") or {}).get("done") or len(me.get("hole") or []) == 2:
            break
        time.sleep(0.2)
    assert pick not in [c["id"] for c in t.view()["poker"]["me"]["hole"]]
    assert not phone.errors, phone.errors
    assert not server.errors()


def test_a_setting_taken_mid_hand_shows_the_gold_dot_and_applies_next_hand(phone, server):
    t = Table(server, phone, 3, size=5)
    t.start()
    page = phone.page
    hand = t.view()["poker"]["hand_no"]
    assert t.view()["poker"]["street"] not in ("between", "idle")
    page.locator('[data-gdrawer="open"]').locator("visible=true").first.click()
    page.locator('#gDrawer [data-pk="settings"]').click()
    btn = page.locator('.pk-sheet .pk-seg [data-k="think"][data-v="30"]')
    btn.click()
    expect(btn).to_have_attribute("aria-checked", "true", timeout=5000)
    expect(page.locator(".pk-sheet .pk-next").first).to_be_visible()
    assert t.view()["poker"]["table"]["think"] == 0
    page.locator(".pk-sheet-x").click()
    play_to_the_end(t, phone, hand)
    t.api(phone.gid, "pknext")
    t.bots_until(lambda v: v["poker"]["hand_no"] != hand, timeout=30)
    assert t.view()["poker"]["table"]["think"] == 30
    assert not phone.errors, phone.errors
    assert not server.errors()


def test_at_my_turn_the_flop_is_not_compressed(browser_type, browser_type_launch_args, server):
    """Mouvement normal, repli 2D (cartes qui volent dans le DOM) : les 3 cartes du flop se retournent une à une, à 150 ms
    d'écart au moins, même quand la parole m'arrive tout de suite."""
    flat = browser_type.launch(**{**browser_type_launch_args, "args": ["--disable-webgl", "--disable-3d-apis"]})
    phone = quiet(Phone(flat, server, "Lea"))
    try:
        t = Table(server, phone, 2, size=5)
        t.start()
        page = phone.page
        page.evaluate("""() => { const L = window.__pkF = [], t0 = performance.now();
          new MutationObserver(() => document.querySelectorAll('.pk-fly:not([hidden]) [data-card]').forEach((c) => {
            if (!L.some((x) => x.id === c.dataset.card)) L.push({ id: c.dataset.card, t: performance.now() - t0 }); }))
          .observe(document.body, { subtree: true, childList: true, attributes: true }); }""")
        hand = t.view()["poker"]["hand_no"]
        for _ in range(4):
            v = t.bots_until(lambda v: my_turn(v) or len(v["poker"]["board"]) >= 3 or v["poker"]["hand_no"] != hand)
            if len(v["poker"]["board"]) >= 3 or not my_turn(v):
                break
            n0 = v["poker"]["token"]
            tap(phone, '.pk-actions [data-pk="check"], .pk-actions [data-pk="call"]', lambda: t.view()["poker"]["token"] != n0)
        flop = [c["id"] for c in t.view()["poker"]["board"][:3]]
        assert len(flop) == 3
        end = time.monotonic() + 8
        while time.monotonic() < end and len(page.evaluate("window.__pkF")) < 3:
            time.sleep(0.2)
        seen = {x["id"]: x["t"] for x in page.evaluate("window.__pkF")}
        ts = [seen.get(c) for c in flop]
        assert None not in ts and all(b - a >= 150 for a, b in zip(ts, ts[1:])), (flop, seen)
        assert not phone.errors, phone.errors
    finally:
        phone.close()
        flat.close()


def test_the_ranking_waits_for_the_last_river(phone, server):
    """Éclair à deux, tapis jusqu'à la fin : le classement ne s'ouvre qu'après la river et le pot à l'écran."""
    t = Table(server, phone, 2, size=5)
    assert t.api(phone.gid, "pkset", settings={"format": "eclair", "random_seats": False}).status_code == 200
    t.start()
    page = phone.page
    page.evaluate("""() => { const L = window.__pkR = { pots: [], n: 0 }, t0 = performance.now();
      new MutationObserver(() => {
        const n = document.querySelectorAll('.pk-board .pk-card:not(.pk-slot)').length; if (n === 5 && L.n !== 5) L.b5 = performance.now() - t0; L.n = n;
        const award = document.querySelector('.pk-root')?.dataset.award; if (award && L.pots.at(-1)?.txt !== award) L.pots.push({ txt: award, t: performance.now() - t0 });
        if (document.querySelector('.pk-sheet .pk-ranks') && !L.rank) L.rank = performance.now() - t0;
      }).observe(document.body, { subtree: true, childList: true, attributes: true }); }""")

    def shove(bv):
        me = bv["me"]
        return ("pkbet", me["max_to"]) if me.get("can_raise") else Table.calm(bv)
    end = time.monotonic() + 150
    while time.monotonic() < end and t.view()["phase"] != "end":
        v = t.view()["poker"]
        if v["me"].get("my_turn"):
            kind, amount = shove(v)
            t.api(phone.gid, kind, guess=v["token"], **({"amount": amount} if amount else {}))
            continue
        gid = t.bots.get(v.get("to_act"))
        if gid:
            bv = t.view(gid)["poker"]
            if bv.get("to_act") == bv["me"].get("seat"):
                kind, amount = shove(bv)
                t.api(gid, kind, guess=bv["token"], **({"amount": amount} if amount else {}))
                continue
        time.sleep(0.3)
    assert t.view()["phase"] == "end"
    end = time.monotonic() + 25
    while time.monotonic() < end and not page.evaluate("window.__pkR.rank"):
        time.sleep(0.3)
    L = page.evaluate("window.__pkR")
    last = t.view()["poker"]
    assert not last["results"]["uncontested"] and len(last["board"]) == 5, last["results"]  # fini sur un abattage à tapis
    assert L.get("rank") and L["pots"] and L.get("b5"), L
    assert L["rank"] > L["b5"] and L["rank"] > L["pots"][-1]["t"], L
    assert not phone.errors, phone.errors
    assert not server.errors()


def test_decor_is_local_and_survives_reload(phone, browser, server):
    """Le décor ne change ni les paramètres de la partie ni l'écran du voisin."""
    t = Table(server, phone, 3, size=5)
    page = phone.page
    phone.join(t.code)
    page.set_viewport_size(dict(width=375, height=667))
    root = page.locator(".pk-root")
    expect(root).to_have_attribute("data-decor", "monte")
    sent = []
    page.on("request", lambda r: r.method == "POST" and "/api/games/" in r.url and sent.append(r.url))
    assert page.evaluate("""() => PokerFx.denominations.map(([value]) => PokerFx.chipsOf(value))""") == [
        ["gold"], ["orange"], ["black"], ["purple"], ["green"], ["blue"], ["red"], ["ivory"]]
    assert page.evaluate("PokerFx.chipsOf(185)") == ["blue", "green", "purple", "black"]
    for name in ("vegas", "royal", "party", "monte", "diamond"):
        page.locator('[data-gdrawer="open"]:visible').first.click()
        page.locator('#gDrawer [data-pk="decor"]').click()
        choices = page.locator('[data-pk="decor-pick"]')
        expect(choices).to_have_count(5)
        expect(page.locator(".pk-chip-guide i")).to_have_count(8)
        expect(page.locator('[data-pk="decor-pick"][aria-pressed=true]')).to_have_count(1)
        page.locator(f'[data-pk="decor-pick"][data-id="{name}"]').click()
        expect(root).to_have_attribute("data-decor", name)
    assert not sent
    page.reload()
    expect(root).to_have_attribute("data-decor", "diamond", timeout=10000)
    guest = quiet(Phone(browser, server, "Noa"))
    try:
        guest.join(t.code)
        expect(guest.page.locator(".pk-root")).to_have_attribute("data-decor", "monte")
    finally:
        guest.close()
    assert not phone.errors


def test_sprint_from_two_seats_requires_a_third_before_the_first_hand(gpu_browser, server):
    phone = Phone(gpu_browser, server, "Lea")
    phone.ctx.add_init_script(TUTO_SEEN)
    try:
        t = Table(server, phone, 2, size=2)
        page = phone.page
        phone.join(t.code)
        sprint = page.locator('.pk-pc[data-id="sprint"]')
        sprint.click()
        expect(sprint).to_have_attribute("aria-checked", "true")
        page.locator(".pk-perso").click()
        expect(page.locator(".pk-sheet")).to_contain_text("Exactement 3 joueurs assis")
        expect(page.locator('.pk-sheet [data-k="size"]')).to_have_count(0)
        page.locator(".pk-sheet-x").click()
        launch = page.locator('.pk-actions [data-pk="start"]')
        expect(launch).to_be_disabled()
        expect(launch).to_contain_text("2/3")
        assert t.api(phone.gid, "start").status_code != 200
        third = f"third-guest-{t.code}"
        assert t.api(third, "join", name="Ines").status_code == 200
        expect(launch).to_be_disabled()
        assert t.api(third, "pksit", amount=2).status_code == 200
        expect(launch).to_be_enabled(timeout=10000)
        launch.click()
        expect(page.locator(".pk-hole [data-card]")).to_have_count(2, timeout=10000)
        assert not phone.errors
    finally:
        phone.close()


def test_custom_table_only_offers_compatible_settings(gpu_browser, server):
    phone = Phone(gpu_browser, server, "Lea")
    phone.ctx.add_init_script(TUTO_SEEN)
    try:
        table = Table(server, phone, 3, size=5)
        phone.join(table.code)
        page = phone.page
        page.locator(".pk-perso").click()

        def choose(key, value):
            option = page.locator(f'.pk-seg [data-k="{key}"][data-v="{value}"]')
            option.click()
            expect(option).to_have_attribute("aria-checked", "true")
            expect(page.locator(".pk-err")).to_have_count(0)

        def absent(*keys):
            for key in keys:
                expect(page.locator(f'.pk-sheet [data-k="{key}"]')).to_have_count(0)

        choose("start_stack", 2000)
        choose("blinds", "25/50")
        assert table.view()["poker"]["table"]["start_stack"] == 10000
        choose("entry", "wait")
        choose("think", 30)
        choose("bank", 60)
        choose("think", 0)
        absent("bank")
        choose("variant", "pine")
        choose("discard_at", "preflop")
        choose("structure", "fl")
        choose("variant", "plo")
        absent("discard_at", "structure")
        assert table.view()["poker"]["table"]["structure"] == "pl"
        choose("variant", "nlhe")
        choose("format", "tournoi")
        absent("blinds", "entry")
        assert table.view()["poker"]["table"]["start_stack"] == 1500
        choose("rebuy_max", 0)
        choose("speed", "long")
        choose("format", "eclair")
        absent("start_stack", "rebuy_max", "blinds", "entry")
        choose("format", "sprint")
        absent("size", "start_stack", "rebuy_max", "blinds", "entry", "speed")
        choose("think", 45)
        choose("format", "sprint")
        assert table.view()["poker"]["table"]["think"] == 45
        page.locator(".pk-back").click()
        current = page.locator('.pk-pc[data-id="sprint"]')
        expect(current).to_contain_text("45 s")
        expect(current).not_to_contain_text("15 s par décision")
        assert not phone.errors
    finally:
        phone.close()
