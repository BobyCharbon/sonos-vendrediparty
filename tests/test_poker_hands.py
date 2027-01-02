"""Poker : évaluateur de mains (SPEC § 5, § 18.1) : règles fines, libellés exacts, départage, invariance."""
import random

from app import poker_hands as H


def key(cards):
    return H.best(cards.split())[0]


def test_wheel_and_no_wrap_around_straight():
    assert H.label(key("AS 2D 3H 4C 5S KD QH")) == "Quinte au 5"
    assert key("QS KD AH 2C 3S 8D 9H")[1] == H.HIGH  # pas de quinte qui fait le tour
    assert H.label(key("AS 2D 3H 4C 5S 6D QH")) == "Quinte au 6"


def test_categories_and_fine_rules():
    assert key("AH KH QH JH 9H 2C 3D")[1] == H.FLUSH
    assert H.label(*H.best("AH KH QH JH 10H 2C 3D".split())) == "Quinte flush royale"
    assert key("9S 9D 9H 5C 5S 5D 2H")[1] == H.FULL  # deux brelans = full
    k = key("KS KD 7H 7C 4S 4D AH")  # trois paires : les deux plus hautes, kicker As
    assert k[1] == H.TWO_PAIR and k[2:] == (13, 7, 14)
    assert key("9S 9D 9H 9C AS 2D 3H") > key("9S 9D 9H 9C KS 2D 3H")  # carré au tableau : le kicker décide
    assert key("AS KD 2H 3C 7S 8D JH") == key("AH KC 2D 3S 7C 8H JD")  # égalité, symboles ignorés


def test_exact_labels():
    lab = lambda c: H.label(*H.best(c.split()))
    assert lab("AS AD 2H 3C 7S") == "Paire d'As"
    assert lab("8S 8D 2H 3C 7S") == "Paire de 8"
    assert lab("KS KD 2H 3C 7S") == "Paire de Rois"
    assert lab("9S 9D 9H 9C 7S") == "Carré de 9"
    assert lab("KS KD KH 7C 7S") == "Full aux Rois par les 7"
    assert lab("2H 7H 9H JH KH") == "Couleur à cœur"
    assert lab("KS KD 7H 7C 2S") == "Double paire : Rois et 7"
    assert lab("AS AD AH 7C 2S") == "Brelan d'As"
    assert lab("10S JD QH KC AS") == "Quinte à l'As"
    assert lab("8S 9D 10H JC QS") == "Quinte à la Dame"
    assert lab("5H 6H 7H 8H 9H") == "Quinte flush au 9"
    assert lab("AS 9D 7H 4C 2S") == "Hauteur As"


def test_preflop_and_made_line():
    assert H.label_preflop(["JS", "JD"]) == "Paire de Valets en main"
    assert H.label_preflop(["AS", "KS"]) == "As et Roi ♠"
    assert H.label_preflop(["7D", "9C"]) == "9 et 7"
    assert H.made(["2C", "3D"], ["5S", "6S", "7S", "8S", "9S"])["label"].endswith("· à tous")
    assert H.made(["AC", "KD"], ["8S", "8H", "2C"])["label"] == "Paire de 8 · au tableau"


def test_omaha_two_plus_three():
    board = "AH KH QH 2H 7C".split()
    k, five = H.best_omaha("3H 9S 9D 4C".split(), board)  # un seul cœur en main : pas de couleur
    assert k[1] != H.FLUSH
    k, _ = H.best_omaha("5S 6D 8C JS".split(), "9S 9D 9H 9C 2S".split())  # carré au tableau ≠ carré
    assert k[1] != H.QUADS
    assert H.made("3H 9S 9D 4C".split(), board, omaha=True)["label"].endswith("2 + 3 !")


def test_why_explains_the_win():
    assert H.why(key("KS KD KH 9C 2S"), key("AS 9D 7H 4C 2S")) == {"by": "category", "win": "Brelan", "lose": "Carte haute"}
    assert H.why(key("KS KD KH 9C 2S"), key("9S 9D 9H AC 2S"))["by"] == "rank"
    assert H.why(key("KS KD AH 9C 2S"), key("KH KC QH 9D 2C")) == {"by": "kicker", "win": "As", "lose": "Dame"}


def test_outs_count_each_card_once():
    o = H.outs(["8H", "9H"], ["10H", "JC", "2H"])  # couleur + quinte ouverte : 15, jamais 17
    assert o == {"kind": "both", "n": 15}
    assert H.outs(["7C", "7D"], ["KS", "2H", "9D"]) == {"kind": "trips", "n": 2}


def test_invariant_to_shuffling_and_suit_renaming():
    rng = random.Random(5)
    deck = H.deck()
    swap = dict(zip("CDHS", "SHDC"))
    for _ in range(3000):
        hand = rng.sample(deck, 7)
        k = H.best(hand)[0]
        assert H.best(rng.sample(hand, 7))[0] == k
        assert H.best([c[:-1] + swap[c[-1]] for c in hand])[0] == k
