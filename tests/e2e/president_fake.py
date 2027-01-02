"""Président : tables FIXES pour les tests d'écran (vrai navigateur, vraie page). La partie est créée pour de vrai
(salle, joueurs, distribution), puis la réponse du serveur est remplacée par une table choisie : mêmes cartes, même
pli, même tour à chaque essai (avant, la donne au hasard rendait les tests d'écran parfois rouges)."""
import httpx
from app.president import RANKS, _combo, _label, card_view, rank
from tests.e2e.helpers import Phone, wait_state

NAMES = ['Rababababat', 'Sussomax', 'Djibrile', 'Al', 'Bob']
# 18 cartes, triées comme le serveur (jokers en premier, puis du 3 au 2).
HAND18 = ['JK1', '3H', '4C', '4S', '5D', '6H', '7C', '8S', '9H', '9S', '10D', 'JC', 'QH', 'KS', 'KH', 'AC', '2D', '2S']


def cards(ids):
    return [card_view(c) for c in ids]


def seat(pid, name, count, **extra):
    return {'pid': pid, 'name': name, 'count': count, 'dunce': False, 'away': False, 'me': False, 'turn': False,
            'passed': False, 'place': None, 'departed': False, 'role': None, 'points': 0, 'did': None, **extra}


def table(hand, others, *, turn='me', pile=None, by='p1', family=None, locked=False, hint=None, ahead=False,
          notice='', turn_secs=0, trick=4, me=None, closed=None):
    """La vue du serveur (president.view) pour Alice : others = [(nom, nombre de cartes, champs du siège), …]."""
    hand = list(hand)
    seats = [seat('me', 'Alice', len(hand), me=True, turn=turn == 'me', **(me or {}))]
    for i, (name, count, *extra) in enumerate(others, 1):
        seats.append(seat(f'p{i}', name, count, turn=turn == f'p{i}', **(extra[0] if extra else {})))
    if pile:
        value = next((rank(c) for c in pile if not c.startswith('JK')), 0)
        pile_v = {'cards': cards(pile), 'rank': RANKS[value], 'value': value, 'name': next(s['name'] for s in seats if s['pid'] == by),
                  'family': family or len(pile), 'label': _label(value), 'combo': _combo(value, len(pile)), 'locked': locked}
        trail = [{'name': pile_v['name'], 'pid': by, 'cards': cards(pile), 'rank': RANKS[value]}]
    else:
        pile_v, trail = None, []
    return {'seats': seats, 'hand': cards(hand), 'turn': turn, 'my_turn': turn == 'me', 'pile': pile_v, 'token': 'fixe:1',
            'trick': trick, 'trail': trail, 'swap': None, 'closed': closed, 'notice': notice, 'exchange': None, 'ahead': ahead,
            'turn_secs': turn_secs, 'hint': hint, 'ranking': []}


class Fixed:
    """Remplace la partie vue par la page (lectures seulement ; les actions vont au vrai serveur)."""

    def __init__(self, phone: Phone, code: str, offline=False):
        """offline : les actions ne partent pas au serveur ; « Passer en avance » coche / décoche la table fixe."""
        self.phone, self.code, self.view, self.offline, self.last, self.phase = phone, code, None, offline, None, 'play'
        phone.page.route(f'**/api/games/{code}?*', self._handle)
        phone.page.route(f'**/api/games/{code}', self._handle)  # réponse d'une action : la même table fixe

    def _handle(self, route):
        try:
            self._answer(route)
        except Exception as e:  # contexte du test déjà fermé pendant une lecture en vol (`-n 3` : TargetClosedError)
            if 'closed' not in str(e).lower() and 'disposed' not in str(e).lower():
                raise

    def _answer(self, route):
        if self.view is None:
            return route.continue_()
        if self.offline and route.request.method == 'POST' and self.last:
            body = route.request.post_data_json or {}
            if body.get('action') == 'prahead':
                self.view = {**self.view, 'ahead': body.get('guess') == 'on', 'token': self.view['token'] + 'a'}
            return route.fulfill(json={**self.last, 'phase': self.phase, 'president': self.view})
        resp = route.fetch()
        try:
            data = resp.json()
        except Exception:
            return route.fulfill(response=resp)
        if isinstance(data, dict) and data.get('type') == 'president':
            self.last = data
            data = {**data, 'phase': self.phase, 'president': self.view}
        route.fulfill(response=resp, json=data)

    def show(self, view, wait=1500, phase='play'):
        self.phase = phase
        self.shown = getattr(self, 'shown', 0) + 1
        self.view = {**view, 'token': f'fixe:{self.shown}'}
        self.phone.page.evaluate('refreshGame()')  # relue tout de suite (le serveur, lui, n'a rien de neuf à signaler)
        self.phone.page.wait_for_timeout(wait)


def start(browser, server, players, size=None):
    """Vraie partie à `players` joueurs (Alice anime, les autres rejoignent par l'API), distribuée."""
    host = Phone(browser, server, 'Alice')
    if size:
        host.page.set_viewport_size({'width': size[0], 'height': size[1]})
    code = host.create('president')
    others = [(f'e2e-bot{i}-{code}', name) for i, name in enumerate(NAMES[:players - 1])]
    for gid, name in others:
        r = httpx.post(f'{server.url}/api/games/{code}', json={'guest_id': gid, 'name': name, 'action': 'join'}, timeout=10)
        assert r.status_code == 200, r.text
    wait_state(host, lambda g: len(g['players']) == players)
    host.tap('[data-gact="start"]')
    wait_state(host, lambda g: g['phase'] == 'play')
    host.page.evaluate("localStorage.setItem('vp-away-tip', '1')")  # bulle « Je me lève » déjà vue
    host.page.wait_for_timeout(1600)  # distribution animée passée
    return host, code, others
