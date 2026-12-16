import { useRef, useState } from 'react';
import { Modal, Pressable, StyleSheet, View } from 'react-native';

import { formatAnswerTime, formatLongDay, formatShort, formatTime, parseLocalDateTime, plural } from '@/lib/format';
import { enter, pressTransition, useChangedSinceMount } from '@/lib/motion';
import { refreshPending } from '@/lib/pending';
import { fetchAttendance } from '@/lib/attendance';
import { useQuery } from '@/lib/data';
import { friendlyError } from '@/lib/errors';
import { waitlistQueue, waitlistRank } from '@/lib/eventChecks';
import { useAuth } from '@/lib/auth';
import { openMiniProfile } from '@/lib/miniProfile';
import { dbMessage, useBlockedIds, type ReportTarget } from '@/lib/moderation';
import { fetchRsvpNotes, guestsLine, inEventPot, onWaitlist, potNotice, rsvpChoices, rsvpClosed, rsvpOptions, saveRsvp, totalPlusOnes, waitingPlusOnes } from '@/lib/rsvp';
import { noteToSend, othersNotes } from '@/lib/rsvpNote';
import { supabase } from '@/lib/supabase';
import { colors, font, radius } from '@/lib/theme';
import type { BringItem, DateOption, DateVote, DateVoteRow, EventRow, Poll, PollOption, Rsvp, RsvpStatus } from '@/lib/types';
import { UNLIMITED_PLUS_ONES } from '@/lib/types';

import { ValidateDates } from './ValidateDates';
import { GuestGroupCheck, GuestGroupJoin } from './GuestGroup';
import { fetchEventGuestGroup, setGuestGroupChoice } from '@/lib/guestGroup';
import { SharedBringRow } from './BringShared';
import { DateTimeField } from './DateTimeField';
import { SheetBackdrop } from './SheetGesture';
import { LinkedText } from './LinkedText';
import { ReportSheet } from './ReportSheet';
import { RsvpButtons } from './RsvpButtons';
import { PotPaymentToggle } from './PotPaymentToggle';
import { termsLater, useTermsGate } from './TermsSheet';
import { Avatar, Button, ConfirmButton, Chip, ErrorText, Input, Meter, Reveal, s, Section, T } from './ui';
import { NameLinks, type NamedPerson } from './NameLinks';

type Names = Map<string, string>;
/** Nombre de personnes sans compte par réponse (jamais leurs noms). */
export type Unnamed = { yes: number; maybe: number };
const NO_EXTRA: Unnamed = { yes: 0, maybe: 0 };
/** Choix de sondage tel que la base le rend (`poll_options(*)`) : son auteur sert à « Signaler ». */
type OptionRow = PollOption & { created_by?: string | null };

const voteLabel: Record<DateVote, string> = { yes: 'Oui', if_needed: 'Si besoin', no: 'Non' };
const voteColor: Record<DateVote, string> = { yes: colors.accent, if_needed: colors.lavender, no: colors.coral };

/**
 * Votes affichés tout de suite : le choix touché remplace la valeur de la base jusqu’à ce que la base rechargée
 * dise la même chose (ou qu’une erreur l’annule). Clé : l’option votée.
 */
function useInstantChoices<V>(server: (id: string) => V) {
  const [local, setLocal] = useState<Record<string, V>>({});
  const settled = Object.keys(local).filter((id) => Object.is(local[id], server(id)));
  if (settled.length) setLocal((prev) => Object.fromEntries(Object.entries(prev).filter(([id]) => !settled.includes(id))));
  return {
    value: (id: string) => (id in local ? local[id] : server(id)),
    set: (changes: Record<string, V>) => setLocal((prev) => ({ ...prev, ...changes })),
    forget: (ids: string[]) => setLocal((prev) => Object.fromEntries(Object.entries(prev).filter(([id]) => !ids.includes(id)))),
  };
}

async function act(p: PromiseLike<{ error: { message: string } | null }>, onDone: () => void, onError: (m: string) => void) {
  try {
    const { error } = await p;
    if (error) throw new Error(error.message);
    onError('');
    onDone();
    return true;
  } catch (e) {
    onError(refusalText(e instanceof Error ? e.message : 'La connexion a échoué. Réessaie.'));
    return false;
  }
}

/** Refus de la base en français, sans sa clé technique (« content_refused: Choix non enregistré : il contient… »). */
function refusalText(message: string): string {
  return friendlyError(dbMessage(message, message));
}

/** Petits mots que la base nous laisse lire, relus à chaque changement des réponses (le mot passe par rsvps). */
function useRsvpNotes(eventId: string, rsvps: Rsvp[]) {
  return useQuery(() => fetchRsvpNotes(eventId), [eventId, rsvps]);
}

/** « Signaler » discret sous un contenu écrit par quelqu'un d'autre (Apple 1.2, Google UGC). */
function ReportLink({ label, text = 'Signaler', onPress }: { label: string; text?: string; onPress: () => void }) {
  return (
    <Pressable accessibilityRole="button" accessibilityLabel={`Signaler ${label}`} hitSlop={10} onPress={onPress}
      style={({ pressed }) => [st.reportLink, pressed && { opacity: 0.6 }]}>
      <T muted size={12} numberOfLines={1}>{text}</T>
    </Pressable>
  );
}

// --------------------------------------------------------------------------
// Présent / Peut-être / Absent
// --------------------------------------------------------------------------
const confirmations: Record<RsvpStatus, string> = {
  yes: 'C’est noté, tu viens !',
  maybe: 'Noté en peut-être. Pense à confirmer.',
  no: 'Dommage ! Tu es noté absent.',
};

