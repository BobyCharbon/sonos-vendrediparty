"""Rendus autonomes des accessoires, y compris plusieurs aperçus sur le même écran."""
from pathlib import Path

import pytest

pytest.importorskip("playwright.sync_api")

from app import pet_catalog

STATIC = Path(__file__).resolve().parents[2] / "app" / "static" / "pet"


@pytest.fixture
def skin(browser):
    page = browser.new_page()
    for name in ("skin.js", "acc-a.js", "acc-b.js"):
        page.add_script_tag(path=str(STATIC / name))
    yield page
    page.close()


def test_catalogue_svg_autonome_a_chaque_stade(skin):
    # Un attribut répété peut fonctionner en HTML et casser la même image lue en SVG.
    issues = skin.evaluate(r"""ids => {
        const failed = [];
        const parser = new DOMParser();
        for (const id of ids) {
            const item = PetSkin.accessory(id);
            if (!item) { failed.push(id); continue; }
            for (const stage of ["baby", "teen", "adult"]) {
                const args = {stage, accessories: {[item.slot]: id}};
                const svg = PetSkin.render(args);
                const doc = parser.parseFromString(svg, "image/svg+xml");
                if (doc.querySelector("parsererror") || /NaN|undefined|Infinity/.test(svg))
                    failed.push([id, stage]);
                for (const [, ref] of svg.matchAll(/url\(#([^)]+)\)/g))
                    if (!doc.getElementById(ref)) failed.push([id, stage, ref]);
            }
        }
        return failed;
    }""", list(pet_catalog.items()))
    assert not issues


def test_apercus_simultanes_sans_collision_de_teintures_ou_reflets(skin):
    ids = skin.evaluate("""() => {
        const args = {stage: "adult", accessories: {head: "m-disco", neck: "noeud", effect: "comete"},
                      dyes: {noeud: "rose", comete: "rose"}};
        document.body.innerHTML = PetSkin.render(args) + PetSkin.render(args);
        return [...document.querySelectorAll("svg [id]")].map(node => node.id);
    }""")
    assert len(set(ids)) == len(ids)
