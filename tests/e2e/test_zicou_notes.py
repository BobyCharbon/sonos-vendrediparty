"""Attrape les notes sur petit écran, navigation pendant les requêtes et durée des réactions."""
import pytest

pytest.importorskip("playwright.sync_api")
from playwright.sync_api import expect

from tests.e2e.test_zicou_motion import signed_in_with_pet, world


def test_notes_are_reachable_even_when_the_random_sequence_repeats(world):
    phone, _, root = signed_in_with_pet(world, reduced=True)
    page = phone.page
    page.set_viewport_size({"width": 320, "height": 568})
    page.evaluate("Math.random = () => 0")
    root.locator('[data-a="play"]').click()
    expect(root.locator("[data-pt-field]")).to_be_visible()
    page.wait_for_function("document.querySelectorAll('.pt-note').length >= 2")
    for width, height in ((320, 568), (844, 390)):
        page.set_viewport_size({"width": width, "height": height})
        assert page.evaluate("""() => {
            const field = document.querySelector('.pt-field').getBoundingClientRect();
            const notes = [...document.querySelectorAll('.pt-note')].map(n => n.getBoundingClientRect());
            return field.bottom <= document.querySelector('#tabs').getBoundingClientRect().top
                && notes.every(n => n.left >= field.left && n.right <= field.right
                    && n.top >= field.top && n.bottom <= field.bottom && n.width >= 44)
                && notes.length >= 2 && notes[0].x !== notes[1].x
                && document.querySelector('.pt-score').getBoundingClientRect().bottom < innerHeight;
        }""")
    # Une seule note prise, même si le navigateur enchaîne les événements d'un toucher.
    root.locator('.pt-note').last.evaluate("""el => {
        el.dispatchEvent(new PointerEvent('pointerdown', {bubbles:true, pointerType:'touch'}));
        el.dispatchEvent(new MouseEvent('click', {bubbles:true}));
        el.dispatchEvent(new MouseEvent('click', {bubbles:true}));
    }""")
    expect(root.locator("[data-pt-hits]")).to_have_text("1")
    root.locator('[data-pt="home"]').click()
    expect(root.locator(".pt-field")).to_have_count(0)


def test_late_ticket_cannot_replace_the_new_screen(world):
    phone, _, root = signed_in_with_pet(world)
    page = phone.page
    page.evaluate("""() => {
        const send = window.fetch;
        window.fetch = async (...args) => {
            if (args[0] === '/api/pet/game') await new Promise(resolve => window.resumeGame = resolve);
            return send(...args);
        };
    }""")
    root.locator('[data-a="play"]').click()
    page.wait_for_function("!!window.resumeGame")
    root.locator('[data-pt="streak"]').click()
    expect(root.locator(".pt-streak")).to_be_visible()
    with page.expect_response("**/api/pet/game") as pending:
        page.evaluate("resumeGame()")
    pending.value.finished()
    page.evaluate("() => new Promise(resolve => requestAnimationFrame(() => requestAnimationFrame(resolve)))")
    expect(root).to_have_attribute("data-screen", "streak", timeout=500)


@pytest.mark.parametrize("reduced", [True, False])
def test_all_30_notes_can_be_caught_before_the_timer_expires(world, reduced):
    phone, _, root = signed_in_with_pet(world, reduced=reduced)
    page = phone.page
    page.clock.install()
    page.clock.pause_at((page.evaluate("Date.now()") + 1000) / 1000)
    root.locator('[data-a="play"]').dispatch_event("click")
    field = root.locator(".pt-field")
    expect(field).to_be_visible()
    field.evaluate("""el => {
        new MutationObserver(records => records.forEach(record =>
            record.addedNodes.forEach(n => n.click()))).observe(el, {childList:true});
    }""")
    # Même la dernière note reste jouable plus d'une seconde avant la fin.
    page.clock.run_for(18_950)
    expect(root.locator("[data-pt-hits]")).to_have_text("30")
    expect(root.locator(".pt-clock")).to_have_text("2 s")
    root.locator('[data-pt="home"]').dispatch_event("click")
    page.clock.run_for(2_000)
    expect(root).to_have_attribute("data-screen", "home")