export function RsvpCard({
  event,
  me,
  rsvps,
  onChange,
  organizer = false,
  extraHeads = 0,
}: {
  event: EventRow;
  me: string;
  rsvps: Rsvp[];
  onChange: () => void;
  /** Organisateur ou co-organisateur : il dit s'il sera là, sans être sollicité comme un invité. */
  organizer?: boolean;
  /** Présents notés à la main sans compte : ils prennent des places (26.11). */
  extraHeads?: number;
}) {
  const mine = rsvps.find((r) => r.user_id === me);
  const asking = !mine && !organizer;
  const waiting = onWaitlist(mine);
  // Accompagnants : réservés à qui en a le droit (un Guest n'en a pas, la base remet 0 en silence).
  const { can } = useAuth();
  const plusOnes = event.allow_plus_ones && event.max_plus_ones > 0 && can('events.plus_ones');
  // Mon mot (table rsvp_notes) ; ce que je tape le remplace à l'écran jusqu'à l'envoi.
  const { data: notes, reload: reloadNotes } = useRsvpNotes(event.id, rsvps);
  const savedNote = notes?.find((n) => n.user_id === me)?.note ?? '';
  const [typed, setTyped] = useState<string | null>(null);
  const note = typed ?? savedNote;
  const noteChange = noteToSend(savedNote, note);
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState<string | null>(null);
  // Choix enregistré, affiché jusqu’à ce que la fiche rechargée le confirme (pas de retour en arrière d’un instant).
  const [picked, setPicked] = useState<RsvpStatus | null>(null);
  if (picked && mine?.status === picked) setPicked(null);
  // CGU exigées avant le premier contenu : le petit mot est lu par l'organisateur (règle « contenu des joueurs »).
  const terms = useTermsGate();
  const closed = rsvpClosed(event);
  // Pot commun : passé de Présent à autre chose, on y reste (la base ne retire personne) : la fiche le dit.
  const { data: stillInPot } = useQuery(async () => (event.pot_enabled && mine && mine.status !== 'yes' ? inEventPot(event.id) : false),
    [event.id, event.pot_enabled, mine?.status]);
  // Participants masqués : seules nos réponses sont lisibles ; le total exact vient de la base (event_attendance).
  const hidden = !event.show_participants && !!event.max_participants;
  const { data: counted } = useQuery(async () => (hidden ? (await fetchAttendance([event.id])).get(event.id) ?? null : null),
    [event.id, hidden, rsvps.map((r) => `${r.user_id}:${r.status}:${r.waitlisted}:${r.plus_ones}`).join()]);
  const visibleHeads = rsvps.filter((r) => r.status === 'yes' && !r.waitlisted).reduce((n, r) => n + 1 + r.plus_ones, 0);
  const heads = hidden && counted ? Math.max(counted.going, visibleHeads) : visibleHeads + extraHeads;
  const full = !!event.max_participants && heads >= event.max_participants && !(mine?.status === 'yes' && !waiting);
  // Complet : un accompagnant de plus passe en liste d’attente ; la personne garde sa place.
  const fullForMore = !!event.max_participants && heads >= event.max_participants && mine?.status === 'yes' && !waiting;
  // Rang dans la liste d'attente (file lisible) ; participants masqués : combien attendent en tout.
  const rank = waiting ? waitlistRank(rsvps, me) : null;
  const queueSize = hidden && counted ? counted.waitlist : waitlistQueue(rsvps).length;
  const serverGuests = totalPlusOnes(mine);
  // « + » / « − » : la valeur voulue s'affiche tout de suite et part dans l'ordre ; jamais un toucher perdu.
  const [wantGuests, setWantGuests] = useState<number | null>(null);
  if (wantGuests !== null && busy !== 'guests' && wantGuests === serverGuests) setWantGuests(null);
  const guests = wantGuests ?? serverGuests;
  const guestsTarget = useRef<number | null>(null);
  const guestsSaving = useRef(false);
  const guestsWaiting = waiting ? 0 : waitingPlusOnes(mine);
  const saving = (['yes', 'maybe', 'no'] as const).find((k) => k === busy) ?? null;
  // La confirmation (« C'est noté, tu viens ! ») n'apparaît qu'une fois la réponse ENREGISTRÉE ; avant : « Enregistrement… ».
  const shown = saving ? null : picked ?? mine?.status ?? null;
  const plusChanged = useChangedSinceMount(guests);
  const answering = useRef(false);
  // « Rejoindre aussi le groupe » (17.11) : décochée par défaut ; son état part avec la PREMIÈRE réponse.
  const { data: guestGroup, reload: reloadGuestGroup } = useQuery(async () => (event.guest_group
    ? fetchEventGuestGroup(event.id).catch(() => null) : null), [event.id, event.guest_group, mine?.status]);
  const [joinGroup, setJoinGroup] = useState(false);
  const askGroup = !mine && !!guestGroup?.offer && !!guestGroup.group;

  async function upsert(key: string, patch: Parameters<typeof saveRsvp>[3]): Promise<boolean> {
    if (answering.current) return false;
    answering.current = true;
    setBusy(key);
    try {
      await saveRsvp(event.id, me, mine, patch);
      if (patch.status) setPicked(patch.status);
      setError(null);
      // La réponse est enregistrée quoi qu'il arrive ; le choix du groupe suit (true / false, jamais décidé sans elle).
      if (patch.status && askGroup) {
        await setGuestGroupChoice(event.id, joinGroup).catch((e) => setError(e instanceof Error ? e.message : String(e)));
        reloadGuestGroup();
      }
      onChange();
      return true;
    } catch (e) {
      setError(e instanceof Error ? e.message : 'La connexion a échoué. Réessaie.');
      return false;
    } finally {
      answering.current = false;
      setBusy(null);
    }
  }

  /** Accompagnants : chaque toucher part de la dernière valeur voulue ; les envois se suivent, le dernier gagne. */
  async function changeGuests(delta: number) {
    const base = guestsTarget.current ?? guests;
    const next = Math.max(0, Math.min(event.max_plus_ones, base + delta));
    guestsTarget.current = next;
    setWantGuests(next);
    if (guestsSaving.current) return;
    guestsSaving.current = true;
    setBusy('guests');
    try {
      let sent: number | null = null;
      while (guestsTarget.current !== sent) {
        sent = guestsTarget.current;
        await saveRsvp(event.id, me, mine, { plus_ones: sent ?? 0 });
      }
      setError(null);
      onChange();
    } catch (e) {
      setWantGuests(null);
      setError(e instanceof Error ? e.message : 'La connexion a échoué. Réessaie.');
      onChange();
    } finally {
      guestsTarget.current = null;
      guestsSaving.current = false;
      setBusy(null);
    }
  }

  async function sendNote() {
    const next = noteToSend(savedNote, note);
    if (next === undefined) return;
    // Effacer son mot ne publie rien : pas de CGU à accepter pour ça.
    if (next !== '' && !(await terms.ensure())) return setError(termsLater('envoyer ton mot', 'Envoyer'));
    if (await upsert('note', { note: next })) {
      setTyped(null);
      await reloadNotes();
    }
  }

  const waitingLine = rank
    ? `Complet : tu es ${rank === 1 ? '1ʳᵉ' : `${rank}ᵉ`} sur la liste d’attente. On te prévient dès qu’une place se libère.`
    : queueSize > 0
      ? `Complet : tu es sur liste d’attente (${queueSize} en attente). On te prévient dès qu’une place se libère.`
      : 'Complet : tu es sur liste d’attente, on te prévient si une place se libère.';
  const subtitle = closed
    ? mine || organizer ? 'Les réponses sont closes.' : 'Les réponses sont closes : tu n’as pas répondu.'
    : saving
      ? 'Enregistrement…'
    : picked
      ? confirmations[picked]
    : mine
      ? waiting ? waitingLine : confirmations[mine.status]
      // L'organisateur ou un co-organisateur sur sa propre fiche : « prévenir l'organisateur » ne veut rien dire (14.11).
      : organizer
        ? 'Dis aux invités si tu y seras, toi aussi.'
      : event.rsvp_deadline
        ? `Réponds avant le ${formatShort(event.rsvp_deadline)} pour que l’organisateur puisse s’organiser.`
        : 'Un toucher suffit pour prévenir l’organisateur.';

  return (
    <Section
      title={mine ? 'Ta réponse' : organizer ? 'Ta présence' : 'Tu viens ?'}
      style={asking && !closed ? { borderColor: 'rgba(255,79,154,0.55)', borderWidth: 1.5 } : undefined}
      right={asking && !closed ? <View style={st.pill}><T size={12} weight="bold" color={colors.accentSoft}>À répondre</T></View> : null}
    >
      <T key={subtitle} size={14} style={enter('fade')} color={shown && !(waiting && !picked) ? rsvpChoices[shown].bg : colors.textSoft}>{subtitle}</T>
      {mine?.set_by && mine.set_by !== me ? (
        <T muted size={13}>C’est l’organisateur qui a noté ta réponse : tu peux la changer ici.</T>
      ) : null}
      {full && !closed && event.waitlist_enabled && mine?.status !== 'yes' ? (
        <T size={13} color={colors.lavender}>
          Complet. Tu seras en liste d’attente si tu réponds Présent{queueSize ? ` (${queueSize} déjà avant toi)` : ''}.
        </T>
      ) : null}
      <RsvpButtons
        options={rsvpOptions(event.allow_maybe)}
        selected={picked ?? mine?.status ?? null}
        busy={saving}
        disabled={closed}
        onSelect={(k) => upsert(k, { status: k })}
      />
      {event.pot_enabled && (!closed || mine?.status === 'yes') ? (
        <View testID="pot-notice" style={[st.note, { borderLeftColor: colors.mint }]}>
          <T size={13} color={colors.textSoft}>💸 {potNotice(mine?.status === 'yes' && !waiting ? 'in' : stillInPot ? 'still' : 'out')}</T>
        </View>
      ) : null}
      {event.pot_enabled && ((mine?.status === 'yes' && !waiting) || stillInPot) ? <PotPaymentToggle eventId={event.id} me={me} /> : null}
      {askGroup && !closed ? <GuestGroupCheck card={guestGroup!.group!} value={joinGroup} onChange={setJoinGroup} disabled={!!busy} /> : null}
      {mine && guestGroup && !organizer ? <GuestGroupJoin eventId={event.id} data={guestGroup} onJoined={reloadGuestGroup} /> : null}
      {plusOnes && mine?.status === 'yes' ? (
        <Reveal kind="drop" style={[s.rowBetween, st.subRow]}>
          <View style={{ flex: 1 }}>
            <T>Accompagnants</T>
            <T muted size={12}>{event.max_plus_ones >= UNLIMITED_PLUS_ONES ? '∞ Illimité' : `Jusqu’à ${event.max_plus_ones} personne${event.max_plus_ones > 1 ? 's' : ''}`}</T>
          </View>
          <View style={s.row}>
            <Button small variant="secondary" label="−" accessibilityLabel="Retirer un accompagnant" style={st.stepBtn} disabled={!guests || closed} onPress={() => void changeGuests(-1)} />
            <T key={guests} weight="bold" style={[{ minWidth: 28, textAlign: 'center' }, plusChanged ? enter('pop') : null]}>+{guests}</T>
            <Button small variant="secondary" label="+" accessibilityLabel="Ajouter un accompagnant" style={st.stepBtn} disabled={guests >= event.max_plus_ones || closed} onPress={() => void changeGuests(1)} />
          </View>
        </Reveal>
      ) : null}
      {plusOnes && mine?.status === 'yes' && !waiting && guests ? (
        <T size={13} color={guestsWaiting ? colors.lavender : colors.textSoft}>{guestsLine(mine.plus_ones, guestsWaiting)}</T>
      ) : null}
      {plusOnes && fullForMore && !closed && guests < event.max_plus_ones ? (
        <T muted size={12}>Complet : un accompagnant de plus passe en liste d’attente (tu gardes ta place) et monte dès qu’une place se libère.</T>
      ) : null}
      {mine?.status === 'yes' && !plusOnes ? (
        <Reveal kind="drop" style={[st.note, { borderLeftColor: colors.lavender }]}>
          <T size={13} color={colors.textSoft}>
            {event.allow_plus_ones && event.max_plus_ones > 0
              ? 'Les accompagnants sont réservés aux membres du groupe : ton compte n’en ajoute pas.'
              : 'Pas d’accompagnant pour cet événement.'}
          </T>
        </Reveal>
      ) : null}
      {mine && !closed ? (
        <Reveal kind="drop" style={s.row}>
          <Input
            accessibilityLabel="Un petit mot perso pour l’organisateur"
            placeholder="Un mot pour l’organisateur (facultatif)"
            value={note}
            onChangeText={setTyped}
            onSubmitEditing={() => { if (noteChange !== undefined) void sendNote(); }}
            style={{ flex: 1 }}
            maxLength={140}
          />
          {noteChange !== undefined ? (
            <Reveal kind="pop"><Button small label={noteChange ? 'Envoyer' : 'Effacer'} loading={busy === 'note'} onPress={() => void sendNote()} /></Reveal>
          ) : null}
        </Reveal>
      ) : null}
      <ErrorText error={error} />
      {terms.sheet}
    </Section>
  );
}

