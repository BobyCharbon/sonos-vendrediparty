import { Linking, Platform } from 'react-native';

import { friendlyError } from './errors';
import { formatShort } from './format';
import { isTermsError } from './moderation';
import { supabase } from './supabase';
import type { GuestGroupCard } from './guestGroup';
import type { RsvpStatus } from './types';

const shortDate = (iso: string | null) => formatShort(iso).toLowerCase();

/**
 * Invitations v2 (bêta, migration 20261105200000) : carte « Invités » de l'organisateur, feuille « Inviter », carte
 * d'invitation lisible sans compte. La base vérifie chaque droit (organisateurs seulement, une relance par jour…).
 */

export type GuestSource = 'vip' | 'group' | 'person' | 'link' | 'public';
export type Guest = {
  id: string; name: string; avatar_url: string | null; status: RsvpStatus | null; waitlisted: boolean; plus_ones: number;
  source: GuestSource; group: string | null; invited_by: string | null; invited_by_id: string | null; link_label: string | null; link_token: string | null;
  has_app: boolean; light: boolean; nudged_today: boolean; removable: boolean;
  /** 17.11 : dans le groupe des invités de l'événement (badge 👥 de la carte de l'organisateur). */
  in_group?: boolean;
  /** Sondage de dates : a voté pour au moins une date ; poll : la liste est celle d'un sondage (08.11). */
  voted?: boolean; poll?: boolean;
};
export type LinkState = 'pending' | 'opened' | 'full' | 'expired' | 'revoked';
export type SentLink = {
  token: string; label: string | null; max_uses: number; uses: number; created_at: string; expires_at: string;
  opened_at: string | null; state: LinkState; version: number; created_by: string | null; created_by_id: string | null;
  /** Vue d'un invité : name (et id) vides, seul le nombre de réponses compte. */
  nudged_today: boolean; arrivals: Arrival[];
};
/** request (12.11) : arrivée par le lien d'un invité, en attente de l'accord de l'organisateur, ou pas acceptée. */
export type Arrival = { id: string | null; name: string | null; status: RsvpStatus | null; request?: 'pending' | 'refused' | null };
/** Demande à accepter (12.11) : personne arrivée par le lien d'un invité sur un événement sans lien public. */
export type JoinRequest = {
  id: string; name: string; avatar_url: string | null; answer: RsvpStatus | 'poll'; created_at: string;
  invited_by: string | null; invited_by_id: string | null; link_label: string | null;
};
export type GuestCounts = Record<Exclude<GuestFilter, 'all'>, number> & { total: number };
export type GuestList = {
  vip: boolean; public: boolean; vip_name: string | null; poll?: boolean;
  /** Vue d'un invité (avis 83ebee37aa0f, 11.11) : les chiffres seulement (people vide), ses liens à lui, sans nom. */
  guest?: boolean; counts?: GuestCounts;
  groups: { id: string; name: string; members: number }[];
  people: Guest[]; links: SentLink[];
  /** Organisateur : personnes qui attendent son accord (base plus ancienne : absent). */
  requests?: JoinRequest[];
  /** 17.11 : groupe proposé aux invités (« Réunir les invités dans un groupe »), ou null. */
  guest_group?: GuestGroupCard | null;
  /** 26.11 : présences notées à la main sans compte (organisation : nombres par réponse ; base plus ancienne : absent). */
  manual?: { yes: number; maybe: number; no: number };
};

/** Filtres de la carte : réponses, pas encore répondu, lien pas encore ouvert. */
export type GuestFilter = 'all' | RsvpStatus | 'none' | 'unopened';

/** Lien « pour une personne » sans réponse : compte comme une personne (ouvert → pas répondu, sinon pas ouvert). */
function waitingLinks(list: GuestList) {
  return list.links.filter((l) => l.max_uses === 1 && (l.state === 'pending' || l.state === 'opened') && !l.arrivals.length);
}

