"""Onglet « Ton avis » de bout en bout : l'invité envoie, l'admin voit et traite."""
import pytest

pytest.importorskip("playwright.sync_api")
from playwright.sync_api import expect  # noqa: E402
from tests.e2e.helpers import ADMIN_PIN, FakeSupabase, Phone, Server, sign_in  # noqa: E402


@pytest.fixture
def server():
    supabase = FakeSupabase()
    s = Server(supabase)
    yield s
    s.stop()
    supabase.stop()


def open_feedback(guest):
    """« Ton avis » : une page des Réglages depuis le 4.11 (l'onglet Zicou a pris sa place dans la barre). La ligne
    des Réglages du module la demande à la page (party-events:open-tab, testé dans test_zicou_home)."""
    guest.page.evaluate("showTab('feedback')")
    expect(guest.page.locator('[data-view="feedback"]')).to_be_visible()


def admin_open(page, text):
    """Boîte de réception (02.12) : ouvre l'avis dans le détail (panneau plein écran sur téléphone, colonne sur ordinateur)."""
    det = page.locator(".fbx-detail .fbx-det")
    shown = page.evaluate("[...document.querySelectorAll('.fbx')].some((b) => b.matches('.fbx-open, .fbx-w2') && b.offsetParent)")
    if not (shown and text in det.inner_text()):  # déjà ouvert : le panneau couvre la liste sur téléphone
        page.locator(".fbx-items .fbx-row", has_text=text).first.click()
    expect(det).to_contain_text(text)
    return det


def admin_finish(page, text, outcome="done"):
    """Classé › Terminé (ou Pas retenu) : l'auteur est prévenu, donc l'écran demande confirmation."""
    page.once("dialog", lambda d: d.accept())
    det = admin_open(page, text)
    det.locator("[data-fbclosing]").click()
    det.locator(f'.fbx-fl [data-fbout="{outcome}"]').click()


def test_guest_feedback_reaches_admin(browser, server):
    guest, boss = Phone(browser, server, "Lea"), Phone(browser, server, "Admin", "desktop")
    try:
        guest.page.set_viewport_size({"width": 360, "height": 740})
        guest.page.goto("/")
        sign_in(guest, "jeton-de-test-guest-plus-0001")  # « Ton avis » : Guest+ et au-dessus
        open_feedback(guest)
        assert guest.page.evaluate("document.documentElement.scrollWidth <= innerWidth")  # 4 onglets tiennent
        guest.page.locator('[data-fb-kind="bug"]').tap()
        guest.page.locator("#fbText").fill("Le joystick est trop petit sur mon iPhone")
        guest.page.locator("#fbSend").tap()
        expect(guest.page.locator("#fbMine")).to_contain_text("Le joystick est trop petit")
        guest.shot("feedback_guest")
        boss.page.goto("/admin")
        boss.page.locator("#pin").fill(ADMIN_PIN)
        boss.page.locator("#pin").press("Enter")
        expect(boss.page.locator("#fbBadge")).to_have_text("1")
        boss.page.locator('button[data-tab="feedback"]').click()
        expect(boss.page.locator(".fbx-items")).to_contain_text("Le joystick est trop petit")
        expect(boss.page.locator(".fbx-items")).to_contain_text("🐞")
        expect(boss.page.locator(".fbx-mine")).to_contain_text("1")
        boss.shot("feedback_admin")
        admin_finish(boss.page, "Le joystick est trop petit")
        expect(boss.page.locator(".fbx-items")).to_contain_text("Rien à faire de ton côté")
        guest.page.locator('button[data-tab="music"]').tap()
        open_feedback(guest)
        expect(guest.page.locator("#fbMine")).to_contain_text("✅ Terminé")
        assert not guest.errors and not boss.errors, guest.errors + boss.errors
    finally:
        guest.close(); boss.close()


