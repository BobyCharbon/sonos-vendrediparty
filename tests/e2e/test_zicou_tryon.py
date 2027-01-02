"""L'essayage reste local et la planche de cartes garde sa position."""
import pytest

pytest.importorskip("playwright.sync_api")
from playwright.sync_api import expect

from tests.e2e.test_pet_collection import ready, world  # noqa: F401
from tests.test_pet_api import ALICE


def test_preview_does_not_spend_or_equip_and_preserves_the_album(world):
    phone, supa = world
    page = phone.page
    page.set_viewport_size({"width": 360, "height": 640})
    root = ready(phone, supa, coins=0, dust=10)
    root.locator('[data-pt="coll"][data-s="dex"]').click()
    expect(root.locator(".pc-series").first.locator(".pc-mini svg").first).to_be_visible()
    assert root.locator(".pc-series .pc-mini[data-preview]").count() > 0
    assert page.evaluate("document.documentElement.scrollWidth") <= 360
    root.locator(".pc-dex-top select").select_option("montagne")
    tile = root.locator(".pc-off", has_text="Cor des Alpes")
    original = tile.element_handle()
    tile.click()
    detail = root.locator(".pc-detail")
    expect(detail.locator(".pt-art svg")).to_be_visible()
    expect(detail).to_contain_text("Essayage")
    expect(detail.locator('[data-pt="pc-craft"]')).to_have_attribute("aria-disabled", "true")
    # Le prix reste tactile pour expliquer le solde manquant, sans fabriquer.
    box = detail.locator('[data-pt="pc-craft"]').bounding_box()
    page.touchscreen.tap(box["x"] + box["width"] / 2, box["y"] + box["height"] / 2)
    expect(root.locator(".pt-news")).to_contain_text("590")
    detail.locator('[data-pt="pc-close"]').click()
    assert original.evaluate("node => node === document.activeElement")
    assert supa.base.pets[ALICE]["owner"]["coll"]["dust"] == 10
    assert not supa.base.pets[ALICE]["life"].get("acc", {}).get("hand")
    root.locator('.pc-tab[data-t="shop"]').click()
    offer = root.locator(".pc-try").first
    offer.click()
    expect(detail.locator(".pt-art svg")).to_be_visible()
    assert page.evaluate("document.documentElement.scrollWidth") <= 360
    page.keyboard.press("Escape")
    expect(detail).to_have_count(0)
    expect(offer).to_be_focused()