export function guestCounts(list: GuestList): GuestCounts {
  if (list.counts) return list.counts;
  const count = (s: RsvpStatus) => list.people.filter((p) => p.status === s).length;
  const waiting = waitingLinks(list);
  const unopened = waiting.filter((l) => l.state === 'pending').length;
  const none = list.people.filter((p) => !p.status).length + waiting.length - unopened;
  const m = list.poll ? { yes: 0, maybe: 0, no: 0 } : list.manual ?? { yes: 0, maybe: 0, no: 0 };
  return { yes: count('yes') + m.yes, maybe: count('maybe') + m.maybe, no: count('no') + m.no, none, unopened,
    total: list.people.length + waiting.length + m.yes + m.maybe + m.no };
}

export function filterGuests(list: GuestList, filter: GuestFilter): Guest[] {
  if (filter === 'all') return list.people;
  if (filter === 'unopened') return [];
  return list.people.filter((p) => (filter === 'none' ? !p.status : p.status === filter));
}

/** Liens à montrer pour un filtre : tous (« Tous »), ceux sans réponse (« Pas répondu », « Lien pas ouvert »). */
export function filterLinks(list: GuestList, filter: GuestFilter): SentLink[] {
  if (filter === 'all') return list.links;
  const waiting = waitingLinks(list);
  if (filter === 'unopened') return waiting.filter((l) => l.state === 'pending');
  if (filter === 'none') return waiting.filter((l) => l.state === 'opened');
  return [];
}

/** « Vendredi Party + 3 invités », la règle en une phrase. */
export function ruleSentence(list: Pick<GuestList, 'vip' | 'public' | 'vip_name' | 'groups' | 'people'>): string {
  const groups = [...(list.vip ? [list.vip_name || 'Vendredi Party'] : []), ...list.groups.map((g) => g.name)];
  const extra = list.people.filter((p) => p.source === 'person' || p.source === 'link').length;
  const head = list.public ? 'Tout Party et le lien public' : groups.length ? groups.join(' + ') : 'Sur invitation';
  return extra ? `${head} + ${extra} ${extra > 1 ? 'invités' : 'invité'}` : head;
}

/** D'où vient la personne, en mots simples : « Ajoutée par toi », « Par le lien « Léa » · invitée par Ludo »… */
export function guestOrigin(p: Guest, me: string): string {
  const by = p.invited_by_id === me ? 'toi' : p.invited_by?.trim() || null;
  if (p.source === 'vip' || p.source === 'group') return `Avec le groupe ${p.group ?? ''}`.trim();
  if (p.source === 'public') return 'A répondu au lien public';
  if (p.source === 'link') {
    const link = p.link_label ? `Par le lien « ${p.link_label} »` : 'Par le lien';
    return by ? `${link} · de ${by}` : link;
  }
  return by ? `Ajouté par ${by}` : 'Ajouté un par un';
}

export const statusWords: Record<RsvpStatus, string> = { yes: 'Vient', maybe: 'Peut-être', no: 'Absent' };

/** Lien « Plusieurs » sans limite de places (la base enregistre 10000 places, 11.11.2026). */
export const UNLIMITED_SEATS = 0;
export const unlimited = (seats: number | null | undefined): boolean => (seats ?? 0) > 50;