def act_as_account_admin(phone):
    """Compte Party admin connecté dans l'app : session admin (même cookie que /api/account/admin) + compte admin.
    La vérification du compte auprès de Supabase est testée dans test_accounts.py."""
    phone.page.request.post(f"{phone.server.url}/api/admin/login", data={"pin": ADMIN_PIN})
    phone.page.evaluate("account = { name: 'Boss', admin: true }; adminSession = true; fbSyncRole();")


def test_account_admin_manages_feedback_from_the_app_tab_and_guest_is_told(browser, server):
    guest, boss = Phone(browser, server, "Lea"), Phone(browser, server, "Boss")
    try:
        guest.page.goto("/")
        sign_in(guest, "jeton-de-test-guest-plus-0001")
        open_feedback(guest)
        guest.page.locator("#fbText").fill("Un mode équipe au Quiz, avec deux camps")
        guest.page.locator("#fbSend").tap()
        expect(guest.page.locator("#fbMine")).to_contain_text("Envoyé")

        boss.page.goto("/")
        act_as_account_admin(boss)
        # Réglages › Retours (plus besoin de /admin) : la pastille des avis à traiter est sur l'onglet Réglages.
        expect(boss.page.locator("#hostBadge")).to_have_text("1")
        boss.page.wait_for_function("fbInfo().label === 'Retours' && fbInfo().badge === '1'")
        open_feedback(boss)
        expect(boss.page.locator("#fbScreenTitle")).to_have_text("Retours")
        expect(boss.page.locator("#fbAdmin .fbx-items")).to_contain_text("Un mode équipe au Quiz")
        assert boss.page.locator("#fbGuest").is_hidden()

        # 🔧 En cours, d'un toucher sur l'étape : l'invité voit « en cours de correction ».
        det = admin_open(boss.page, "Un mode équipe au Quiz")
        det.locator('.fbx-seg4 [data-fbstage="doing"]').tap()
        expect(boss.page.locator("#hostBadge")).to_be_hidden()
        guest.page.reload()
        open_feedback(guest)
        expect(guest.page.locator("#fbMine")).to_contain_text("En cours de correction")

        # ✅ Terminé avec un mot : l'invité a une pastille, voit le statut et le mot, puis la pastille s'éteint.
        boss.page.locator("#fbAdmin [data-fbclose]").tap()
        boss.page.locator('#fbAdmin .fbx-pills [data-fbs="doing"]').tap()
        det = admin_open(boss.page, "Un mode équipe au Quiz")
        det.locator('[data-fbtext="reply"]').fill("Ajouté au Quiz, merci !")
        det.locator('[data-fbtext="reply"]').blur()
        expect(boss.page.locator("#toast")).to_contain_text("Enregistré")
        admin_finish(boss.page, "Un mode équipe au Quiz")
        boss.page.locator("#fbAdmin [data-fbclose]").tap()
        expect(boss.page.locator("#fbAdmin .fbx-items")).to_contain_text("Aucun avis ici")  # « En cours » est vide
        guest.page.locator('#tabs button[data-tab="music"]').tap()
        guest.page.reload()
        expect(guest.page.locator("#hostBadge")).to_have_text("1")  # pastille de Réglages (ligne « Ton avis »)
        open_feedback(guest)
        expect(guest.page.locator("#fbMine")).to_contain_text("✅ Terminé")
        expect(guest.page.locator("#fbMine")).to_contain_text("Ajouté au Quiz, merci !")
        expect(guest.page.locator("#hostBadge")).to_be_hidden()

        # L'admin peut toujours envoyer son propre avis.
        boss.page.locator('[data-fb-view="mine"]').tap()
        expect(boss.page.locator("#fbForm")).to_be_visible()
        assert boss.page.locator("#fbAdmin").is_hidden()
        assert not guest.errors and not boss.errors, guest.errors + boss.errors
    finally:
        guest.close(); boss.close()


