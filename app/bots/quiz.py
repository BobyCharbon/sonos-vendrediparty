"""Cerveau du Quiz (contrat : CONTRAT.md, SPEC-bots.md § 5.3, décision D4).

Tout vient de la vue de son téléphone : texte, thème, choix et difficulté `d` de la question affichée. Le bot retrouve la
bonne réponse dans la banque (quizbank, identifiant = texte + choix), jamais dans la réponse gardée par le serveur, puis
répond juste selon son niveau : 45 / 65 / 80 %, moins 10 points par cran de difficulté au-dessus de 1. Le moment de sa
réponse est tiré sur toute la question (jamais avant 1,5 s, ni avant 4 s et la moitié de la question en Rapidité, toujours avec au moins 1 s de marge).
Aucun joker, aucun arrêt aux Paliers : seulement `qans`.
"""
from ..quizbank import BY_ID, THEMES, qid

ACTIONS = {"qans"}
LEVELS = ("facile", "normal", "fort")
RIGHT = {"facile": 0.45, "normal": 0.65, "fort": 0.80}   # question facile (d = 1) ; −10 points par cran au-dessus
# Moment de la réponse, en part de la durée de la question (SPEC § 5.3).
SPAN = {"facile": (0.35, 0.95), "normal": (0.25, 0.85), "fort": (0.15, 0.70)}
FIRST = 1.5         # s : la question et ses choix finissent d'arriver à l'écran (animations rise / pop < 1 s)
SPEED_FIRST = 4.0   # s : Rapidité, jamais dans les 4 premières secondes…
SPEED_SHARE = 0.5   # … ni dans la première moitié de la question (relecture du 02.01 : 3 bots à partir de 3 s
                    # prenaient toutes les questions avant qu'un humain ait fini de lire les choix)
MARGIN = 2.0        # s : fin visée au plus tard à durée − 2 s (les téléphones lisent chaque seconde : ≥ 1 s de marge)
LAST = 1.0          # s : moins de 1 s restante, le bot ne répond plus (le temps s'écoule, comme pour un humain)
# Contre-la-montre : la durée affichée est celle de toute la partie ; chaque question a donc son propre rythme,
# tiré par niveau (secondes depuis l'arrivée de la question). Choix de l'agent : la spécification ne le fixe pas.
CHRONO_SECS = {"facile": (4.0, 9.0), "normal": (3.0, 7.0), "fort": (2.0, 5.0)}
_KEYS = {name: key for key, (name, _icon) in THEMES.items()}


def right_index(text: str, theme: str, choices: list) -> int | None:
    """Indice de la bonne réponse, retrouvée dans la banque à partir de ce que montre l'écran (None : inconnue)."""
    first = _KEYS.get(theme)
    keys = [first] if first else []
    keys += [k for k in THEMES if k != first]
    for key in keys:
        for i, a in enumerate(choices):
            if qid(key, text, a, [c for j, c in enumerate(choices) if j != i]) in BY_ID:
                return i
    return None


def chance(level: str, d) -> float:
    return max(0.0, RIGHT.get(level, RIGHT["normal"]) - 0.10 * (max(1, int(d or 1)) - 1))


def pace(view: dict) -> dict | None:
    # Question en cours (ou chacun à son rythme) : plusieurs bots peuvent répondre dans la même lecture.
    return {"gap": 0, "min_gap": 0, "batch": True} if view.get("phase") in ("q", "run") else None


def _choice(q: dict, ctx, roll: float, pick: float):
    """Indice choisi (juste selon le niveau) ; roll et pick sont tirés d'avance pour garder le même hasard."""
    choices = q.get("choices") or []
    cut = set(q.get("cut") or [])
    allowed = [i for i in range(len(choices)) if i not in cut] or list(range(len(choices)))
    good = right_index(q.get("text", ""), q.get("theme", ""), choices)
    if good is None:
        return allowed[int(pick * len(allowed)) % len(allowed)]
    if roll < chance(ctx.level, q.get("d")):
        return good
    wrong = [i for i in allowed if i != good] or [good]
    return wrong[int(pick * len(wrong)) % len(wrong)]


def decide(view: dict, ctx):
    phase = view.get("phase")
    v = view.get("quiz") or {}
    # Tirages dans un ordre fixe, avant tout branchement : même hasard à chaque rappel d'un même armement.
    frac, roll, pick = ctx.rng.random(), ctx.rng.random(), ctx.rng.random()
    mode = (v.get("settings") or {}).get("mode")
    if phase == "q":
        q = v.get("q") or {}
        if q.get("mine") is not None or q.get("locked") or q.get("out") or not q.get("choices"):
            return None
        dur, left = float(q.get("dur") or 0), float(q.get("left") or 0)
        secs = None
    elif phase == "run":
        me = v.get("me") or {}
        q = me.get("q") or {}
        if not q.get("choices") or me.get("done") or "between_in" in me:
            return None  # fini, ou bonne réponse des Paliers encore affichée (répondre serait refusé)
        if mode == "chrono":
            left = float(v.get("deadline_in") or 0)
            lo, hi = CHRONO_SECS.get(ctx.level, CHRONO_SECS["normal"])
            secs = max(FIRST, lo + frac * (hi - lo))
        else:
            dur, left = float(q.get("dur") or 0), float(q.get("left") or 0)
            secs = None
    else:
        return None
    if left < LAST:
        return None
    move = {"action": "qans", "amount": _choice(q, ctx, roll, pick), "guess": v.get("token", "")}
    if secs is not None:  # Contre-la-montre : depuis l'arrivée de cette question (chaque réponse réarme le bot)
        wait = secs - ctx.waited
        # Jamais raccourci en fin de partie (sinon réponses en rafale sous 1,5 s) : s'il resterait moins de 1 s, il laisse.
        return None if left - max(0.0, wait) < LAST else {**move, "wait": wait}
    lo, hi = SPAN.get(ctx.level, SPAN["normal"])
    first = max(SPEED_FIRST, SPEED_SHARE * dur) if mode == "speed" else FIRST
    # Tirage étalé DANS les bornes (jamais ramené sur un plancher : en Rapidité 8 s, 4 bots forts sur 10 répondaient pile à
    # 3,0 s, et le premier de la liste gagnait deux fois plus souvent que les autres).
    start = max(first, lo * dur)
    end = max(start, min(dur - MARGIN, hi * dur))
    return {**move, "wait": start + frac * (end - start) - (dur - left)}