/** Suivi d'un lien en une ligne : « Pas encore ouvert », « Ouvert · pas de réponse », « 2 sur 10 places »… */
export function linkLine(l: SentLink): string {
  if (l.state === 'revoked') return 'Arrêté';
  if (l.max_uses > 1) {
    const places = unlimited(l.max_uses) ? `${l.uses} ${l.uses > 1 ? 'personnes' : 'personne'} · sans limite` : `${l.uses} sur ${l.max_uses} places`;
    const waiting = l.arrivals.filter((a) => a.request === 'pending').length;
    const line = l.state === 'expired' ? `${places} · terminé` : `${places} · jusqu’au ${shortDate(l.expires_at)}`;
    return waiting ? `${line} · ${waiting} en attente d’accord` : line;
  }
  const first = l.arrivals[0];
  if (first?.request === 'pending') return `${first.name ?? 'Une personne'} attend l’accord de l’organisateur`;
  if (first?.request === 'refused') return `${first.name ? `${first.name} · ` : ''}demande refusée par l’organisateur`;
  if (first) return `${first.name ?? 'Une personne'} a répondu${first.status ? ` « ${statusWords[first.status]} »` : ''}`;
  if (l.state === 'expired') return 'Plus valable · jamais utilisé';
  if (l.state === 'opened') return `Ouvert ${shortDate(l.opened_at)} · pas encore de réponse`;
  return `Envoyé ${shortDate(l.created_at)} · pas encore ouvert`;
}

/** Titre d'un lien de la carte « Invités ». */
export function linkTitle(l: SentLink): string {
  const title = l.label ? `Lien pour ${l.label}` : l.max_uses > 1 ? 'Lien pour plusieurs' : 'Lien pour une personne';
  return l.state === 'revoked' ? `${title} (arrêté)` : title;
}

/** Nom lu par VoiceOver pour chaque lien : distinct même quand plusieurs liens ont le même titre (« Relancer Lien pour
 * plusieurs » ×3 ne disait pas lequel). Les homonymes sont numérotés, du plus ancien au plus récent, avec leurs places. */
export function linkSpokenNames(links: SentLink[]): Map<string, string> {
  const byTitle = new Map<string, SentLink[]>();
  for (const l of links) byTitle.set(linkTitle(l), [...(byTitle.get(linkTitle(l)) ?? []), l]);
  const names = new Map<string, string>();
  for (const [title, same] of byTitle) {
    const ordered = [...same].sort((a, b) => a.created_at.localeCompare(b.created_at) || a.token.localeCompare(b.token));
    ordered.forEach((l, i) => {
      if (ordered.length === 1) return names.set(l.token, title);
      const places = unlimited(l.max_uses) ? ', sans limite' : l.max_uses > 1 ? `, ${l.max_uses} places` : '';
      names.set(l.token, `${title} n° ${i + 1}${places}, envoyé ${shortDate(l.created_at)}`);
    });
  }
  return names;
}

export function inviteLinkUrl(token: string): string {
  // EXPO_PUBLIC_QR_ORIGIN : seulement pour les visuels App Store (module construit en local, page servie par 127.0.0.1),
  // comme le QR du billet (TicketCard) ; jamais définie pour le site ni l'app.
  const origin = process.env.EXPO_PUBLIC_QR_ORIGIN
    || (typeof location !== 'undefined' ? location.origin : 'https://party.bobycharbon.ch');
  return `${origin}/events/invite/${token}`;
}

/** Le message prêt à envoyer (le lien seul suffit : l'aperçu montre l'événement). */
export function inviteMessage(opts: { name?: string | null; host: string; title: string; when: string | null; url: string; nudge?: boolean }): string {
  const hello = opts.name?.trim() ? `Salut ${opts.name.trim()} !` : 'Salut !';
  const what = `« ${opts.title} »${opts.when ? `, ${opts.when}` : ''}`;
  const body = opts.nudge ? `Petit rappel : tu viens à ${what} ?` : `${opts.host} t’invite à ${what}.`;
  return `${hello} ${body} Réponds ici, sans app : ${opts.url}`;
}

/** Feuille de partage du téléphone (iOS, Android) ; ailleurs, copie. Renvoie ce qui s'est passé. */
export async function shareInvite(text: string, url: string, title: string): Promise<'shared' | 'copied' | 'cancelled' | 'failed'> {
  if (Platform.OS === 'web' && typeof navigator !== 'undefined' && 'share' in navigator) {
    try {
      await navigator.share({ title, text: text.replace(url, '').trim(), url });
      return 'shared';
    } catch (e) {
      if (e instanceof Error && e.name === 'AbortError') return 'cancelled';
    }
  }
  return (await copyText(text)) ? 'copied' : 'failed';
}