def test_feedback_tab_is_only_for_guest_plus_and_above(browser, server):
    """Non connecté ou Guest : pas de ligne « Ton avis », et le serveur refuse l'envoi ; Guest+ : la ligne revient."""
    phone = Phone(browser, server, "Tom")
    allowed = lambda: phone.page.evaluate("fbInfo().allowed")  # noqa: E731  (ligne des Réglages)
    try:
        phone.page.goto("/")
        assert phone.page.locator('#tabs button[data-tab="feedback"]').count() == 0   # plus dans la barre (4.11)
        assert not allowed()  # non connecté
        refused = phone.page.request.post(f"{server.url}/api/feedback", data={
            "guest_id": phone.gid, "name": "Tom", "kind": "idea", "text": "Un mode équipe au Quiz, avec deux camps"})
        assert refused.status == 403
        sign_in(phone, "jeton-de-test-guest-0001")
        phone.page.wait_for_function("account && account.name === 'Tom'")
        assert not allowed()  # Guest connecté : toujours pas
        phone.page.evaluate("showTab('feedback')")
        assert phone.page.evaluate("document.body.dataset.tab") != "feedback"   # lien profond refusé
        sign_in(phone, "jeton-de-test-guest-plus-0001")
        phone.page.wait_for_function("fbInfo().allowed")  # Guest+ : la ligne apparaît
        phone.page.evaluate("showTab('feedback')")
        phone.page.locator("#fbText").fill("Trop court")
        phone.page.locator("#fbSend").tap()
        expect(phone.page.locator("#fbMine")).to_be_hidden()  # moins de 30 caractères : rien d'envoyé
        assert not phone.errors and not server.errors(), phone.errors
    finally:
        phone.close()


