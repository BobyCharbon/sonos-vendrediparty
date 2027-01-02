import os
import tempfile

# Avant l'import de app.main : données isolées et code admin connu.
os.environ["DATA_DIR"] = tempfile.mkdtemp()
os.environ["ADMIN_PIN"] = "9999"
# Discussions testées allumées, comme sur le site de test (en production elles sont absentes : test_discussions_flag.py).
os.environ.setdefault("DISCUSSIONS_ENABLED", "1")
# Compagnon (Zicou) testé allumé, comme sur le site de test (en production il est éteint : tests/test_compagnon_flag.py).
os.environ.setdefault("COMPAGNON_ENABLED", "1")
# Agenda et Pronos testés allumés, comme sur le site de test (gardés en test le 19.11 : tests/test_apps_flag.py).
os.environ.setdefault("AGENDA_ENABLED", "1")
os.environ.setdefault("PRONOS_ENABLED", "1")
# Souvenirs et couverture testés allumés, comme sur le site de test (26.11 : tests/test_apps_flag.py).
os.environ.setdefault("SOUVENIRS_ENABLED", "1")
os.environ.setdefault("COVERS_ENABLED", "1")
# Compte progressivement obligatoire (app/guest_gate.py) : sans limite dans les tests qui ne le testent pas (les
# tests du palier posent leurs réglages eux-mêmes ; en production : 3 parties et 3 titres par défaut).
os.environ.setdefault("GUEST_GAMES_BEFORE_ACCOUNT", "1000")
os.environ.setdefault("GUEST_TRACKS_PER_PARTY", "1000")


import pytest  # noqa: E402


@pytest.fixture(autouse=True, scope="session")
def no_real_sonos_watch():
    """Chaque `with TestClient(main.app)` démarre la boucle watch_sonos, qui cherche les VRAIES enceintes du réseau
    (soco.discover, minuté par time.time()). Un test qui fige time.time (session admin de 30 jours…) la faisait tourner
    sans fin en gardant le verrou de l'état Sonos : la suite restait bloquée (14.11). Les tests ne parlent jamais au
    vrai Sonos : la boucle ne fait rien ici (les tests du Sonos appellent snapshot() eux-mêmes, avec un faux)."""
    from app import main
    main.watch_sonos = lambda: None
    yield


@pytest.fixture(autouse=True)
def fresh_game_creations(monkeypatch):
    """Les clients partagent une adresse. Le quota de création s'applique à l'intérieur de chaque test."""
    from app import main
    monkeypatch.setattr(main, "_game_creations", {})


@pytest.fixture(autouse=True)
def fresh_pin_limiters():
    """Les verrous des codes PIN (admin, invité) sont des objets du module : sans remise à zéro, les échecs voulus d'un
    test bloquaient les connexions des suivants (429 dans la CI, plus rapide et dans un autre ordre, 28.11)."""
    from app import main
    for lim in (main.admin_limiter, main.guest_limiter):
        lim.__init__(lim.per_ip, lim.ip_lock, lim.global_max, lim.global_window, lim.global_lock, lim.cooldown)
    yield


@pytest.fixture
def store_doors_open(monkeypatch):
    """Version 1.0 de l'app App Store (16.12) : ni Jeux ni Musique, porte fermée par store_app.GAMES_IN_APP /
    MUSIC_IN_APP. Le code des jeux et de la Musique « en mode App Store » reste en place, dormant : les tests qui le
    vérifient (filtres, jeux cachés, prénoms, gorgées, hôte natif…) rouvrent la porte, comme le fera une mise à jour
    décrite à Apple. La porte fermée elle-même : tests/test_store_sans_jeux_ni_musique.py."""
    from app import store_app
    monkeypatch.setattr(store_app, "GAMES_IN_APP", True)
    monkeypatch.setattr(store_app, "MUSIC_IN_APP", True)
    yield


@pytest.fixture
def store_feedback_open(monkeypatch):
    """« Ton avis » est sorti de l'app App Store et de sa BETA (décision de l'admin du 16.12) : store_app.FEEDBACK_IN_APP
    ferme ses routes à l'app. L'écran natif reste compilé dans la BETA locale : les tests de ce chemin rouvrent la porte.
    La porte fermée elle-même : tests/test_store_sans_partage_amis_avis.py."""
    from app import store_app
    monkeypatch.setattr(store_app, "FEEDBACK_IN_APP", True)
    yield