export async function copyText(text: string): Promise<boolean> {
  try {
    await navigator.clipboard.writeText(text);
    return true;
  } catch {
    return false;
  }
}

export function openWhatsApp(text: string) {
  void Linking.openURL(`https://wa.me/?text=${encodeURIComponent(text)}`);
}

export function openMessages(text: string) {
  // iOS lit « sms:&body= », Android « sms:?body= » : la forme « sms:?&body= » marche sur les deux.
  void Linking.openURL(`sms:?&body=${encodeURIComponent(text)}`);
}

const readable = (message: string | undefined, fallback: string) => (message ? friendlyError(message.replace(/^[a-z_]+: /, '')) : fallback);

async function call<T>(name: string, args: Record<string, unknown>, fallback: string): Promise<T> {
  const { data, error } = await supabase.rpc(name, args);
  // CGU exigées : on garde le code (« terms_required: … ») pour que l'écran ouvre la feuille des CGU puis réessaie.
  if (error) throw new Error(isTermsError(error.message) ? error.message : readable(error.message, fallback));
  return data as T;
}

export const fetchGuestList = (e: string) =>
  call<GuestList>('event_guest_list', { e }, 'La liste des invités n’a pas pu être lue.').then(checkGuestList).then(pollGuestList);

/** Réponse de la base vérifiée avant l'écran : une liste malformée ne doit jamais faire tomber la fiche. */
function checkGuestList(list: unknown): GuestList {
  const l = list as Partial<GuestList> | null;
  if (!l || typeof l !== 'object' || !Array.isArray(l.people) || !Array.isArray(l.links) || !Array.isArray(l.groups)
      || (l.requests != null && !Array.isArray(l.requests))) {
    throw new Error('La liste des invités n’a pas pu être lue.');
  }
  return l as GuestList;
}

/**
 * Sondage de dates (08.11) : répondre, c'est voter les dates. « A voté » tient la place de « vient » (mêmes comptes, mêmes
 * filtres, même relance) ; une ancienne réponse « je viens » donnée par un lien ne compte pas tant que la date n'est pas fixée.
 */
export function pollGuestList(list: GuestList): GuestList {
  if (!list.poll) return list;
  return { ...list, people: list.people.map((p) => ({ ...p, poll: true, status: p.voted ? 'yes' : null, waitlisted: false, plus_ones: 0 })) };
}
export const createInvite = (e: string, places: number, until: string | null, label: string | null) =>
  call<{ token: string; expires_at: string; max_uses: number; label: string | null }>(
    'create_event_invite', { e, places, until, label }, 'Le lien n’a pas pu être créé. Réessaie.');
/** announce : « Prévenir le groupe » pour les groupes ajoutés ICI seulement (event_groups.announce, migration 20261107100000). */
export const invitePeople = (e: string, people: string[], groups: string[], announce = false) =>
  call<{ people: number; groups: number }>('invite_people', { e, people, groups, ...(announce ? { announce } : {}) }, 'L’invitation n’a pas pu être envoyée.');
export const removeInvitee = (e: string, member: string) => call<null>('remove_invitee', { e, member }, 'La personne n’a pas pu être retirée.');
export const nudgeInvitees = (e: string, people: string[]) =>
  call<{ notified: number; skipped: number; share: string[] }>('nudge_invitees', { e, people }, 'La relance n’a pas pu partir.');