/** Participant : photo et prénom ; toucher l'un ou l'autre ouvre sa fiche profil. En orange : arrivé par le lien
 * d'invitation (visible des organisateurs). */
/** face : le nom dont la bulle prend l'initiale (« Toi » garde l'initiale de la personne, pas un T). */
function PersonChip({ id, name, face = name, extra, when, viaLink = false, fresh = false, self = false }: { id: string; name: string; face?: string; extra?: string; when?: string; viaLink?: boolean; fresh?: boolean; self?: boolean }) {
  // Fixé à l’apparition : les pastilles déjà là ne rebondissent pas quand une autre arrive.
  const [arrive] = useState(() => (fresh ? enter('pop') : undefined));
  return (
    <Pressable style={({ pressed }) => [st.person, arrive, pressTransition, viaLink && st.viaLink, pressed && { opacity: 0.7 }]} accessibilityRole="button"
      accessibilityLabel={`${self ? 'Ton profil' : `Profil de ${name}`}${viaLink ? ', invité par lien' : ''}`} onPress={() => openMiniProfile(id)}>
      <Avatar id={id} name={face} size={24} profile={false} />
      <T size={13} weight="semibold" numberOfLines={1} style={{ flexShrink: 1 }} color={viaLink ? colors.coral : undefined}>
        {name}{extra ? <T size={13} muted> {extra}</T> : null}{viaLink ? <T size={12} color={colors.coral}> · lien</T> : null}
      </T>
      {/* L'heure reste entière (12 px, lisible) : un long nom se coupe avant elle. */}
      {when ? <T size={12} muted style={{ flexShrink: 0 }}>{when}</T> : null}
    </Pressable>
  );
}