def test_admin_inbox_creates_with_the_ai_sorts_by_stage_and_discusses(browser, server):
    """Boîte de réception (maquette choisie le 02.12) : l'admin écrit son avis sur la même page, mis au propre par
    l'IA (accord demandé une fois), choisit l'étape, la priorité et le type d'un toucher ; il trie par étape, cherche,
    discute avec Claude ; l'invité ne voit jamais ces étapes."""
    guest, boss = Phone(browser, server, "Lea"), Phone(browser, server, "Boss")
    try:
        guest.page.goto("/")
        sign_in(guest, "jeton-de-test-guest-plus-0001")
        open_feedback(guest)
        guest.page.locator("#fbText").fill("Un mode équipe au Quiz, avec deux camps")
        guest.page.locator("#fbSend").tap()
        expect(guest.page.locator("#fbMine")).to_contain_text("Envoyé")

        boss.page.goto("/")
        act_as_account_admin(boss)
        open_feedback(boss)
        admin = boss.page.locator("#fbAdmin")
        expect(admin.locator(".fbx-items")).to_contain_text("Un mode équipe au Quiz")
        expect(admin.locator('.fbx-pills [data-fbs="mine"]')).to_contain_text("À toi d'agir")
        expect(admin.locator('.fbx-pills [data-fbs="study"]')).to_contain_text("À étudier")
        expect(admin.locator('.fbx-pills [data-fbs="later"]')).to_contain_text("Plus tard")
        expect(admin.locator(".fbx-tip")).to_contain_text("8 étapes")  # guide de la 1re visite, une fois par appareil
        admin.locator("[data-fbtip]").tap()
        expect(admin.locator(".fbx-tip")).to_have_count(0)
        boss.page.evaluate("FeedbackAdmin.load()")

        # L'avis de Léa (pas d'accord IA) : la Boîte ne propose ni envoi, ni prompt, ni demande d'étude à Claude
        # (contrôle Apple du 14.12, politique de confidentialité : sans accord, l'avis reste chez l'administrateur).
        lea = admin_open(boss.page, "Un mode équipe au Quiz")
        lea.locator('.fbx-seg4 [data-fbstage="study"]').tap()
        expect(lea).to_contain_text("n'a pas accepté l'IA")
        expect(lea.locator("[data-fbclaude], [data-fbprompt], [data-fbstudy]")).to_have_count(0)
        lea.locator('.fbx-seg4 [data-fbstage="inbox"]').tap()  # remis « À trier » pour la suite
        expect(lea.locator('.fbx-seg4 [data-fbstage="inbox"]')).to_have_attribute("aria-pressed", "true")
        boss.page.locator("#fbAdmin [data-fbclose]").tap()

        # ＋ Nouvel avis : l'IA (Claude simulé dans le navigateur) met le texte au propre après l'accord.
        draft = {"kind": "bug", "area": "games", "game": "", "title": "L'écran de fin du Quiz est illisible",
                 "description": "Les scores se chevauchent à la fin du Quiz.", "steps": [], "expected": "", "actual": "",
                 "need": "", "proposal": "", "device": ""}
        calls = []

        def fake_ai(route):
            body = route.request.post_data_json
            calls.append(body)
            if body.get("accept") is None and len(calls) == 1:
                return route.fulfill(json={"status": "consent"})
            return route.fulfill(json={"status": "ready", "question": "", "draft": draft, "remaining": 20})
        boss.page.route("**/api/admin/feedback/ai", fake_ai)
        admin.locator("[data-fbnew]").tap()
        admin.locator("[data-fbntext]").fill("fin du quiz : les scores se marchent dessus, illisible")
        admin.locator('[data-fbnstage="todo"]').tap()
        admin.locator('[data-fbnprio="high"]').tap()
        admin.locator("[data-fbnai]").tap()
        expect(admin.locator(".fbx-compose")).to_contain_text("Anthropic")  # accord, une seule fois
        admin.locator('[data-fbnconsent="1"]').tap()
        expect(admin.locator(".fbx-draft")).to_contain_text("L'écran de fin du Quiz est illisible")
        expect(admin.locator('[data-fbnkind="bug"]')).to_have_attribute("aria-pressed", "true")  # type proposé par l'IA
        assert calls[-1]["accept"] is True and calls[-1]["turns"] == ["fin du quiz : les scores se marchent dessus, illisible"]
        boss.shot("feedback_inbox_ia")
        admin.locator('[data-fbnsave="ai"]').tap()
        expect(admin.locator(".fbx-composer")).to_be_hidden()
        det = boss.page.locator(".fbx-detail .fbx-det")
        expect(det).to_contain_text("L'écran de fin du Quiz est illisible")
        expect(det).to_contain_text("fin du quiz : les scores se marchent dessus")  # texte d'origine gardé
        expect(det.locator('[data-fbprio="high"]')).to_have_attribute("aria-pressed", "true")
        expect(det.locator('.fbx-seg4 [data-fbstage="todo"]')).to_have_attribute("aria-pressed", "true")
        boss.page.wait_for_timeout(400)  # fin du glissement du panneau
        boss.shot("feedback_inbox_detail")

        # ⛔ Bloqué, puis 🔬 À étudier avec une demande d'étude à Claude.
        det.locator("[data-fbblocked]").tap()
        expect(det.locator(".fbx-st").first).to_contain_text("À faire")
        expect(det).to_contain_text("Marqué bloqué")
        det.locator('.fbx-seg4 [data-fbstage="study"]').tap()
        det.locator("[data-fbstudy]").tap()
        expect(det.locator(".fbx-thread")).to_contain_text("étudie cette idée")
        det.locator("[data-fbcmtbox]").fill("brouillon gardé")
        det.locator(".fbx-seg [data-fbprio=\"low\"]").tap()  # toucher un réglage ne perd pas le message en cours
        expect(det.locator("[data-fbcmtbox]")).to_have_value("brouillon gardé")
        det.locator("[data-fbcmtbox]").fill("")
        boss.page.locator("#fbAdmin [data-fbclose]").tap()

        # Tri par étape et recherche.
        admin.locator('.fbx-pills [data-fbs="study"]').tap()
        expect(admin.locator(".fbx-row")).to_have_count(1)
        admin.locator('.fbx-pills [data-fbs="all"]').tap()
        admin.locator("[data-fbq]").fill("deux camps")
        expect(admin.locator(".fbx-row")).to_have_count(1)
        admin.locator("[data-fbq]").fill("")

        # Fil admin ↔ Claude et « À décider » sur l'avis de l'invité.
        det = admin_open(boss.page, "Un mode équipe")
        det.locator('.fbx-seg4 [data-fbstage="decide"]').tap()
        det.locator("[data-fbcmtbox]").fill("Combien d'équipes au maximum ?")
        det.locator("[data-fbcmt]").tap()
        expect(det.locator(".fbx-thread")).to_contain_text("Combien d'équipes")
        expect(boss.page.locator("#hostBadge")).to_have_text("1")  # à décider : à moi d'agir
        guest.page.reload()
        open_feedback(guest)
        expect(guest.page.locator("#fbMine")).to_contain_text("Envoyé")  # jamais « À décider »
        expect(guest.page.locator("#fbMine")).not_to_contain_text("décider")

        # Supprimer demande toujours confirmation.
        det.locator("[data-fbdel]").tap()
        expect(det.locator(".fbx-confirm")).to_contain_text("Supprimer cet avis ?")
        det.locator("[data-fbdelno]").tap()
        expect(det.locator(".fbx-confirm")).to_have_count(0)
        boss.page.locator("#fbAdmin [data-fbclose]").tap()
        assert boss.page.evaluate("document.documentElement.scrollWidth <= innerWidth")  # rien ne déborde sur iPhone
        boss.shot("feedback_inbox")
        assert not guest.errors and not boss.errors, guest.errors + boss.errors
    finally:
        guest.close(); boss.close()