export const nudgeLink = (tok: string) => call<null>('nudge_invite_link', { tok }, 'La relance n’a pas pu partir.');
export const stopLink = (tok: string) => call<null>('revoke_invite_link', { tok }, 'Le lien n’a pas pu être arrêté.');
/** « À valider » (onglet Activité) : demandes de tous mes événements, organisateur ou co-organisateur (12.11). */
export type MyJoinRequest = JoinRequest & { event_id: string; title: string; starts_at: string | null; date_mode: 'fixed' | 'poll' };
export const fetchMyJoinRequests = () =>
  call<MyJoinRequest[] | null>('my_join_requests', {}, 'Les demandes à accepter ne se chargent pas.').then((r) => (Array.isArray(r) ? r : []));
/** Accepter ou refuser une personne invitée par un invité (12.11) ; renvoie la liste à jour. */
export const decideJoinRequest = (e: string, person: string, accept: boolean) =>
  call<GuestList>('decide_join_request', { e, person, accept }, 'Ta décision n’a pas pu être enregistrée. Réessaie.')
    .then(checkGuestList).then(pollGuestList);

/** Carte d'invitation (lisible sans compte). */
export type InviteCard = {
  state: LinkState | 'mine' | 'removed' | 'waiting' | 'refused'; version: number; label: string | null; places_left: number | null; inviter: string | null;
  title: string; status: 'published' | 'cancelled'; date_mode: 'fixed' | 'poll'; starts_at: string | null; ends_at: string | null;
  all_day: boolean; location_name: string | null; cover_url: string | null; description: string | null; allow_maybe: boolean;
  closed: boolean; going: number; going_names: string[]; mine: RsvpStatus | null; event_id: string | null;
  location_address: string | null; location_url: string | null; me_named: boolean;
  /** Sondage (10.11) : personnes qui ont voté au moins une date, et si mon profil est complet (base plus ancienne : absents). */
  voters?: number; voter_names?: string[]; me_complete?: boolean;
  /** Déjà invité autrement (event_id fourni) ; lien prévu pour plusieurs (même fermé). Base plus ancienne : absents. */
  already?: boolean; multi?: boolean;
  /** 12.11 : l'organisateur accepte chaque personne venue par ce lien (lien d'un invité, événement sans lien public). */
  approval?: boolean; host?: string | null;
  /** 17.11 : la case « Rejoindre aussi le groupe » à proposer (décochée), ou null. */
  guest_group?: GuestGroupCard | null;
  /** 26.11 : l'événement a un pot commun (dit sous « Je viens ! » ; base plus ancienne : absent). */
  pot_enabled?: boolean;
};
export type Accepted = {
  event_id: string; status: RsvpStatus | null; title: string; starts_at: string | null; ends_at: string | null; all_day: boolean;
  date_mode: string; location_name: string | null; location_address: string | null; location_url: string | null;
  description: string | null; waitlisted: boolean | null;
  /** 12.11 : demande envoyée, l'organisateur (host) doit accepter avant que la personne voie l'événement. */
  pending?: boolean; host?: string | null;
  /** 17.11 : case cochée → joined (ou pending, à l'accord de l'organisateur) ; décochée → declined. */
  guest_group?: { status: string; group: GuestGroupCard | null };
};

export const fetchInviteCard = (token: string, opened: boolean) =>
  call<InviteCard | null>('invite_preview', { token, opened }, 'L’invitation n’a pas pu être lue. Réessaie dans un instant.');
/** « poll » : sondage de dates, on rejoint l'événement sans « je viens » puis on vote les dates (08.11).
 * Profil complet exigé par la base (10.11) : plus de prénom envoyé ici, il vient de « Faisons connaissance ». */
export const acceptInvite = (token: string, answer: RsvpStatus | 'poll', joinGroup?: boolean) =>
  // Case « Rejoindre aussi le groupe » montrée : son état part AVEC la réponse (true / false), dans la même transaction.
  joinGroup === undefined
    ? call<Accepted>('accept_invite', { token, answer, first_name: null }, 'Ta réponse n’a pas pu être enregistrée. Réessaie.')
    : call<Accepted>('accept_invite_group', { token, answer, join_group: joinGroup }, 'Ta réponse n’a pas pu être enregistrée. Réessaie.');