export function ParticipantsSection({
  event,
  me,
  rsvps,
  names,
  viaLink = new Set<string>(),
  withoutAccount = NO_EXTRA,
}: {
  event: EventRow;
  me: string;
  rsvps: Rsvp[];
  names: Names;
  viaLink?: Set<string>;
  /** Personnes notées à la main SANS compte : leur nombre seulement, jamais leur nom (26.11). */
  withoutAccount?: Unnamed;
}) {
  const nameOf = (id: string) => (id === me ? 'Toi' : names.get(id) ?? '?');
  const faceOf = (id: string) => names.get(id) ?? nameOf(id);
  // « waitlisted » ne compte que pour un Présent (une réponse Peut-être / Absent n'est jamais en attente).
  const group = (st: RsvpStatus, waitlisted = false) => rsvps.filter((r) => r.status === st && onWaitlist(r) === waitlisted);
  const yes = group('yes');
  const maybe = group('maybe');
  const no = group('no');
  const heads = yes.reduce((n, r) => n + 1 + r.plus_ones, 0) + withoutAccount.yes;
  const left = event.max_participants ? event.max_participants - heads : null;
  // Mots des autres : la base ne les rend qu'à l'organisation et aux admins (un invité ne lit que le sien).
  const { data: readable } = useRsvpNotes(event.id, rsvps);
  // Petit mot d'une personne que j'ai bloquée : masqué, comme ses messages dans la discussion.
  const blocked = useBlockedIds();
  const notes = othersNotes(readable ?? [], me, rsvps.map((r) => r.user_id)).filter((n) => !blocked.has(n.user_id));
  const [report, setReport] = useState<ReportTarget | null>(null);
  // Une pastille qui arrive ou change de groupe « se pose » ; à l’ouverture, la liste s’affiche telle quelle.
  const moved = useChangedSinceMount(rsvps.map((r) => `${r.user_id}:${r.status}:${r.waitlisted}:${waitingPlusOnes(r)}`).sort().join(','));
  // Liste d’attente = personnes en attente ET accompagnants en attente d’un présent (qui, lui, a sa place), au rang.
  const queue = waitlistQueue(rsvps);
  const queuePlaces = queue.reduce((n, q) => n + (q.extras || 1 + q.r.plus_ones), 0);
  const extrasName = (id: string, n: number) => (id === me
    ? (n > 1 ? `Tes ${n} accompagnants` : 'Ton accompagnant')
    : `${n > 1 ? `${n} accompagnants` : 'Accompagnant'} de ${nameOf(id)}`);
  if (!event.show_participants && rsvps.length <= 1) return null;

  const block = (label: string, list: Rsvp[], color: string, count = list.length, unnamed = 0) =>
    list.length || unnamed ? (
      <View style={{ gap: 8 }} accessibilityLabel={`${label} : ${[...list.map((r) => nameOf(r.user_id)), ...(unnamed ? [plural(unnamed, 'personne sans compte', 'personnes sans compte')] : [])].join(', ')}`}>
        <T size={12} weight="bold" color={color}>{label.toUpperCase()} · {count}</T>
        <View style={s.wrap}>
          {list.map((r) => <PersonChip key={r.user_id} id={r.user_id} self={r.user_id === me} name={nameOf(r.user_id)} face={faceOf(r.user_id)} extra={r.plus_ones ? `+${r.plus_ones}` : undefined}
            when={formatAnswerTime(r.updated_at)} viaLink={viaLink.has(r.user_id)} fresh={moved} />)}
          {unnamed ? (
            <View style={st.unnamed} testID="without-account">
              <T size={13} weight="semibold" color={colors.textSoft}>{`+${unnamed} sans compte`}</T>
            </View>
          ) : null}
        </View>
      </View>
    ) : null;

  return (
    <Section
      title="Qui vient ?"
      right={event.max_participants ? (
        <T muted size={13}>{left! > 0 ? `${left} place${left! > 1 ? 's' : ''} libre${left! > 1 ? 's' : ''}` : 'Complet'}</T>
      ) : <T muted size={13}>{heads} personne{heads > 1 ? 's' : ''} · ∞</T>}
    >
      {event.max_participants ? (
        // Rôle « barre de progression » : sans rôle, le libellé d'une View n'est jamais lu.
        <View accessible accessibilityRole="progressbar" accessibilityLabel={`${heads} sur ${event.max_participants} places prises`}
          accessibilityValue={{ min: 0, max: event.max_participants, now: Math.min(heads, event.max_participants) }}>
          <Meter parts={[{ fraction: heads / event.max_participants, color: colors.accent }]} />
        </View>
      ) : null}
      {rsvps.length === 0 && !withoutAccount.yes && !withoutAccount.maybe ? <T muted size={14}>Personne n’a encore répondu. Sois le premier !</T> : null}
      {block('Présents', yes, colors.mint, heads, withoutAccount.yes)}
      {block('Peut-être', maybe, colors.coral, maybe.length + withoutAccount.maybe, withoutAccount.maybe)}
      {queue.length ? (
        <View style={{ gap: 8 }} accessibilityLabel={`Liste d’attente : ${queue.map((q) => (q.extras ? extrasName(q.r.user_id, q.extras) : nameOf(q.r.user_id))).join(', ')}`}>
          <T size={12} weight="bold" color={colors.lavender}>{'Liste d’attente'.toUpperCase()} · {queuePlaces}</T>
          <View style={s.wrap}>
            {queue.map((q) => (
              <PersonChip key={`${q.r.user_id}${q.extras ? ':plus' : ''}`} id={q.r.user_id} fresh={moved} self={!q.extras && q.r.user_id === me} viaLink={!q.extras && viaLink.has(q.r.user_id)}
                name={q.extras ? extrasName(q.r.user_id, q.extras) : nameOf(q.r.user_id)} face={faceOf(q.r.user_id)}
                extra={!q.extras && q.r.plus_ones ? `+${q.r.plus_ones}` : undefined} when={q.extras ? undefined : formatAnswerTime(q.r.updated_at)} />
            ))}
          </View>
        </View>
      ) : null}
      <NameLinks size={13} prefix="Absents : " testID="absent"
        people={no.map((r) => ({ id: r.user_id, label: nameOf(r.user_id), after: formatAnswerTime(r.updated_at) ? ` (${formatAnswerTime(r.updated_at)})` : '' }))} />
      {notes.length ? (
        <View style={{ gap: 6 }}>
          <T muted size={12}>Petits mots (visibles par l’organisation seulement)</T>
          {notes.map((n) => (
            <View key={n.id} style={[st.note, s.rowBetween]}>
              <LinkedText style={{ flex: 1 }} size={13} color={colors.textSoft} prefix={<T size={13} weight="bold">{nameOf(n.user_id)} · </T>} text={n.note} />
              <ReportLink label={`le mot de ${nameOf(n.user_id)}`}
                onPress={() => setReport({ kind: 'rsvp_note', id: n.id, label: `le mot de ${nameOf(n.user_id)}` })} />
            </View>
          ))}
        </View>
      ) : null}
      <ReportSheet target={report} onClose={() => setReport(null)} />
    </Section>
  );
}

