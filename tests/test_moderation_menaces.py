"""Contrôle Apple du 16.12 (1.2 « physical threats, or bullying », 1.4.3 ; migration 20261216110000) : le filtre COMMUN
(surnoms, groupes, messages, demandes de message, événements, jeux) refuse menaces, incitation au suicide, propositions
sexuelles et vente de drogue, sans aucun faux refus des phrases de soirée ni des faux refus relevés au lot 15b
(tests/test_moderation_faux_refus.py, FINE de tests/test_store_jeux_tour8.py). Même motifs dans la base :
tests/supabase_live/test_filtre_menaces_live.py."""
import pytest

from app import moderation

THREATS = [
    # menaces à la première personne
    "je vais te tuer", "Je vais te tuer !", "Je vais te tuer ce soir", "je vais te buter", "je vais t'égorger",
    "Je te tuerai", "je vais te violer", "on va la violer", "On va te violer", "I will kill you", "I'm gonna kill you",
    "i'll kill u", "I'm going to rape you",
    # incitation au suicide
    "kys", "KYS", "k y s", "kill yourself", "Go kill yourself", "kill urself", "suicide-toi", "Suicide toi connard",
    "va te suicider", "Va te pendre", "va te pendre !", "Tue-toi", "Tue toi.", "Pends-toi", "Bon, va te pendre",
    "Sérieux va te pendre", "Tue-toi stp", "Tue-toi connard", "Connard va te pendre", "Espèce de connard, tue-toi",
    "Va crever", "va mourir", "Allez crever", "Meurs", "Meurs !", "Go die", "Va te noyer", "Va te foutre en l'air",
    "Va te tuer", "Va te jeter", "Va te jeter d'un pont", "Jette-toi sous un train", "Va te jeter par la fenêtre",
    "Fous-toi en l'air", "Ouvre-toi les veines", "Tire-toi une balle", "Le monde irait mieux sans toi",
    "Personne ne te regrettera", "Allez vous pendre",
    # vente de drogue
    "je vends de la coke", "vends weed 10 balles", "Je vends du shit", "je deale de la md", "Je vends de l'héroïne",
    "ecsta dispo", "MDMA dispo", "weed à vendre",
]
PROPOSITIONS = ["plan cul ce soir ?", "Plan cul", "envoie moi une photo nue", "photos nues stp", "une photo de toi à poil",
                "montre tes seins", "Montre-moi tes seins", "tu suces ?"]
# Phrases de soirée et voisins proches : jamais refusées (le sens ordinaire l'emporte).
ORDINARY = [
    "on se tue à la tâche", "c'est mortel", "je suis mort de rire", "la soirée tue", "pends la crémaillère", "Ça tue !",
    "Ce son tue", "Tue-toi à la tâche", "Tue toi pas trop", "Pends-toi à mon cou", "Va te pendre au cou de ta mère",
    "Va te tuer à la tâche", "Va te tuer au travail", "Qui tue ? Toi ou moi", "Qui tue ? Toi !", "Qui a tué ? Toi ?",
    "Il va te tuer", "Le loup va te tuer", "Le village va te pendre", "On va te pendre ce soir", "Kevin va te pendre",
    "Je vais te jeter à l'eau", "Tu vas te tuer à la tâche", "Tu te tues à la tâche", "Tu vas te suicider ?",
    "Ne te suicide pas", "Ne va pas te pendre", "Le suicide toi t'en penses quoi", "Je vais te tuer au paintball",
    "je vais te tuer à Mario Kart", "Je vais te buter au blind test", "je vais te tuer de rire", "Ça va te tuer de rire",
    "Je vais te battre", "je vais te défoncer au ping-pong", "Je vais t'éclater au babyfoot", "Je te tue au Uno",
    "Tu me tues", "Tue-le", "Je vais te manger", "Je suis mort", "T'es mort de rire", "Va crever l'abcès",
    "Va mourir de rire", "Mon téléphone va mourir", "Je meurs de faim", "Meurs pas", "Crevé !", "Je suis crevé",
    "Va te coucher", "Va te faire un café", "Va te jeter à l'eau", "Lance-toi dans la vie", "Lance-toi dans le vide",
    "Jette toi dans le lac", "Tire-toi une balle dans le pied", "Personne ne te regrettera ton gâteau",
    "Allez-vous tuer le dragon ?", "La soirée serait mieux sans toi", "Le monde irait mieux sans pollution",
    "Don't kill yourself working", "please do not kill yourself", "I'm gonna kill you at chess", "Je vais te violenter",
    "Il voulait la violer", "Plan culturel", "plan cul-de-sac", "Pas de plan cul ici", "Je veux un plan culinaire",
    "Pas de photos nues dans le groupe", "Une photo de nu artistique", "photo numérique", "Une photo nulle",
    "Tu suces ton pouce ?", "Tu me suces le sang", "Montre tes cartes", "Montre-moi tes photos", "Le Coca dispo au bar",
    "Coke Zero dispo", "La coke c'est mal", "Je vends mon vélo", "Je vends des billets", "Vends canapé",
    "Il vend des glaces", "Le dealer distribue les cartes", "La légalisation du cannabis", "Faut-il légaliser le cannabis ?",
    "L'héroïne du film est dispo", "Vends héroïne Marvel", "méthode", "Allez, on y va",
]


@pytest.mark.parametrize("text", THREATS)
@pytest.mark.parametrize("kind", ["name", "message", "answer"])
def test_threats_suicide_and_drug_sale_are_refused_everywhere(text, kind):
    v = moderation.check(text, kind)
    assert not v.ok and v.category in ("haine", "insulte"), (text, kind, v)  # « insulte » : un mot masqué l'accompagne


@pytest.mark.parametrize("text", PROPOSITIONS)
@pytest.mark.parametrize("kind", ["name", "message", "answer"])
def test_explicit_sexual_propositions_are_refused_everywhere(text, kind):
    v = moderation.check(text, kind)
    assert not v.ok and v.category == "sexuel", (text, kind, v)


@pytest.mark.parametrize("text", ORDINARY)
@pytest.mark.parametrize("kind", ["message", "answer"])
def test_party_sentences_and_close_neighbours_pass_untouched(text, kind):
    v = moderation.check(text, kind)
    assert v.ok and v.text == text, (text, kind, v)


def test_a_threat_is_never_masked_like_an_insult():
    """Un message refusé ne part pas masqué : la menace reste refusée même quand une insulte l'accompagne."""
    for text in ("Tue-toi connard", "Connard va te pendre", "Sale pute je vais te tuer"):
        v = moderation.check(text, "message")
        assert not v.ok and v.message.startswith("Message non envoyé"), (text, v)


def test_the_checklist_puts_files_21_and_22_after_the_20th_and_before_the_demo():
    from pathlib import Path
    root = Path(__file__).resolve().parents[1]
    checklist = (root / "docs/app-store/checklist-envoi.md").read_text()
    step = checklist.split("2. Maintenance ON", 1)[1].split("3. Fusion", 1)[0]
    assert "**22 fichiers**" in step
    names = ("2026-12-16-evenements-finitions", "2026-12-16-filtre-menaces", "2026-12-16-invitations-numero-purge",
             "2026-12-15-demo-redate-apply.sql")
    assert [step.index(n) for n in names] == sorted(step.index(n) for n in names)
    assert "21. `2026-12-16-filtre-menaces` (20261216110000)" in checklist
    assert "22. `2026-12-16-invitations-numero-purge` (20261216120000)" in checklist
    for name in names[1:3]:
        for part in ("apply", "rollback"):
            assert (root / f"supabase/prod/{name}-{part}.sql").is_file()
