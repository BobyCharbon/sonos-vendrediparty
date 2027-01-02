"""Lisibilité des soins et navigation de Zicou sur téléphone."""
import pytest

pytest.importorskip("playwright.sync_api")
from playwright.sync_api import expect

from tests.e2e.test_pet_game import grown
from tests.e2e.test_zicou_sleep import open_tab, world  # noqa: F401


def test_care_is_above_the_tab_bar_and_matches_the_need(world):
    phone, supa = world
    phone.page.emulate_media(reduced_motion="reduce")
    page, root = open_tab(phone, supa, *grown(food=18))
    expect(root.locator(".pt-suggest")).to_have_attribute("data-a", "feed")
    expect(page.locator(".zc-bubble")).not_to_be_visible()
    for width, height in [(320, 568), (375, 667), (390, 844), (820, 1180)]:
        page.set_viewport_size({"width": width, "height": height})
        assert root.evaluate("""el => {
            const tabs = document.querySelector('#tabs').getBoundingClientRect();
            const buttons = [...el.querySelectorAll('.pt-acts button')];
            return buttons.length === 5 && buttons.every(b => {
                const r = b.getBoundingClientRect();
                return r.left >= 0 && r.right <= innerWidth && r.bottom <= tabs.top
                    && r.width >= 44 && r.height >= 44;
            }) && el.scrollWidth <= el.clientWidth;
        }"""), (width, height)
    root.locator(".pt-suggest").click()
    expect(root.locator(".pt-suggest")).to_have_count(0)
    expect(root.locator('[aria-label="Ventre"]')).to_have_attribute("aria-valuenow", "48")
    root.locator(".pt-guide summary").click()
    expect(root.locator(".pt-guide p").first).to_contain_text("20 secondes")


def test_room_response_does_not_override_back(world):
    phone, supa = world
    page, root = open_tab(phone, supa, *grown())
    page.evaluate("""() => {
        const send = window.fetch;
        window.fetch = async (...args) => {
            if (args[0] === '/api/pet/collection') await new Promise(resolve => window.resumeRoom = resolve);
            return send(...args);
        };
    }""")
    root.locator('[data-pt="eco-room"]').click()
    page.wait_for_function("!!window.resumeRoom")
    root.locator('[data-pt="home"]').click()
    with page.expect_response("**/api/pet/collection") as pending:
        page.evaluate("resumeRoom()")
    pending.value.finished()
    page.evaluate("() => new Promise(resolve => requestAnimationFrame(() => requestAnimationFrame(resolve)))")
    expect(root).to_have_attribute("data-screen", "home")