// --------------------------------------------------------------------------
// Sondage de dates
// --------------------------------------------------------------------------
export function DatePollSection({
  event,
  me,
  canManage,
  options,
  votes,
  names,
  undecided = [],
  onChange,
}: {
  event: EventRow;
  me: string;
  canManage: boolean;
  options: DateOption[];
  votes: DateVoteRow[];
  names: Names;
  /** Organisateurs : ont dit venir (ancienne page publique, réponse d'avant le sondage) sans avoir voté de date. */
  undecided?: string[];
  onChange: () => void;
}) {
  const [error, setError] = useState<string | null>(null);
  const [proposal, setProposal] = useState('');
  // « Fixer cette date » demande toujours une confirmation (avis ebfbd8e94fa5 : un toucher par erreur fixait la soirée).
  const [fixing, setFixing] = useState<DateOption | null>(null);
  const [fixBusy, setFixBusy] = useState(false);
  const closed = event.status !== 'published' || (!!event.poll_deadline && new Date(event.poll_deadline) < new Date());
  const voters = new Set(votes.map((v) => v.user_id));

  const scored = options
    .map((o) => {
      const vs = votes.filter((v) => v.option_id === o.id);
      const count = (k: DateVote) => vs.filter((v) => v.vote === k).length;
      return { o, vs, yes: count('yes'), ifNeeded: count('if_needed'), no: count('no') };
    })
    .sort((a, b) => a.o.starts_at.localeCompare(b.o.starts_at));
  const best = [...scored].sort((a, b) => b.yes - a.yes || b.ifNeeded - a.ifNeeded)[0];

  const myVote = useInstantChoices<DateVote | null>((id) => votes.find((x) => x.option_id === id && x.user_id === me)?.vote ?? null);

  function vote(optionId: string, v: DateVote) {
    const next = myVote.value(optionId) === v ? null : v;
    myVote.set({ [optionId]: next });
    act(
      next === null
        ? supabase.from('date_votes').delete().eq('option_id', optionId).eq('user_id', me)
        : supabase.from('date_votes').upsert({ option_id: optionId, user_id: me, vote: next }),
      () => { refreshPending(); onChange(); },
      (message) => { setError(message); if (message) myVote.forget([optionId]); },
    );
  }

  async function propose() {
    const iso = parseLocalDateTime(proposal);
    if (!iso) return setError('Format attendu JJ.MM.AAAA HH:MM');
    if (options.some((o) => new Date(o.starts_at).getTime() === new Date(iso).getTime())) return setError('Cette date est déjà proposée : vote pour elle.');
    if (await act(supabase.from('date_options').insert({ event_id: event.id, starts_at: iso, proposed_by: me }), onChange, setError)) setProposal('');
  }

  return (
    <Section
      title="Quelle date ?"
      style={!closed && !voters.has(me) && options.length ? { borderColor: colors.accent, borderWidth: 2, backgroundColor: '#22152A' } : undefined}
      right={!closed && !voters.has(me) && options.length ? <View style={st.pill}><T size={12} weight="bold" color={colors.accentSoft}>À répondre</T></View> : <T muted size={12}>{voters.size} votant{voters.size > 1 ? 's' : ''}</T>}
    >
      {!closed && !voters.has(me) && options.length ? (
        <T size={14} color={colors.textSoft}>
          {canManage ? 'Réponds Oui, Si besoin ou Non pour chaque date, puis valide : tu fixeras celle qui arrange le plus de monde.'
            : 'Réponds Oui, Si besoin ou Non pour chaque date, puis valide : l’organisateur fixera celle qui arrange le plus de monde.'}
        </T>
      ) : null}
      {event.status !== 'published' || closed || event.poll_deadline ? (
        <T muted size={13}>
          {event.status !== 'published' ? 'Les votes seront disponibles lorsque l’événement sera publié.' : closed ? 'Le vote est terminé.' : `Vote jusqu’au ${formatShort(event.poll_deadline).toLowerCase()}`}
        </T>
      ) : null}
      {canManage && undecided.length ? (
        // Avis 39f148377a8f (10.11) : ces personnes avaient répondu « Présent » sur la page publique d'un sondage ;
        // invisibles dans les votes, l'organisateur les voit ici pour leur demander leurs dates.
        <View style={st.undecided} accessibilityLabel={`${undecided.length} sans date choisie : ${undecided.join(', ')}`}>
          <T size={13} weight="bold" color={colors.coralSoft}>
            {undecided.length} {undecided.length > 1 ? 'personnes ont dit venir' : 'personne a dit venir'} sans choisir de date
          </T>
          <T size={12} color={colors.textSoft}>{undecided.join(', ')} : demande-leur de voter pour les dates.</T>
        </View>
      ) : null}
      {scored.map(({ o, vs, yes, ifNeeded, no }) => {
        const mine = myVote.value(o.id);
        const total = Math.max(1, yes + ifNeeded + no);
        const lead = best && best.o.id === o.id && yes > 0;
        return (
          <View
            key={o.id}
            style={{ gap: 8, padding: 12, borderRadius: radius.md, backgroundColor: colors.bg, borderWidth: 1, borderColor: lead ? colors.accent : colors.line }}
          >
            <View style={s.rowBetween}>
              <View style={{ flex: 1 }}>
                <T weight="bold">{formatShort(o.starts_at)}</T>
                <T muted size={12}>{yes} oui · {ifNeeded} si besoin · {no} non</T>
              </View>
              {lead ? <View style={[st.pill, st.pillLead, enter('pop')]}><T size={12} weight="bold" color={colors.onAction}>EN TÊTE</T></View> : null}
            </View>
            <Meter parts={[{ fraction: yes / total, color: colors.accent }, { fraction: ifNeeded / total, color: colors.lavender }]} />
            {!closed ? (
              <View style={s.row}>
                {(['yes', 'if_needed', 'no'] as DateVote[]).map((k) => (
                  <Pressable
                    key={k}
                    accessibilityRole="button"
                    accessibilityLabel={`${voteLabel[k]} : ${formatShort(o.starts_at)}`}
                    accessibilityState={{ selected: mine === k }}
                    onPress={() => vote(o.id, k)}
                    style={({ pressed }) => [{
                      flex: 1, height: 44, borderRadius: radius.sm, alignItems: 'center', justifyContent: 'center', borderWidth: 1,
                      borderColor: mine === k ? voteColor[k] : colors.lineStrong, backgroundColor: mine === k ? voteColor[k] : 'transparent',
                    }, pressTransition, pressed && st.pressed]}
                  >
                    <T size={13} style={{ ...font.bold }} color={mine === k ? colors.onAccent : colors.textSoft}>{voteLabel[k]}</T>
                  </Pressable>
                ))}
              </View>
            ) : null}
            {canManage && vs.length ? (
              <NameLinks testID="date-voter" people={vs.map((v) => ({ id: v.user_id, label: names.get(v.user_id) ?? '?',
                after: ` (${[voteLabel[v.vote], formatAnswerTime(v.voted_at)].filter(Boolean).join(' · ')})` }))} />
            ) : null}
            {canManage ? (
              <Button small variant={lead ? 'primary' : 'secondary'} label="Fixer cette date" onPress={() => setFixing(o)} />
            ) : null}
          </View>
        );
      })}
      {!closed && event.status === 'published' && options.length ? (
        <ValidateDates event={event} dates={options} votes={Object.fromEntries(options.map((o) => [o.id, myVote.value(o.id)]))} explained />
      ) : null}
      {!closed && event.members_can_propose_dates ? (
        <View style={{ gap: 8 }}>
          <DateTimeField label="Proposer une date" value={proposal} onChangeText={setProposal} />
          <Button small label="Ajouter" onPress={propose} disabled={!proposal.trim()} />
        </View>
      ) : null}
      {canManage ? (
        <T muted size={12}>
          Fixer une date : les Oui et les Si besoin deviennent Présent (les Oui d’abord s’il y a peu de places), les Non Absent, et tout le monde est prévenu.
        </T>
      ) : null}
      <ErrorText error={error} />
      <Modal visible={!!fixing} transparent animationType="fade" onRequestClose={() => setFixing(null)}>
        <View style={st.confirmOverlay}>
          <SheetBackdrop onPress={() => setFixing(null)} />
          <View style={st.confirmCard} accessibilityViewIsModal accessibilityRole="alert">
            <T weight="bold" size={18}>
              {fixing ? `Fixer la soirée au ${formatLongDay(fixing.starts_at).toLowerCase()} à ${formatTime(fixing.starts_at)} ?` : ''}
            </T>
            <T size={14} color={colors.textSoft}>
              Les Oui et les Si besoin deviennent Présent, les Non Absent, et tout le monde est prévenu. Les votes restent gardés.
            </T>
            <Button label="Confirmer" loading={fixBusy} disabled={fixBusy} onPress={async () => {
              if (!fixing || fixBusy) return;
              setFixBusy(true);
              await act(supabase.rpc('fix_event_date', { e: event.id, opt: fixing.id }), onChange, setError);
              setFixBusy(false);
              setFixing(null);
            }} />
            <Button label="Annuler" variant="secondary" onPress={() => setFixing(null)} />
          </View>
        </View>
      </Modal>
    </Section>
  );
}

