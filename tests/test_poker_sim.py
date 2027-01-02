"""Poker : parties au hasard (sur le modèle des 300 parties du Président). Après chaque coup et chaque tick : invariants
du § 8 (jetons conservés, aucun pot perdu, table jamais bloquée, aller-retour JSON), confidentialité de chaque vue
(joueur, couché, levé, spectateur, télé), et règles du bouton (personne ne paie la GB deux fois de suite sauf si tous les
servis venaient de la payer). La graine est dans le message en cas d'échec. POKER_SIM_HANDS=… pour une longue série."""
import os
import random

import pytest

from app import games, poker
from tests.poker_kit import Clock, gid, invariants, private_ok

CONFIGS = [(size, variant, fmt) for size in (2, 5, 7, 9) for variant in ("nlhe", "plo", "pine")
           for fmt in ("libre", "tournoi")]
HANDS = int(os.environ.get("POKER_SIM_HANDS", "2000"))


def bot(g, who, rng):
    s = g["poker"]
    me = poker.view(g, who)["me"]
    tok = poker._token(s)
    r = rng.random()
    if r < .15:
        poker.act(g, who, "fold", tok)
    elif me["can_check"]:
        if me["can_raise"] and r < .35:
            poker.act(g, who, "bet", tok, rng.choice(me["presets"])["to"])
        else:
            poker.act(g, who, "check", tok)
    elif me["can_raise"] and r < .3:
        lo, hi, u = me["min_to"], me["max_to"], s["unit"]
        to = hi if r < .05 else min(hi, lo + u * rng.randrange(0, 1 + max(0, (hi - lo) // u)))
        poker.act(g, who, "bet", tok, to)
    else:
        poker.act(g, who, "call", tok)


def event(g, rng, out, online):
    s = g["poker"]
    r = rng.random()
    players = [p["id"] for p in g["players"]]
    if r < .2 and players:
        p = rng.choice(players)
        games.set_away(g, p, p, not games.is_away(g, p))
        games.settle_away(g)
    elif r < .3 and players and len(players) > 2:
        p = rng.choice(players[1:])
        games.leave(g, p)
        out.append(p)
    elif r < .45 and out:
        p = out.pop(rng.randrange(len(out)))
        games.join(g, p, "Revenu")
    elif r < .6:
        free = [i for i, x in enumerate(s["seats"]) if not x["gid"]]
        spect = [p for p in players if poker._seat_of(s, p) is None]
        if free and spect:
            try:
                poker.sit(g, rng.choice(spect), rng.choice(free), rng.choice(["post", "wait"]))
            except poker.PokerError:
                pass
    elif r < .7:
        seated = [x["gid"] for x in s["seats"] if x["gid"] and games.player(g, x["gid"])]
        if seated:
            try:
                poker.rebuy(g, rng.choice(seated))
            except poker.PokerError:
                pass
    elif r < .8 and s["to_act"]:
        # Un joueur qui a quitté la table attend la fin de sa main en spectateur.
        cand = [x for x in poker._active(s) if x != s["to_act"] and not s["people"][x]["leaving"]]
        if cand:
            p = rng.choice(cand)
            opts = poker.view(g, p)["me"]["ahead_options"]
            if opts:
                o = rng.choice(opts)
                poker.ahead(g, p, o["kind"], poker.to_call(s, p), poker._token(s))
    elif r < .85 and s["street"] == "between":
        seated = [x["gid"] for x in s["seats"] if x["gid"]]
        free = [i for i, x in enumerate(s["seats"]) if not x["gid"]]
        if seated and free:
            try:
                poker.move(g, rng.choice(seated), rng.choice(free))
            except poker.PokerError:
                pass
    elif r < .9 and s["to_act"]:
        online.discard(s["to_act"]) if s["to_act"] in online else online.add(s["to_act"])


def run(seed, hands_wanted, monkeypatch):
    rng = random.Random(seed)
    size, variant, fmt = CONFIGS[seed % len(CONFIGS)]
    clock = Clock(monkeypatch)
    poker.RNG = random.Random(seed)
    n = rng.randint(2, size + 2)
    g = games.new_game("poker", host=gid(0), name="P0")
    for i in range(1, n):
        games.join(g, gid(i), f"P{i}")
    settings = {"variant": variant, "format": fmt}
    if fmt == "tournoi":
        settings.update(speed="fast", think=20, bank=0)
    poker.configure(g, settings)
    poker.seat_room(g)
    if size >= len([x for x in g["poker"]["seats"] if x["gid"]]):
        poker.configure(g, {"size": size})
    games.start(g)
    out, offline = [], set()
    online = lambda x: x not in offline
    hands, steps, last_bb, payers = 0, 0, None, set()
    readers = lambda: [p["id"] for p in g["players"]] + [""]
    while hands < hands_wanted and steps < hands_wanted * 60:
        steps += 1
        s = g["poker"]
        if g["phase"] == "end":
            games.restart(g)
            payers = set()
            # Une revanche ne commence pas tant que deux joueurs ne sont pas revenus.
            seated = [x["gid"] for x in g["poker"]["seats"] if x["gid"]]
            if len(seated) >= 2:
                if sum(not games.is_away(g, p) for p in seated) < 2:
                    with pytest.raises(poker.PokerError, match="2 joueurs"):
                        poker.start(g)
                    for p in seated:
                        games.set_away(g, p, p, False)
                poker.start(g)
            continue
        before = s["hand_no"]
        if s["street"] in ("idle", "between") and rng.random() < .03:
            poker.finish(g)  # « Terminer la partie » (table à l'arrêt, ou en cours de route)
            invariants(g)
            continue
        if s["to_act"] and rng.random() < .85 and not games.is_away(g, s["to_act"]):
            bot(g, s["to_act"], rng)
        elif s["street"] == "discard" and rng.random() < .5:
            p = next((x for x in poker._live(s) if x not in s["discarded"]), None)
            if p:
                poker.discard(g, p, rng.choice(s["hole"][p]), poker._token(s))
        elif rng.random() < .25:
            event(g, rng, out, offline)
        else:
            clock(rng.choice([0.5, 2, 5, 31, 70]))
            poker.tick(g, online)
        s = g["poker"]
        invariants(g)
        if g["phase"] == "play" and s["street"] == "idle":  # la table n'attend que s'il manque un 2e joueur servable
            assert len(poker._candidates(g, s)) < 2 or not s["dealt"], (seed, "table à l'arrêt sans raison")
        if s["hand_no"] != before and s["street"] not in ("idle",) and s["dealt"]:
            hands += 1
            bbg = poker._gid_at(s, s["bb_seat"])
            served = set(s["dealt"])
            assert bbg not in payers or served <= payers, (seed, "GB deux fois de suite")
            payers = set(s["prev_payers"])
        if steps % 3 == 0:
            for r in readers():
                private_ok(g, r)
    return hands


@pytest.mark.parametrize("seed", range(len(CONFIGS)))
def test_random_tables_keep_every_chip_and_every_secret(seed, monkeypatch):
    done = run(seed, max(20, HANDS // len(CONFIGS)), monkeypatch)
    assert done >= max(20, HANDS // len(CONFIGS)) // 2, (seed, done)
