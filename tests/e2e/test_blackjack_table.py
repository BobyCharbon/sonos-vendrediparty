"""Une main complète en navigateur, les autres joueurs utilisent la même API que le mobile."""
import httpx
import pytest

pytest.importorskip("playwright.sync_api")
from playwright.sync_api import expect  # noqa: E402

from helpers import Phone, Server


@pytest.fixture(scope="module")
def server():
    s = Server()
    try:
        yield s
    finally:
        s.stop()


def open_table(phone, names):
    phone.ctx.add_init_script("""
        localStorage.setItem('vp-blackjack-tuto','1');
        localStorage.setItem('vp-blackjack-tuto-host','1');
    """)
    url = f"{phone.server.url}/api/games"
    r = httpx.post(url, json=dict(type="blackjack", guest_id=phone.gid, name=phone.name))
    r.raise_for_status()
    code = r.json()["code"]

    def action(gid, kind, **extra):
        r = httpx.post(f"{url}/{code}", json=dict(guest_id=gid, action=kind, **extra))
        r.raise_for_status()

    guests = [f"guest-{code}-{i:03d}" for i in range(len(names))]
    for gid, name in zip(guests, names):
        action(gid, "join", name=name)
    action(phone.gid, "start")
    for gid in guests:
        action(gid, "bet", amount=10)
    phone.join(code)
    return action, guests


@pytest.mark.parametrize("width,height", [(375, 667), (390, 844), (1280, 800)])
def test_blackjack_round(browser, server, width, height):
    phone = Phone(browser, server, "Ludo")
    page = phone.page
    page.set_viewport_size(dict(width=width, height=height))
    if width == 375:
        page.emulate_media(reduced_motion="reduce")

    def tap(kind, extra=""):
        btn = page.locator(f'[data-gact="{kind}"]:not([data-who]){extra}:visible').first
        expect(btn).to_be_in_viewport(ratio=0.99)
        with page.expect_response(lambda r: r.request.method == "POST" and r.url.endswith(f"/api/games/{phone.code}")) as response:
            btn.tap()
        assert response.value.ok

    try:
        action, guests = open_table(phone, ["Léa", "Marc", "Hugo", "Julie"])
        expect(page.locator(".bj-table")).to_be_visible()
        tap("bet", '[data-amount="10"]')
        state = phone.state()
        others = dict(zip([x["pid"] for x in state["bj"]["seats"][1:]], guests))
        # Un blackjack naturel du croupier peut terminer la partie dès la donne.
        for _ in range(5):
            if state["phase"] == "results":
                break
            bj = state["bj"]
            assert state["phase"] == "play" and bj["dealer"][1] == "??"
            expect(page.locator(".bj-dealer")).to_be_visible()
            if bj["my_turn"]:
                tap("stand")
            else:
                turn = bj["turn"]
                expect(page.locator(f'.bj-seat.bj-active[data-pid="{turn}"]')).to_be_visible()
                expect(page.locator('[data-gact="hit"]:not([data-who]):visible')).to_have_count(0)
                action(others[turn], "stand")
            state = phone.state()
        assert state["phase"] == "results"
        assert "??" not in state["bj"]["dealer"]
        expect(page.locator(".bj-result").first).to_be_in_viewport()
        tap("next")
        expect(page.locator('[data-gact="bet"]:not([data-who])').first).to_be_visible()
        assert not phone.errors
    finally:
        phone.close()


def test_victory_levels_and_reduced_motion(browser, server):
    page = browser.new_page()
    try:
        page.goto(server.url)
        levels = page.evaluate("""() => {
          const rank = (cards, result='win', total=21) => CardVictory.blackjack({cards, result, total});
          const a = ['AS','KH'];
          return [rank(a,'push'), rank(a,'lose'), rank(['KS','9D'],'win',19),
            rank(['3C','8H','TS']), rank(a,'blackjack'), rank(['2S','3C','6H','TD']),
            rank(['AH','2D','3C','5S','TH']),rank(['7D','7H','7S']),rank(['AS','2D','3C','4H','5S','6D'])];
        }""")
        assert levels == [None, None, 0, 3, 5, 6, 8, 9, 9]
        page.evaluate("""() => {
          const el = document.createElement('div');
          el.id = 'surface';
          el.style.cssText = 'width:320px;height:480px;position:relative';
          document.body.prepend(el);
          for (let i=0; i<10; i++) CardVictory.play(el,i);
        }""")
        expect(page.locator("canvas[data-victory]")).to_have_count(1)
        expect(page.locator("canvas[data-victory]")).to_have_attribute("data-victory", "9")
        page.emulate_media(reduced_motion="reduce")
        page.evaluate("CardVictory.play(document.getElementById('surface'), 9)")
        expect(page.locator("canvas[data-victory]")).to_have_count(0)
    finally:
        page.close()