// --------------------------------------------------------------------------
// Mini-sondage
// --------------------------------------------------------------------------
export function PollSection({
  poll,
  options: allOptions,
  results,
  myVotes,
  voters,
  me,
  canManage,
  canParticipate,
  canVote = true,
  onChange,
}: {
  poll: Poll;
  options: OptionRow[];
  results: Map<string, number> | null;
  myVotes: Set<string>;
  voters: Map<string, NamedPerson[]>;
  me: string;
  canManage: boolean;
  canParticipate: boolean;
  /** Présent / Peut-être ou organisation (demande de l'admin, 19.11) : sinon, on voit le sondage sans voter. */
  canVote?: boolean;
  onChange: () => void;
}) {
  const [error, setError] = useState<string | null>(null);
  const [newOption, setNewOption] = useState('');
  // Choix proposé par une personne que j'ai bloquée : masqué (comme ses messages dans la discussion), sauf ceux de l'auteur
  // du sondage : sans eux, le sondage d'un organisateur bloqué devenait une carte vide (l'événement, lui, reste visible).
  const blocked = useBlockedIds();
  const options = allOptions.filter((o) => !o.created_by || o.created_by === poll.created_by || !blocked.has(o.created_by));
  // CGU avant le premier choix proposé (contenu lu par les autres invités) ; « Signaler » un choix ou la question.
  const terms = useTermsGate();
  const [report, setReport] = useState<ReportTarget | null>(null);
  const addOption = async () => {
    const text = newOption.trim();
    if (!text) return;
    if (!(await terms.ensure())) return setError(termsLater('proposer un choix', 'Ajouter'));
    if (await act(supabase.from('poll_options').insert({ poll_id: poll.id, label: text, created_by: me, sort: options.length }), onChange, setError)) setNewOption('');
  };
  const closed = !!poll.closes_at && new Date(poll.closes_at) < new Date();
  const total = results ? Math.max(1, [...results.values()].reduce((a, b) => a + b, 0)) : 1;

  const picked = useInstantChoices<boolean>((id) => myVotes.has(id));

  function toggle(optionId: string) {
    const on = !picked.value(optionId);
    // Choix unique : la base retire l’autre vote (guard_poll_vote) ; l’écran le fait tout de suite aussi.
    const others = on && !poll.multiple_choice ? options.filter((o) => o.id !== optionId && picked.value(o.id)).map((o) => o.id) : [];
    picked.set({ [optionId]: on, ...Object.fromEntries(others.map((id) => [id, false])) });
    act(
      on
        ? supabase.from('poll_votes').insert({ poll_id: poll.id, option_id: optionId, user_id: me })
        : supabase.from('poll_votes').delete().eq('option_id', optionId).eq('user_id', me),
      onChange,
      (message) => { setError(message); if (message) picked.forget([optionId, ...others]); },
    );
  }

  const flags = [poll.multiple_choice ? 'Choix multiple' : '1 choix', poll.anonymous ? 'anonyme' : null].filter(Boolean).join(' · ');

  return (
    <Section title={poll.question} right={<T muted size={12}>{flags}</T>}>
      {options.sort((a, b) => a.sort - b.sort).map((o) => {
        const n = results?.get(o.id) ?? 0;
        const on = picked.value(o.id);
        return (
          <Pressable
            key={o.id}
            accessibilityRole="button"
            accessibilityState={{ selected: on }}
            disabled={closed || !canParticipate || !canVote}
            onPress={() => toggle(o.id)}
            style={({ pressed }) => [{ minHeight: 48, paddingVertical: 8, borderRadius: 12, borderWidth: 1, borderColor: on ? colors.accent : colors.lineStrong, backgroundColor: colors.bg, overflow: 'hidden', justifyContent: 'center' }, pressTransition, pressed && st.pressed]}
          >
            {results ? (
              <Meter parts={[{ fraction: n / total, color: on ? colors.accentDim : colors.surface2 }]} track="transparent" height={null} style={st.pollFill} />
            ) : null}
            <View style={[s.rowBetween, { paddingHorizontal: 14 }]}>
              <View style={[s.row, { flex: 1 }]}>
                <View style={[st.radio, { borderColor: on ? colors.accent : colors.muted }, !poll.multiple_choice ? null : { borderRadius: 4 }]}>
                  {on ? <View style={[st.radioDot, enter('pop'), poll.multiple_choice && { borderRadius: 1 }]} /> : null}
                </View>
                <T weight="semibold" size={14} style={{ flex: 1 }} numberOfLines={3}>{o.label}</T>
              </View>
              {results ? <T muted size={13}>{n}</T> : null}
            </View>
          </Pressable>
        );
      })}
      {options.filter((o) => o.created_by && o.created_by !== me).length ? (
        <View style={s.wrap}>
          {options.filter((o) => o.created_by && o.created_by !== me).map((o) => (
            <ReportLink key={o.id} label={`le choix « ${o.label} »`} text={`Signaler « ${o.label} »`}
              onPress={() => setReport({ kind: 'poll_option', id: o.id, label: `le choix « ${o.label} »` })} />
          ))}
        </View>
      ) : null}
      {canParticipate && !closed && !canVote ? (
        <T size={13} weight="semibold" color={colors.accentSoft}>Réponds Présent ou Peut-être pour voter.</T>
      ) : !results ? <T muted size={12}>{options.some((o) => picked.value(o.id)) ? '✓ Ton vote est enregistré.' : 'Les résultats s’affichent après ton vote.'}</T> : null}
      {!poll.anonymous && results
        ? options.filter((o) => voters.get(o.id)?.length).map((o) => (
            <NameLinks key={o.id} prefix={`${o.label} : `} people={voters.get(o.id)!} testID="poll-voter" />
          ))
        : null}
      {!canParticipate ? <T muted size={12}>Les votes seront disponibles lorsque l’événement sera publié.</T> : closed ? <T muted size={12}>Ce sondage est clos.</T> : null}
      {!closed && canParticipate && (poll.members_can_add_options || canManage) ? (
        <View style={s.row}>
          <Input placeholder="Proposer une option" accessibilityLabel="Proposer une option" value={newOption} onChangeText={setNewOption}
            onSubmitEditing={() => void addOption()} maxLength={200} style={{ flex: 1 }} />
          <Button small label="Ajouter" disabled={!newOption.trim()} onPress={() => void addOption()} />
        </View>
      ) : null}
      {canManage ? (
        <View style={s.wrap}>
          <Chip
            label={closed ? 'Rouvrir' : 'Clore le sondage'}
            onPress={() => act(supabase.from('polls').update({ closes_at: closed ? null : new Date().toISOString() }).eq('id', poll.id), onChange, setError)}
          />
        </View>
      ) : null}
      {poll.created_by && poll.created_by !== me ? (
        <ReportLink label="ce sondage" text="Signaler ce sondage" onPress={() => setReport({ kind: 'poll', id: poll.id, label: 'ce sondage' })} />
      ) : null}
      <ErrorText error={error} />
      {terms.sheet}
      <ReportSheet target={report} onClose={() => setReport(null)} />
    </Section>
  );
}