def test_the_author_rewrites_his_feedback_and_the_admin_sees_the_new_text(browser, server):
    """Retour de l'admin (08.11) : l'auteur modifie son avis à tout moment ; « modifié le … » s'affiche, l'admin voit le
    nouveau texte ; un avis terminé n'a plus de bouton « Modifier »."""
    guest, boss = Phone(browser, server, "Lea"), Phone(browser, server, "Admin", "desktop")
    try:
        guest.page.goto("/")
        sign_in(guest, "jeton-de-test-guest-plus-0001")
        open_feedback(guest)
        guest.page.locator("#fbText").fill("Le joystick est trop petit sur mon iPhone")
        guest.page.locator("#fbSend").tap()
        expect(guest.page.locator("#fbMine")).to_contain_text("Le joystick est trop petit")
        guest.page.locator("#fbMine [data-fb-edit]").tap()
        box = guest.page.locator("#fbMine textarea")
        expect(box).to_have_value("Le joystick est trop petit sur mon iPhone")
        box.fill("Le joystick est trop petit sur mon iPhone, surtout en mode paysage")
        guest.page.evaluate("loadFeedback(false)")  # rechargement de la liste pendant la saisie : rien n'est perdu
        guest.page.wait_for_timeout(500)
        expect(box).to_have_value("Le joystick est trop petit sur mon iPhone, surtout en mode paysage")
        assert box.evaluate("e => e.getBoundingClientRect().height") >= 190
        guest.page.locator("#fbMine [data-fb-save]").tap()
        expect(guest.page.locator("#fbMine")).to_contain_text("surtout en mode paysage")
        expect(guest.page.locator("#fbMine .fb-edited")).to_contain_text("modifié le")
        guest.shot("feedback_modifie")
        boss.page.goto("/admin")
        boss.page.locator("#pin").fill(ADMIN_PIN)
        boss.page.locator("#pin").press("Enter")
        boss.page.locator('button[data-tab="feedback"]').click()
        expect(boss.page.locator(".fbx-items")).to_contain_text("surtout en mode paysage")
        admin_finish(boss.page, "surtout en mode paysage")
        expect(boss.page.locator(".fbx-items")).to_contain_text("Rien à faire de ton côté")
        guest.page.locator('button[data-tab="music"]').tap()
        open_feedback(guest)
        expect(guest.page.locator("#fbMine")).to_contain_text("✅ Terminé")
        expect(guest.page.locator("#fbMine [data-fb-edit]")).to_have_count(0)
        assert not guest.errors and not boss.errors, guest.errors + boss.errors
    finally:
        guest.close(); boss.close()
