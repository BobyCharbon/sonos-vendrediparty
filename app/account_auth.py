"""Connexion native (app iOS) : code SMS, session, déconnexion et suppression du compte, sans passer par la page.
La session obtenue est la même que celle du module Événements (supabase-js) : l'app la range là où la page la lit
(storage_key dans le localStorage du site), si bien que la page, les jeux et les Réglages natifs partagent le compte."""
import contextlib
import logging
import re
import time
from urllib.parse import urlparse

from . import accounts as accounts_mod
from .accounts import AccountError, Accounts

log = logging.getLogger(__name__)
E164 = re.compile(r"^\+[1-9]\d{7,14}$")
CONFIRM_DELETE = "SUPPRIMER"


def storage_key() -> str:
    """Clé de la session dans le localStorage du site, comme supabase-js : sb-<projet>-auth-token."""
    host = urlparse(accounts_mod.SUPABASE_URL).hostname or ""
    return f"sb-{host.split('.')[0]}-auth-token"


def _message(r, fallback: str) -> str:
    try:
        data = r.json()
    except ValueError:
        return fallback
    text = str(data.get("msg") or data.get("message") or data.get("error_description") or "")
    return text or fallback


class AccountAuth:
    def __init__(self, accounts: Accounts):
        self.accounts = accounts

    def _auth(self, method: str, path: str, **kw):
        # Avant connexion, la clé publique sert aussi de jeton (comme supabase-js).
        return self.accounts._get(method, path, accounts_mod.SUPABASE_ANON_KEY, **kw)

    def send_code(self, phone: str) -> None:
        if not E164.match(phone):
            raise AccountError("Numéro invalide : vérifie le pays et le numéro.")
        r = self._auth("POST", "/auth/v1/otp", json={"phone": phone})
        if r.status_code == 429:
            raise AccountError("Trop de codes demandés : attends une minute puis réessaie.")
        if r.status_code not in (200, 204):
            raise AccountError(_message(r, "Le code n'a pas pu être envoyé. Réessaie dans un instant."))

    def verify(self, phone: str, code: str, note: bool = True) -> dict:
        """Code reçu → session (jetons + compte) et la clé où la page la range. note : l'origine de l'inscription est
        notée (faux pour l'app App Store : mesure absente de sa fiche App Privacy, tour 1 de contrôle de la 1.0)."""
        if not E164.match(phone) or not re.fullmatch(r"\d{6}", code):
            raise AccountError("Code incorrect ou expiré")
        r = self._auth("POST", "/auth/v1/verify", json={"type": "sms", "phone": phone, "token": code})
        session = r.json() if r.status_code == 200 else None
        if not isinstance(session, dict) or not session.get("access_token"):
            raise AccountError("Code incorrect ou expiré")
        if not session.get("expires_at"):
            session["expires_at"] = int(time.time()) + int(session.get("expires_in") or 3600)
        # Origine des inscriptions (22.11) : la base note « app iPhone » pour un compte de moins de 24 h ; sans effet sinon.
        # Jamais bloquant : la connexion réussit même si la note échoue.
        if note:
            with contextlib.suppress(Exception):
                self.accounts._get("POST", "/rest/v1/rpc/note_signup", session["access_token"], json={"platform": "ios"})
        return {"session": session, "storage_key": storage_key()}

    def sign_out(self, token: str) -> None:
        """Ferme la session de cet appareil (les autres appareils restent connectés). Déjà expirée : rien à faire."""
        self.accounts.forget(token)
        try:
            self.accounts._get("POST", "/auth/v1/logout?scope=local", token)
        except AccountError:
            pass  # hors ligne : l'app oublie quand même la session ; elle expirera d'elle-même

    def delete_account(self, token: str, confirm: str) -> None:
        if confirm.strip() != CONFIRM_DELETE:
            raise AccountError(f"Écris {CONFIRM_DELETE} pour confirmer.")
        uid = self.accounts._uid(token)
        photos = self._own_photos(uid, token)
        r = self.accounts._get("POST", "/rest/v1/rpc/delete_my_account", token, json={})
        if r.status_code not in (200, 204):
            if "last_admin" in r.text:
                raise AccountError("Tu es le dernier administrateur : désigne d'abord un autre administrateur actif dans Membres.")
            raise AccountError("La suppression de ton compte a été refusée par le serveur. Réessaie plus tard ou écris à support@vendrediparty.ch.")
        # Les fichiers du Storage ne suivent pas la cascade de la base : ses photos de profil partent aussi (5.1.1(v)).
        if photos:
            self._remove_photos_for_good(uid, photos, token)
        self.sign_out(token)

    def _remove_photos_for_good(self, uid: str, photos: list[str], token: str) -> None:
        """Filet (contrôle Apple tour 7) : l'effacement est vérifié (réponse du Storage) et réessayé 3 fois ; un échec n'est
        plus avalé en silence, il est journalisé avec le dossier à vider à la main."""
        for attempt in range(3):
            try:
                r = self.accounts._get("DELETE", f"/storage/v1/object/{accounts_mod.PROFILE_PHOTOS}", token, json={"prefixes": photos})
                # Le Storage répond 200 même quand il n'efface rien (règle d'accès) : on compte ce qu'il a vraiment effacé.
                gone = r.json() if r.status_code == 200 else None
                if isinstance(gone, list) and {g.get("name") for g in gone if isinstance(g, dict)} >= set(photos):
                    return
            except AccountError:
                pass
            time.sleep(0.5 * (attempt + 1))
        log.warning("Photos de profil d'un compte supprimé non effacées : %s/%s/ à vider", accounts_mod.PROFILE_PHOTOS, uid)

    def _own_photos(self, uid: str, token: str) -> list[str]:
        """Photos de profil du compte (dossier <uid>/ du Storage), lues avant la suppression ; aucune lisible : []."""
        try:
            r = self.accounts._get("POST", f"/storage/v1/object/list/{accounts_mod.PROFILE_PHOTOS}", token,
                                   json={"prefix": uid, "limit": 1000, "offset": 0})
            rows = r.json() if r.status_code == 200 else []
        except (AccountError, ValueError):
            return []
        return [f"{uid}/{row['name']}" for row in rows if isinstance(row, dict) and row.get("name")]