// --------------------------------------------------------------------------
// Qui amène quoi
// --------------------------------------------------------------------------
export function BringSection({
  items: allItems,
  me,
  eventId,
  names,
  canParticipate,
  onChange,
}: {
  items: BringItem[];
  me: string;
  eventId: string;
  names: Names;
  canParticipate: boolean;
  onChange: () => void;
}) {
  const [error, setError] = useState<string | null>(null);
  const [label, setLabel] = useState('');
  const grew = useChangedSinceMount(allItems.length);
  const claimsChanged = useChangedSinceMount(allItems.map((it) => it.claimed_by ?? '').join());
  // Objet ajouté par une personne que j'ai bloquée : masqué (comme ses messages dans la discussion).
  const blocked = useBlockedIds();
  const items = allItems.filter((it) => !it.added_by || !blocked.has(it.added_by));
  // CGU avant le premier objet ajouté (lu par tous les invités) ; « Signaler » l'objet d'un autre.
  const terms = useTermsGate();
  const [report, setReport] = useState<ReportTarget | null>(null);
  if (!items.length && !canParticipate) return null;
  const add = async () => {
    const text = label.trim();
    if (!text) return;
    if (!(await terms.ensure())) return setError(termsLater('ajouter un objet', 'Ajouter'));
    const sort = items.reduce((max, it) => Math.max(max, it.sort), 0) + 1;
    if (await act(supabase.from('bring_items').insert({ event_id: eventId, label: text, sort, added_by: me, claimed_by: me }), onChange, setError)) setLabel('');
  };
  return (
    <Section title="Qui amène quoi">
      {[...items].sort((a, b) => a.sort - b.sort).map((it) => (
        <Reveal key={it.id} kind={grew ? 'rise' : null}>
          {it.quantity ? (
            <SharedBringRow item={it} me={me} names={names} canParticipate={canParticipate} onChange={onChange} onError={setError} />
          ) : (
          <View style={s.rowBetween}>
            <LinkedText style={{ flex: 1 }} text={it.label} />
            {/* Qui le prend change (moi, un autre, personne) : la nouvelle action se pose à sa place. */}
            <Reveal key={`${it.claimed_by ?? 'libre'}`} kind={grew || claimsChanged ? 'pop' : null}>
            {it.added_by === me ? (
              <ConfirmButton small label="Retirer" confirmLabel="Retirer" onConfirm={() => act(supabase.from('bring_items').delete().eq('id', it.id), onChange, setError)} />
            ) : it.claimed_by === me ? (
              <Button small variant="secondary" label="Je ne prends plus" onPress={() => act(supabase.from('bring_items').update({ claimed_by: null }).eq('id', it.id), onChange, setError)} />
            ) : it.claimed_by ? (
              <NameLinks size={15} people={[{ id: it.claimed_by, label: names.get(it.claimed_by) ?? '?' }]} />
            ) : canParticipate ? (
              <Button small label="Je prends" onPress={() => act(supabase.from('bring_items').update({ claimed_by: me }).eq('id', it.id), onChange, setError)} />
            ) : (
              <T muted>Libre</T>
            )}
            </Reveal>
          </View>
          )}
          <View style={s.rowBetween}>
            {it.added_by ? null : <T style={{ color: colors.coral, fontSize: 12 }}>Demandé par l’organisateur</T>}
            {it.added_by !== me ? (
              <ReportLink label={`l’objet « ${it.label} »`} onPress={() => setReport({ kind: 'bring_item', id: it.id, label: `l’objet « ${it.label} »` })} />
            ) : null}
          </View>
        </Reveal>
      ))}
      {canParticipate ? (
        <View style={s.rowBetween}>
          <Input placeholder="Ce que j’amène" accessibilityLabel="Ce que j’amène" value={label} onChangeText={setLabel}
            onSubmitEditing={() => void add()} maxLength={100} style={{ flex: 1 }} />
          <Button small label="Ajouter" onPress={add} />
        </View>
      ) : null}
      <ErrorText error={error} />
      {terms.sheet}
      <ReportSheet target={report} onClose={() => setReport(null)} />
    </Section>
  );
}

