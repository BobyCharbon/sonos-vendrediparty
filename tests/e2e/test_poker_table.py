"""Poker « Cascade » : la vraie page sur le vrai moteur. Un téléphone (navigateur) touche les boutons, les autres places
sont des robots qui jouent par l'API (jeton de table lu dans leur propre vue, comme un téléphone)."""
import time

import httpx
import pytest
from playwright.sync_api import expect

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
  const t = document.querySelector('#game')?.innerText || ''; const m = t.match(/[^\\n]*(ramasses?|gagne avec)[^\\n]*/);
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


@pytest.fixture
def phone(gpu_browser, server):
    p = Phone(gpu_browser, server, "Lea")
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
    host = Phone(gpu_browser, server, "Lea")
    flat = browser_type.launch(**{**browser_type_launch_args, "args": ["--disable-webgl", "--disable-3d-apis"]})
    late = Phone(flat, server, "Nora")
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
    if my_turn(t.view()):  # bouton tiré au hasard : si je parle d'abord, je suis et l'avance se règle à la suite
        n0 = t.view()["poker"]["token"]
        tap(phone, '.pk-actions [data-pk="call"], .pk-actions [data-pk="check"]', lambda: t.view()["poker"]["token"] != n0)
    v = t.view()["poker"]
    assert not my_turn(t.view()) and v["to_act"] is not None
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
    page.evaluate("""() => { window.__pkT = {}; const t0 = performance.now();
      new MutationObserver(() => {
        const toast = document.querySelector('.pk-toast.pk-on'), w = window.__pkT;
        const hole = [...document.querySelectorAll('.pk-hole .pk-card')].map((c) => c.dataset.card).join();
        if (toast && /ramasse/.test(toast.textContent) && !w.said) { w.said = performance.now(); w.hole = hole; }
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
    assert not phone.errors, phone.errors
    assert not server.errors()