const st = StyleSheet.create({
  unnamed: { minHeight: 32, paddingHorizontal: 12, borderRadius: 999, justifyContent: 'center', backgroundColor: colors.fill, borderWidth: 1, borderColor: colors.line, borderStyle: 'dashed' },
  confirmOverlay: { flex: 1, backgroundColor: 'rgba(10,6,22,0.85)', alignItems: 'center', justifyContent: 'center', padding: 16 },
  confirmCard: { width: '100%', maxWidth: 380, gap: 12, padding: 20, borderRadius: radius.lg, backgroundColor: colors.surface, borderWidth: 1, borderColor: colors.lineStrong },
  undecided: { gap: 2, padding: 10, borderRadius: radius.md, backgroundColor: colors.coralDim },
  // Fond rose sombre plein : « À répondre » en rose se lit (AA, 5:1 ; le voile rose translucide ne donnait que 4,3:1).
  pill: { paddingHorizontal: 10, paddingVertical: 4, borderRadius: 999, backgroundColor: colors.accentDim },
  // Texte sombre sur néon plein (sur le fond translucide, « EN TÊTE » était illisible : contraste 1,2).
  // Rose foncé du thème (texte blanc lisible), plus l'ancien rose néon.
  pillLead: { backgroundColor: colors.action },
  subRow: { paddingTop: 4 },
  // ± : 44 × 44 au moins (cible tactile Apple), pas seulement 44 de haut.
  stepBtn: { minWidth: 44, paddingHorizontal: 0 },
  person: { maxWidth: '100%', flexDirection: 'row', alignItems: 'center', gap: 6, paddingLeft: 3, paddingRight: 10, paddingVertical: 3, borderRadius: 999, backgroundColor: colors.surface2 },
  viaLink: { borderWidth: 1, borderColor: colors.coral },
  pollFill: { position: 'absolute', left: 0, top: 0, bottom: 0, right: 0, borderRadius: 0 },
  pressed: { transform: [{ scale: 0.98 }] },
  reportLink: { alignSelf: 'flex-end', marginLeft: 'auto', paddingVertical: 2, paddingHorizontal: 4, minHeight: 44, minWidth: 44, justifyContent: 'center' },
  note: { padding: 10, borderRadius: radius.sm, backgroundColor: colors.bg, borderLeftWidth: 3, borderLeftColor: colors.lineStrong },
  radio: { width: 18, height: 18, borderRadius: 9, borderWidth: 2, alignItems: 'center', justifyContent: 'center' },
  radioDot: { width: 8, height: 8, borderRadius: 4, backgroundColor: colors.accent },
});
