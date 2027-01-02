import { router, Stack, useFocusEffect, useLocalSearchParams } from 'expo-router';
import { useCallback, useEffect, useMemo, useRef, useState } from 'react';
import { Linking, Pressable, StyleSheet, useWindowDimensions, View } from 'react-native';

import { AIEventSteps } from '@/components/AIEventSteps';
import { AttendanceEditor } from '@/components/AttendanceEditor';
import { AttendeesBadge } from '@/components/AttendeesBadge';
import { BarEntry } from '@/components/bar/BarEntry';
import { PendingPayments } from '@/components/PendingPayments';
import { RejectProposal } from '@/components/RejectProposal';
import { ReportSheet } from '@/components/ReportSheet';
import { TicketCard } from '@/components/TicketCard';
import { TicketsManager } from '@/components/TicketsManager';
import { CalendarButton } from '@/components/CalendarButton';
import { EventGiftsLink } from '@/components/EventGifts';
import { barOn, compagnonOn, coversOn, discussionsOn, invitesV2On, pronosOn, souvenirsOn, storeApp } from '@/lib/features';
import { drinkyEvent, fetchVipGroupId, storeHiddenLabel, storePublic } from '@/lib/storeEvents';
import { coverDeleted } from '@/lib/eventCover';
import { GuestListCard } from '@/components/GuestListCard';
import { AnnounceStatusCard } from '@/components/AnnounceStatusCard';
import { InviteLinkCard } from '@/components/InviteLinkCard';
import { parseIds } from '@/components/InviteStep';
import { LinkedText } from '@/components/LinkedText';
import { NameLinks } from '@/components/NameLinks';
import { CarpoolCard } from '@/components/CarpoolCard';
import { EventCover } from '@/components/CoverSheet';
import { EventPronos } from '@/components/pronos/EventPronos';
import { MySouvenirs } from '@/components/souvenirs/MySouvenirs';
import { SouvenirsCard } from '@/components/souvenirs/SouvenirsCard';
import { EventChatButton, EventChatEntry, useEventChatPrefs } from '@/components/EventChatEntry';
import { NotifyBanner } from '@/components/NotifyBanner';
import { BringSection, DatePollSection, ParticipantsSection, PollSection, RsvpCard } from '@/components/EventSections';
import { Badge, Button, Card, Cascade, ConfirmButton, ErrorText, HeaderAction, HeaderBack, Screen, s, Section, Skeleton, T, Title, Toast } from '@/components/ui';
import { fetchAttendance, localAttendance } from '@/lib/attendance';
import { datesToAdd, settleNativeDates } from '@/lib/calendar';
import { useAuth, useMe } from '@/lib/auth';
import { personLabel, useContactNames, withContactNames } from '@/lib/contactNames';
import { useLivePing, useQuery, useRealtime } from '@/lib/data';
import { GONE_TEXT, isGoneError, isNetworkError } from '@/lib/errors';
import { eventPeopleIds, undecidedNames } from '@/lib/eventPeople';
import { useLiveRefresh, useOnline, usePaymentsTick, useSlowLoad } from '@/lib/connectivity';
import { mapsHref } from '@/lib/links';
import { createdLine, formatLongDay, formatShort, formatTime, formatUntil, plural, relativeDay } from '@/lib/format';
import { onBlocksChanged, type ReportTarget } from '@/lib/moderation';
import { must, supabase } from '@/lib/supabase';
import { NATIVE_CHAT_CLOSED, openEventChat, sendEventToFriend } from '@/lib/nativeChat';
import { repeatLabel, type Series } from '@/lib/recurrence';
import { CHAT_FOR_GUESTS, CHAT_FOR_VOTERS } from '@/lib/chats';
import { colors, radius } from '@/lib/theme';
import { ticketRelevant, chf } from '@/lib/tickets';
import type { BringItem, Category, DateOption, DateVoteRow, EventRow, Message, Poll, PollOption, Rsvp, Tag } from '@/lib/types';
import { plusOnesLabel } from '@/lib/types';
import { notifyWallet } from '@/lib/wallet';
import type { NamedPerson } from '@/components/NameLinks';

type Full = EventRow & {
  category: Category | null;
  author: { id?: string; display_name: string } | null;
  event_tags: { tags: Tag }[];
  event_organizers: { user_id: string }[];
  rsvps: Rsvp[];
  date_options: (DateOption & { date_votes: DateVoteRow[] })[];
  polls: (Poll & { poll_options: PollOption[] })[];
  bring_items: BringItem[];
  event_groups: { group_id: string }[];
};

/** Le temps réel accepte au plus 100 valeurs dans un filtre « in ». */
/** Le lieu que met l'IA quand on le dit « à définir » (app/ai_events.py LATER_PLACE). */
const PLACE_LATER = 'Lieu à définir';
/** Comment on paie (réglage de l'organisateur, 15.11.2026), sous le prix de la fiche. */
const PAY_MODE_LINE = { organizer: 'À payer à l’organisateur', online: 'Paiement en ligne', on_site: 'À payer sur place' } as const;
const REALTIME_IN_MAX = 100;
/** Relecture de la fiche tant qu'elle est visible : covoiturage, demandes à accepter (hors temps réel). */
const LIVE_REFRESH_MS = 45_000;
/** En dessous (ou texte agrandi), les actions d'en-tête passent en icônes : le retour « ‹ Événements » garde sa place. */
const NARROW_HEADER_WIDTH = 380;
/** Avec « ✨ IA » (app iPhone, organisateur) : il faut environ 460 pt pour tout écrire (recette du 10.11 : chevauchement). */
const NARROW_HEADER_WIDTH_WITH_AI = 470;

/** Lien à partager : ouvre Party sur cet événement (page publique pour qui n'est pas membre). */
async function sharePublicLink(ev: Pick<EventRow, 'id' | 'title'>): Promise<string> {
  const url = `${location.origin}/?tab=events&event=${ev.id}`;
  try {
    if (navigator.share) { await navigator.share({ title: ev.title, url }); return ''; }
  } catch (e) {
    if (e instanceof Error && e.name === 'AbortError') return '';  // partage annulé
  }
  try {
    await navigator.clipboard.writeText(url);
    return 'Lien copié';
  } catch {
    return url;  // copie refusée : on l'affiche pour une copie manuelle
  }
}

export default function EventScreen() {
  // ?step=online : étape 3 de l'assistant IA ; &invite=link : la feuille « Inviter » s'ouvre (lien prêt, ?suggested= cochés) ;
  // &invite=more : la carte « Invités » passe en tête (publié pour un groupe).
  // ?souvenirs=1 : la story des Souvenirs (notification du dévoilement) ; ?souvenirs=review : la relecture (photo signalée).
  const { id, step, invite, suggested, souvenirs } = useLocalSearchParams<{ id: string; step?: string; invite?: string; suggested?: string; souvenirs?: string }>();
  const me = useMe();
  const { can } = useAuth();
  const { width, fontScale } = useWindowDimensions();
  const isAdmin = can('events.manage_all');
  const [error, setError] = useState<string | null>(null);
  const [shareNote, setShareNote] = useState('');
  const [report, setReport] = useState<ReportTarget | null>(null);
  /** Paiement confirmé (« Reçu ») : il remet aussi le billet, la liste « Billets QR » se relit. */
  const [paymentsSeen, setPaymentsSeen] = useState(0);

  // Campagne 2 (07.11) : seul l'événement est obligatoire (must) ; le reste (sondages, profils, messages…) se lit avec un
  // repli, et seulement pour CET événement (avant : tous les profils, résultats et votes de Party à chaque ouverture).
  const { data: loaded, reload, error: loadError } = useQuery(async () => {
    const [ev, messages, mute, links, attendance, groupNames, blocks] = await Promise.all([
      supabase
        .from('events')
        .select(
          '*, category:categories(*), author:profiles!events_created_by_fkey(id, display_name), event_tags(tags(*)), event_organizers(user_id), rsvps(*), date_options(*, date_votes(*)), polls(*, poll_options(*)), bring_items(*, bring_claims(user_id, quantity)), event_groups(group_id), series:event_series(frequency, every, until, stopped_at)',
        )
        .eq('id', id)
        .single(),
      // Contrôle Apple du 16.12 (1.2) : jamais le dernier message d'une personne bloquée ; on garde le premier permis
      // parmi les 10 derniers (comme la discussion et la liste des Discussions).
      supabase.from('messages').select('*').eq('event_id', id).is('deleted_at', null).order('created_at', { ascending: false }).limit(10),
      supabase.from('event_mutes').select('event_id').eq('event_id', id).eq('user_id', me.id),
      // Invités (lisibles par les organisateurs et les admins) : ceux arrivés par le lien sont en orange dans « Qui vient ? »,
      // et tous, même sans réponse, se trouvent dans Présences › « Ajouter quelqu'un » (test réel du bar, 10.11).
      supabase.from('event_invites').select('user_id, via_link').eq('event_id', id),
      // Pastille des présents : totaux exacts même si la liste des participants est cachée.
      fetchAttendance([id]).catch(() => new Map()),
      // Noms des groupes invités : lisibles par qui voit l'événement, même sans faire partie du groupe.
      supabase.rpc('event_group_names', { e: id }),
      // Personnes que j'ai bloquées (RLS : les miennes seulement) ; en cas d'échec, aucune (la base reste la garde).
      supabase.from('direct_blocks').select('blocked_id').then((r) => (r.data ?? []) as { blocked_id: string }[], () => []),
    ]);
    const event = must(ev) as unknown as Full;
    const pollIds = event.polls.map((p) => p.id);
    const [[results, allVotes], blockedAuthor] = await Promise.all([
      pollIds.length
        ? Promise.all([
            supabase.from('poll_results').select('*').in('poll_id', pollIds),
            supabase.from('poll_votes').select('option_id, user_id').in('poll_id', pollIds),
          ])
        : Promise.resolve([{ data: [] }, { data: [] }] as const),
      // Contrôle Apple tour 7 (1.2) : blocage entre l'auteur et moi, dans un sens ou dans l'autre (blocked_with).
      event.created_by && event.created_by !== me.id
        ? supabase.rpc('blocked_with', { target: event.created_by }).then((r) => r.data === true, () => false)
        : Promise.resolve(false),
    ]);
    const votes = (allVotes.data ?? []) as { option_id: string; user_id: string }[];
    const blocked = new Set(blocks.map((b) => b.blocked_id));
    const msgs = ((messages.data ?? []) as Message[]).filter((m) => !blocked.has(m.user_id)).slice(0, 1);
    const invites = (links.data ?? []) as { user_id: string; via_link: boolean }[];
    // Noms déjà connus (moi, l'auteur, lu avec l'événement) : pas de requête de plus pour eux. Un événement tout juste
    // publié n'a qu'eux ; la lecture des profils, lente pour un Guest (règle d'accès qui parcourt tous les événements),
    // gardait la fiche en squelette plusieurs secondes (recette du 27.11).
    const known = new Map<string, string>(me.display_name ? [[me.id, me.display_name]] : []);
    const author = (event as { author?: { id?: string; display_name?: string } | null }).author;
    if (author?.id && author.display_name) known.set(author.id, author.display_name);
    // Les invités sans réponse (seulement dans Présences › « Ajouter quelqu'un ») : lus ensuite, sans retenir la fiche
    // (un événement de groupe tout juste publié en compte des dizaines).
    const peopleIds = eventPeopleIds(event, votes, msgs).filter((p) => !known.has(p));
    const lateIds = [...new Set(invites.map((i) => i.user_id))].filter((p) => !known.has(p) && !peopleIds.includes(p));
    const members = peopleIds.length ? await supabase.from('profiles').select('id, display_name').in('id', peopleIds) : { data: [] };
    return {
      event,
      lateIds,
      names: new Map([...known, ...((members.data ?? []) as { id: string; display_name: string }[]).map((m) => [m.id, m.display_name] as const)]),
      results: (results.data ?? []) as { poll_id: string; option_id: string; votes: number }[],
      myVotes: new Set(votes.filter((v) => v.user_id === me.id).map((v) => v.option_id)),
      allVotes: votes,
      messages: msgs,
      muted: (mute.data ?? []).length > 0,
      viaLink: new Set(invites.filter((l) => l.via_link).map((l) => l.user_id)),
      attendance: attendance.get(id) ?? null,
      groupNames: ((groupNames.data ?? []) as string[]).join(', '),
      blockedAuthor,
      invitedMe: invites.some((i) => i.user_id === me.id),
      vip: storeApp ? await fetchVipGroupId() : null,
      loadedAt: Date.now(),
    };
  }, [id, me.id]);
  // Bloquer / débloquer l'auteur depuis son mini-profil : la fiche se relit aussitôt. Discussion native refermée (on a pu y
  // bloquer quelqu'un) : relue aussi, la carte « Discussion » ne garde jamais son dernier message.
  useEffect(() => onBlocksChanged(reload), [reload]);
  // Retour sur la fiche (Modifier › Enregistrer revient à elle, 16.12) : relue aussitôt, sans attendre le temps réel.
  const focused = useRef(false);
  useFocusEffect(useCallback(() => {
    if (focused.current) reload();
    focused.current = true;
  }, [reload]));
  useEffect(() => {
    if (typeof window === 'undefined') return undefined;
    window.addEventListener(NATIVE_CHAT_CLOSED, reload);
    return () => window.removeEventListener(NATIVE_CHAT_CLOSED, reload);
  }, [reload]);

  // App iPhone : les membres de mon répertoire sous le nom de mes contacts (« Nom · pseudo »), partout sur la page.
  const contacts = useContactNames();
  const [lateNames, setLateNames] = useState<Map<string, string>>(() => new Map());
  const lateKey = (loaded?.lateIds ?? []).filter((p) => !lateNames.has(p)).join(',');
  useEffect(() => {
    if (!lateKey) return undefined;
    let live = true;
    void supabase.from('profiles').select('id, display_name').in('id', lateKey.split(',')).then(({ data: rows }) => {
      if (!live || !rows) return;
      setLateNames((m) => new Map([...m, ...(rows as { id: string; display_name: string }[]).map((r) => [r.id, r.display_name] as const)]));
    });
    return () => { live = false; };
  }, [lateKey]);
  const data = useMemo(() => (loaded
    ? { ...loaded, names: withContactNames(lateNames.size ? new Map([...lateNames, ...loaded.names]) : loaded.names, contacts) }
    : loaded), [loaded, lateNames, contacts]);

  // Temps réel filtré sur CET événement : un vote ailleurs dans Party ne recharge plus la fiche (campagne 2, rapport 10).
  const optionIds = (loaded?.event.date_options ?? []).map((o) => o.id).slice(0, REALTIME_IN_MAX);
  const pollIds = (loaded?.event.polls ?? []).map((p) => p.id).slice(0, REALTIME_IN_MAX);
  const bringIds = (loaded?.event.bring_items ?? []).map((b) => b.id).slice(0, REALTIME_IN_MAX);
  useRealtime(`event-${id}`, [
    { table: 'rsvps', filter: `event_id=eq.${id}` },
    ...(optionIds.length ? [{ table: 'date_votes', filter: `option_id=in.(${optionIds.join(',')})` }] : []),
    ...(pollIds.length ? [{ table: 'poll_votes', filter: `poll_id=in.(${pollIds.join(',')})` }] : []),
    { table: 'messages', filter: `event_id=eq.${id}` },
    // Ce que font les autres dans l'événement, sans recharger (retour du 08.11).
    { table: 'events', filter: `id=eq.${id}` },
    { table: 'bring_items', filter: `event_id=eq.${id}` },
    { table: 'date_options', filter: `event_id=eq.${id}` },
    { table: 'event_organizers', filter: `event_id=eq.${id}` },
    // Avis ead4902642da : arrivées par lien et invitations, groupes.
    { table: 'event_invites', filter: `event_id=eq.${id}` },
    { table: 'event_groups', filter: `event_id=eq.${id}` },
  ], reload);
  // Quantités « Qui amène quoi » dans leur propre canal : une table hors de la publication fait échouer tout son canal
  // (base sans la migration 20261114110000) ; seules les quantités attendraient alors la relecture (tests/test_realtime_channels.py).
  useRealtime(`event-${id}-quantities`, bringIds.length ? [{ table: 'bring_claims', filter: `item_id=in.(${bringIds.join(',')})` }] : [], reload);
  // Bar, billets, paiements, covoiturage : la base envoie un signal à chaque personne concernée (migration 20261116110000).
  useLivePing(id, reload);
  // Retour sur l'app (veille) et relecture régulière de ce qui ne passe pas par le temps réel.
  useLiveRefresh(reload, LIVE_REFRESH_MS);

  const online = useOnline(reload);
  const slow = useSlowLoad(!loaded && !loadError);

  const ev = data?.event;
  // Dates « À confirmer » mises dans le calendrier de l'iPhone (avis 9ddbdea7fe8f) : date fixée ou événement annulé,
  // l'app garde la bonne entrée et retire les autres, sans rien demander.
  const declinedDate = !!ev && ev.rsvps.some((r) => r.user_id === me.id && r.status === 'no');
  useEffect(() => {
    if (ev) void settleNativeDates(ev, undefined, declinedDate);
  }, [ev?.id, ev?.status, ev?.date_mode, ev?.starts_at, ev?.ends_at, ev?.title, declinedDate]);  // eslint-disable-line react-hooks/exhaustive-deps
  // Payant : « J'ai payé » (invité) et « Reçu » (organisateur) apparaissent sans recharger la page. Les billets ne sont pas
  // lisibles en direct (table fermée, fonctions seulement) : relecture légère des deux cartes, page visible seulement.
  const mineYes = !!ev && ev.rsvps.some((r) => r.user_id === me.id && r.status === 'yes');
  const paymentsTick = usePaymentsTick(!!ev && ev.status === 'published' && (ev.price_chf ?? 0) > 0 && (mineYes || isAdmin || ev.created_by === me.id || ev.event_organizers.some((o) => o.user_id === me.id)));
  const isOrganizer = !!ev && (ev.created_by === me.id || ev.event_organizers.some((o) => o.user_id === me.id));
  const canManage = isAdmin || isOrganizer;
  // Discussion réservée à ceux qui viennent (19.11) : Présent / Peut-être et l'organisation ; la base le garantit (RLS).
  const chatMember = !!ev && (canManage || ev.rsvps.some((r) => r.user_id === me.id && (r.status === 'yes' || r.status === 'maybe')));

  const pollData = useMemo(() => {
    if (!data) return new Map<string, { results: Map<string, number> | null; voters: Map<string, NamedPerson[]> }>();
    const out = new Map<string, { results: Map<string, number> | null; voters: Map<string, NamedPerson[]> }>();
    for (const p of data.event.polls) {
      const rows = data.results.filter((r) => r.poll_id === p.id);
      const voters = new Map<string, NamedPerson[]>();
      for (const o of p.poll_options) {
        voters.set(o.id, data.allVotes.filter((v) => v.option_id === o.id).map((v) => ({ id: v.user_id, label: data.names.get(v.user_id) ?? '?' })));
      }
      out.set(p.id, { results: rows.length ? new Map(rows.map((r) => [r.option_id, r.votes])) : null, voters });
    }
    return out;
  }, [data]);

  // Discussion (17.11) : mes non-lus et ma cloche, relus à chaque relecture de la fiche (temps réel, signal event:<id>).
  const chat = useEventChatPrefs(id, !!ev?.forum_enabled && ev?.status === 'published' && chatMember, data?.loadedAt);

  if (!data || !ev) {
    if (!loadError && online && !slow) return <EventSkeleton />;
    return <LoadProblem error={loadError} online={online} onRetry={reload} />;
  }
  // Contrôle Apple tour 7 (1.2) : l'événement d'une personne bloquée (dans un sens ou dans l'autre), ouvert par un lien,
  // est indisponible, sauf si j'en fais partie (réponse, invitation, organisation).
  if (data.blockedAuthor && !canManage && !data.invitedMe && !ev.rsvps.some((r) => r.user_id === me.id)) {
    return <LoadProblem error={BLOCKED_UNAVAILABLE} online onRetry={() => router.replace('/')} />;
  }
  // App App Store (refus Apple 1.4.3) : un événement public « à boisson » ouvert par un lien, où je ne suis pour rien, ne
  // s'affiche pas (même règle que la liste, lib/storeEvents.ts).
  // Réservé aux Membres Vendredi Party = public ici ; une invitation compte comme pour la liste (contrôle Apple tour 7).
  if (storeApp && storePublic(ev, data.vip) && !canManage && !data.invitedMe && !ev.rsvps.some((r) => r.user_id === me.id)
    && drinkyEvent(ev as unknown as Parameters<typeof drinkyEvent>[0])) {
    return <LoadProblem error={STORE_UNAVAILABLE} online onRetry={() => router.replace('/')} />;
  }

  const published = ev.status === 'published';
  // 22.11 : le créateur modifie toujours (publié : la base le remet en validation) ; events.edit_others : les autres.
  const canEdit = isAdmin || (can('events.edit_others') && ev.status !== 'draft')
    || (isOrganizer && (ev.status !== 'published' || can('events.edit_own_published') || ev.created_by === me.id));
  // App iPhone et droit IA : « ✨ IA » ouvre l'écran natif où l'on dit ce qui change (« décale à 21h »…).
  const native = (globalThis as { PartyNative?: { ai?: { editEvent?: (id: string) => void } } }).PartyNative;
  // App App Store : jamais une étiquette à boisson (« #bar », refus 1.4.3) ni de jeu (« #jeux ») sur la fiche, comme dans
  // les filtres.
  const shownTags = ev.event_tags.filter(({ tags: t }) => !!t && !storeHiddenLabel(t.name));
  // App App Store : pas de « ✨ IA » sur la fiche (l'exemple natif du build 216 citait des bouteilles de vin, refus 1.4.3).
  const aiEdit = !storeApp && can('ai.use') && native?.ai?.editEvent ? (id: string) => native.ai!.editEvent!(id) : null;
  const narrow = width < (aiEdit && canEdit ? NARROW_HEADER_WIDTH_WITH_AI : NARROW_HEADER_WIDTH) || fontScale > 1.15;

  const chatOn = !!ev.forum_enabled && published;
  // Dans l'app iPhone : la discussion native (façon WhatsApp) ; ailleurs, sa page. L'ouvrir la lit : pastille à zéro.
  const openChat = () => {
    if (chat.prefs) chat.setPrefs({ ...chat.prefs, unread: 0 });
    openEventChat(ev.id, (path) => router.push(path));
  };

  async function run(p: PromiseLike<{ error: { message: string } | null }>) {
    const { error } = await p;
    setError(error?.message ?? null);
    reload();
  }

  const toggleMute = () =>
    run(
      data.muted
        ? supabase.from('event_mutes').delete().eq('event_id', ev.id).eq('user_id', me.id)
        : supabase.from('event_mutes').insert({ event_id: ev.id, user_id: me.id }),
    );

  // Événement récurrent (16.11) : une date à la fois, la suivante après celle-ci.
  const series = (ev as { series?: Series | null }).series ?? null;
  const people = data.attendance ?? localAttendance(ev.rsvps, data.names);
  const heads = people.going;
  // Personnes notées à la main sans compte (26.11) : la base les compte dans event_attendance ; quand on lit toutes les
  // réponses (liste visible ou organisation), l'écart avec les réponses lisibles est exactement leur nombre. Jamais leur nom.
  const readsAll = ev.show_participants || canManage;
  const visibleHeads = ev.rsvps.filter((r) => r.status === 'yes' && !r.waitlisted).reduce((n, r) => n + 1 + r.plus_ones, 0);
  const withoutAccount = data.attendance && readsAll
    ? { yes: Math.max(0, data.attendance.going - visibleHeads), maybe: Math.max(0, data.attendance.maybe - ev.rsvps.filter((r) => r.status === 'maybe').length) }
    : { yes: 0, maybe: 0 };
  const past = !!ev.starts_at && new Date(ev.ends_at ?? ev.starts_at).getTime() < data.loadedAt - 6 * 3600_000;
  // Lien du lieu saisi librement : seulement http(s) (jamais javascript:/data:), sinon la recherche Plans.
  // « Lieu à définir » (avis 2237524ab14b) : la date est réservée, pas encore d'itinéraire.
  const placeLater = ev.location_name === PLACE_LATER && !ev.location_address;
  const mapsUrl = placeLater ? null : mapsHref(ev.location_url, ev.location_address);
  const mine = ev.rsvps.find((r) => r.user_id === me.id);
  // Sondage de dates : le même bouton abonne l'agenda ; les dates votées Oui / Si besoin y arrivent ensuite toutes seules.
  const myDateVotes = Object.fromEntries(ev.date_options.map((o) => [o.id, o.date_votes.find((v) => v.user_id === me.id)?.vote ?? null]));
  const createdText = createdLine(ev.date_mode === 'poll', ev.created_at, ev.updated_at, ev.date_options.map((o) => o.created_at));
  const pollDates = ev.date_mode === 'poll' ? datesToAdd(ev.date_options, myDateVotes, data.loadedAt) : [];
  const showCalendar = published && mine?.status !== 'no' && (ev.date_mode === 'fixed' ? !!ev.starts_at : pollDates.length > 0);

  const infoRows = [
    ev.price_chf != null ? { k: 'Prix', v: ev.price_chf === 0 ? 'Gratuit' : `${chf(ev.price_chf)} / personne`,
      sub: ev.status === 'cancelled' ? null : [ev.price_chf > 0 ? PAY_MODE_LINE[ev.payment_mode ?? 'organizer'] : null,
        ev.price_chf > 0 && ev.payment_mode !== 'on_site' && ev.payment_open === false ? 'paiement bientôt possible' : null, ev.payment_info].filter(Boolean).join(' · ') || null } : null,
    ev.max_participants
      ? { k: 'Places', v: `${heads} / ${ev.max_participants}`, sub: heads >= ev.max_participants ? (ev.waitlist_enabled ? 'Complet · liste d’attente ouverte' : 'Complet') : plural(ev.max_participants - heads, 'place libre', 'places libres') }
      : ev.date_mode === 'fixed' ? { k: 'Places', v: '∞ Illimité', sub: plural(heads, 'personne inscrite', 'personnes inscrites') } : null,
    ev.date_mode === 'fixed' && ev.allow_plus_ones && ev.max_plus_ones > 0 ? { k: 'Accompagnants', v: plusOnesLabel(ev.max_plus_ones) } : null,
    ev.rsvp_deadline ? { k: 'Réponse avant', v: formatShort(ev.rsvp_deadline) } : null,
  ].filter(Boolean) as { k: string; v: string; sub?: string | null }[];

  return (
    <>
      <Stack.Screen
        options={{
          // Le titre de l'événement est le titre de niveau 1 de la page (plus de h1 vide dans l'en-tête).
          title: ev.title,
          headerTitle: () => null,
          // Ouvert par un lien (rien derrière) : ‹ Événements ramène à la liste ; sinon le ‹ commun de la pile.
          ...(router.canGoBack() ? {} : { headerLeft: () => <HeaderBack label="Événements" onPress={() => router.replace('/')} /> }),
          headerRight: () => (
            <View style={s.row}>
              {/* Écran étroit (360 px, texte agrandi) : l'icône seule, sinon « ‹ Événements » passait sous « 🔔 Sourdine ». */}
              {published ? (
                <HeaderAction label={narrow ? (data.muted ? '🔕' : '🔔') : data.muted ? '🔕 Réactiver' : '🔔 Sourdine'}
                  accessibilityLabel={data.muted ? 'Réactiver les notifications de cet événement' : 'Mettre cet événement en sourdine'} onPress={toggleMute} />
              ) : null}
              {canEdit && aiEdit ? <HeaderAction label={narrow ? '✨' : '✨ IA'} accessibilityLabel="Modifier avec l’IA" onPress={() => aiEdit(ev.id)} /> : null}
              {canEdit ? <HeaderAction prominent label="Modifier" onPress={() => router.push(`/event/${ev.id}/edit`)} /> : null}
            </View>
          ),
        }}
      />
    <Screen edges={[]}>
      {/* Ouverture : l’en-tête puis chaque bloc montent en cascade (une seule fois, pas aux rechargements). */}
      <Cascade>
      {/* Notifications éteintes sur cet appareil : le dire en haut, avec « Activer » (avis c77d117ab172, 13.11). */}
      {published && me.id ? <NotifyBanner /> : null}
      {/* Affiche de l’événement (lue sur la page de l’événement par l’assistant IA) */}
      {/* Couverture (25.11) : l'organisation la change (ma photo, photos libres de droits, image officielle, affiche). */}
      <EventCover eventId={ev.id} url={ev.cover_url} credit={ev.cover_credit} creditUrl={ev.cover_credit_url}
        canEdit={coversOn && canEdit && ev.status !== 'cancelled'} onChanged={reload} />
      {/* En-tête : l’essentiel en un coup d’œil */}
      <View style={{ gap: 10 }}>
        {/* En haut : les étiquettes, et à droite qui vient et combien (donne envie d’en être). Le titre, dessous,
            garde toute la largeur : un long titre ne pousse plus la pastille hors de l’écran. */}
        <View style={st.titleRow}>
          <View style={[s.wrap, st.badges]}>
            {ev.status === 'pending' ? <Badge label="En attente de validation" fg={colors.lavender} bg={colors.lavenderDim} /> : null}
            {ev.status === 'draft' ? <Badge label="Brouillon" fg={colors.textSoft} bg={colors.surface2} /> : null}
            {ev.status === 'rejected' ? <Badge label="Refusé" fg={colors.coralSoft} bg={colors.coralDim} /> : null}
            {ev.status === 'cancelled' ? <Badge label="Annulé" fg={colors.coralSoft} bg={colors.coralDim} /> : null}
            {ev.date_mode === 'poll' ? <Badge label="Date à définir" fg={colors.coralSoft} bg={colors.coralDim} /> : null}
            {ev.category ? <Badge label={ev.category.name} fg={colors.onAccent} bg={ev.category.color} /> : null}
          </View>
          {published && ev.date_mode === 'fixed' ? <AttendeesBadge attendance={people} large past={past} /> : null}
        </View>
        <Title level={1} size={32} style={{ lineHeight: 36 }}>{ev.title}</Title>
        {/* La discussion est un onglet de l'événement : atteinte d'ici sans faire défiler. */}
        {chatOn && chatMember ? <EventChatButton chat={chat} onOpen={openChat} /> : null}
        {ev.visibility === 'invited' ? (
          <T muted size={13}>
            🔒 Sur invitation{data?.groupNames ? ` · ${data.groupNames}` : ''}
          </T>
        ) : !ev.public_link ? (
          <T muted size={13}>👥 Groupe Vendredi Party{data?.groupNames ? ` + ${data.groupNames}` : ''}</T>
        ) : null}
        {ev.public_link && published ? (
          <View style={s.row}>
            <T muted size={13} style={{ flex: 1 }}>🌍 Public : tous les comptes Party et toute personne qui a le lien{shareNote && shareNote !== 'Lien copié' ? ` · ${shareNote}` : ''}</T>
            <Button small variant="secondary" label="Partager le lien" onPress={async () => setShareNote(await sharePublicLink(ev))} />
          </View>
        ) : null}
        {/* Discussions v2 (18.11) : la carte de la soirée dans un message à un ami (« Nouveau message », natif dans l'app iPhone). */}
        {published && discussionsOn ? (
          <Button small variant="secondary" label="📨 Envoyer à un ami" accessibilityLabel="Envoyer à un ami" style={{ alignSelf: 'flex-start' }}
            onPress={() => sendEventToFriend(ev.id, (path) => router.push(path))} />
        ) : null}

        {ev.date_mode === 'fixed' && ev.starts_at ? (
          <View style={st.keyRow}>
            <View style={st.keyIcon}><T size={16}>📅</T></View>
            <View style={{ flex: 1 }}>
              <T weight="bold" size={16}>{formatLongDay(ev.starts_at)} · {formatTime(ev.starts_at)}</T>
              <T muted size={13}>
                {relativeDay(ev.starts_at)}{ev.ends_at ? ` · ${formatUntil(ev.starts_at, ev.ends_at)}` : ''}
              </T>
              {series && !series.stopped_at ? (
                <T size={13} color={colors.textSoft}>🔁 {repeatLabel(series, ev.starts_at)} · la suivante s’affiche après celle-ci</T>
              ) : null}
            </View>
          </View>
        ) : null}
        {ev.location_name || ev.location_address ? (
          <Pressable
            accessibilityRole={mapsUrl ? 'link' : undefined}
            disabled={!mapsUrl}
            onPress={() => mapsUrl && Linking.openURL(mapsUrl)}
            style={({ pressed }) => [st.keyRow, pressed && { opacity: 0.75 }]}
          >
            <View style={st.keyIcon}><T size={16}>📍</T></View>
            <View style={{ flex: 1 }}>
              <T weight="bold" size={16}>{ev.location_name ?? ev.location_address}</T>
              {ev.location_name && ev.location_address ? <T muted size={13}>{ev.location_address}</T> : null}
              {placeLater ? <T muted size={13}>L’organisateur l’ajoutera plus tard.</T> : null}
            </View>
            {mapsUrl ? <T size={13} weight="bold" color={colors.accent}>Itinéraire ›</T> : null}
          </Pressable>
        ) : null}

        {/* « À propos » juste après le lieu : on lit de quoi il s'agit avant de répondre (demande de l'admin, 08.11). */}
        {ev.description ? (
          <Section title="À propos">
            <LinkedText text={ev.description} color={colors.textSoft} style={{ lineHeight: 22 }} />
          </Section>
        ) : null}

        {showCalendar ? <CalendarButton event={ev} dates={pollDates} answer={`${mine?.status ?? ''}${Object.values(myDateVotes).join(',')}`} prominent={mine?.status === 'yes' || mine?.status === 'maybe'} /> : null}

        {ev.status === 'cancelled' ? (
          <View style={[st.notice, { backgroundColor: colors.coralDim }]}>
            <T color={colors.coralSoft} weight="semibold">Cet événement a été annulé.</T>
          </View>
        ) : null}
        {ev.status === 'rejected' && ev.rejection_reason ? <T color={colors.coralSoft}>Motif du refus : {ev.rejection_reason}</T> : null}
      </View>

      {/* « Créer avec l'IA », étape 3 : c'est en ligne, et tout se modifie ici. */}
      {step === 'online' && canManage && (published || ev.status === 'pending') ? (
        <Card style={{ backgroundColor: colors.accentDim, borderColor: '#5A2346' }}>
          <AIEventSteps current={3} />
          <T weight="bold" size={17}>{!published ? 'Envoyé pour validation' : invite === 'link' ? 'C’est en ligne : envoie le lien à tes invités' : 'C’est en ligne !'}</T>
          <T size={13} color={colors.textSoft}>
            {published ? 'Tu peux tout changer toi-même : « Modifier » en haut' : 'Il sera visible une fois validé par un admin. Tu peux encore tout changer : « Modifier » en haut'}
            {invitesV2On && published ? ', et inviter d’autres personnes ou envoyer un lien avec la carte « Invités ».' : '.'}
            {!published && ev.visibility === 'invited' ? ' Le lien à partager à tes invités sera disponible dès la validation.' : ''}
          </T>
        </Card>
      ) : null}
      {/* Brouillon (assistant IA ou formulaire) : choisir les invités puis publier, comme l'étape 2 de l'assistant. */}
      {ev.status === 'draft' && canManage ? (
        <Card>
          <T weight="semibold">Ce brouillon n’est visible que par toi.</T>
          <Button label="Inviter et publier" onPress={() => router.push(`/event/${ev.id}/invite`)} />
        </Card>
      ) : null}

      {/* Invitations v2 (bêta) : qui vient, qui n'a pas répondu, les liens envoyés ; « + » pour inviter. */}
      {/* Invitations v2 éteintes : juste publié sur invitation, le lien à partager en tête de fiche. */}
      {!invitesV2On && canManage && published && ev.visibility === 'invited' && step === 'online' ? <InviteLinkCard kind="event" id={ev.id} /> : null}


      {ev.status === 'pending' && can('events.approve') ? (
        <Card style={{ backgroundColor: colors.lavenderDim, borderColor: '#4A3F78' }}>
          <T weight="semibold">Cette proposition attend ta validation.</T>
          <RejectProposal eventId={ev.id} onDone={(failed) => { setError(failed); reload(); }}
            extra={<Button small label="Approuver" style={{ flex: 1 }} onPress={() => run(supabase.rpc('approve_event', { e: ev.id }))} />} />
        </Card>
      ) : null}

      {/* L’action principale passe avant les détails */}
      {ev.date_mode === 'poll' ? (
        <DatePollSection
          event={ev}
          me={me.id}
          canManage={canManage && published}
          options={ev.date_options}
          votes={ev.date_options.flatMap((o) => o.date_votes)}
          names={data.names}
          undecided={canManage ? undecidedNames(ev, data.names) : []}
          onChange={reload}
        />
      ) : published && can('events.rsvp') ? (
        <RsvpCard event={ev} me={me.id} rsvps={ev.rsvps} onChange={reload} organizer={isOrganizer} extraHeads={withoutAccount.yes} />
      ) : null}
      {mine?.status === 'yes' && ticketRelevant(ev, data.loadedAt) ? (
        <TicketCard event={ev} me={me} answerKey={`${mine.status}:${mine.waitlisted}:${mine.plus_ones}:${paymentsTick}`} />
      ) : null}
      {/* Souvenirs (24.11) : appareil jetable de la soirée, dévoilé en story ; l'état vient de souvenir_counter. */}
      {souvenirsOn && published && ev.souvenirs_enabled ? <SouvenirsCard eventId={ev.id} title={ev.title} open={souvenirs} /> : null}
      {/* Annulé : ni dévoilement ni story, mais mes photos restent (souvenir_mine) : les retrouver ou les supprimer ici. */}
      {souvenirsOn && ev.status === 'cancelled' && ev.souvenirs_enabled ? <MySouvenirs eventId={ev.id} hideWhenEmpty /> : null}
      {/* Sondages juste après « Présent / Absent » (demande de l'admin, 17.11) : ils étaient trop bas. */}
      {ev.polls
        .sort((a, b) => a.sort - b.sort)
        .map((p) => (
          <PollSection
            key={p.id}
            poll={p}
            options={p.poll_options}
            results={pollData.get(p.id)?.results ?? null}
            voters={pollData.get(p.id)?.voters ?? new Map()}
            myVotes={new Set(p.poll_options.filter((o) => data.myVotes.has(o.id)).map((o) => o.id))}
            me={me.id}
            canManage={canManage}
            canParticipate={published}
            canVote={ev.date_mode !== 'fixed' || chatMember}
            onChange={reload}
          />
        ))}
      {/* Discussion façon WhatsApp (17.11) : dernier message, non-lus, cloche des notifications ; haut placée. */}
      {chatOn && chatMember ? (
        <EventChatEntry eventId={ev.id} chat={chat} me={me.id} last={data.messages[0] ?? null}
          authorName={data.messages[0] ? data.names.get(data.messages[0].user_id) ?? '?' : ''} onOpen={openChat} />
      ) : chatOn ? (
        <T size={14} color={colors.muted} style={{ paddingHorizontal: 4 }}>💬 {ev.date_mode === 'poll' ? CHAT_FOR_VOTERS : CHAT_FOR_GUESTS}</T>
      ) : null}
      {/* Ordre de la fiche (demande de l'admin, 12.11) : description, ta réponse, puis la carte Invités (repliée).
          Invités (avis 83ebee37aa0f, 11.11) : le même menu ; un invité y voit les chiffres seulement (aucun nom) et ses liens. */}
      {invitesV2On && canManage && published ? (
        <GuestListCard event={ev} me={{ id: me.id, display_name: me.display_name ?? '' }} refreshKey={data} onChanged={reload}
          openSheet={step === 'online' && invite === 'link'} headline={step === 'online' && invite === 'link' ? 'C’est en ligne : envoie le lien à tes invités' : undefined}
          initialPeople={step === 'online' && invite === 'link' ? parseIds(suggested) : []} />
      ) : null}
      {/* Événement de groupe : où en est l'annonce (« Prévenir le groupe », validation de l'admin du groupe, 06.11). */}
      {canManage && published && !ev.public_link && ((ev.event_groups ?? []).length || ev.visibility === 'all') ? (
        <AnnounceStatusCard eventId={ev.id} groupIds={(ev.event_groups ?? []).map((g) => g.group_id)} vip={ev.visibility === 'all'}
          names={data.groupNames || (ev.visibility === 'all' ? 'Membres Vendredi Party' : undefined)}
          announceOn={!!ev.announce_group} refreshKey={ev.updated_at} onChanged={reload} />
      ) : null}
      {invitesV2On && !canManage && published ? (
        <GuestListCard event={ev} me={{ id: me.id, display_name: me.display_name ?? '' }} refreshKey={data} onChanged={reload} quietOnError />
      ) : null}
      {/* Covoiturage (avis 34d5c07f2e56, 11.11) : option de l'organisateur, pour les participants. */}
      {ev.carpool_enabled && published ? <CarpoolCard eventId={ev.id} answer={mine?.status ?? ''} refreshKey={data} /> : null}
      {/* Bar de la soirée : solde EN GRAND du présent, « Scanner au bar » du barman. */}
      {barOn && published ? <BarEntry eventId={ev.id} zone="guest" answer={mine?.status ?? ''} /> : null}

      {infoRows.length ? (
        <Card>
          {infoRows.map((r, i) => (
            <View key={r.k} style={[s.rowBetween, { alignItems: 'flex-start' }, i > 0 && st.divided]}>
              <T muted size={14}>{r.k}</T>
              <View style={{ flexShrink: 1, alignItems: 'flex-end' }}>
                <T weight="semibold" style={{ textAlign: 'right' }}>{r.v}</T>
                {r.sub ? <LinkedText text={r.sub} muted size={13} style={{ textAlign: 'right' }} /> : null}
              </View>
            </View>
          ))}
        </Card>
      ) : null}

      {ev.date_mode === 'fixed' && published ? <ParticipantsSection event={ev} me={me.id} rsvps={ev.rsvps} names={data.names} viaLink={data.viaLink} withoutAccount={withoutAccount} /> : null}
      {ev.date_mode === 'fixed' && published && canManage ? (
        <AttendanceEditor event={ev} rsvps={ev.rsvps} names={data.names} me={me.id} onChange={reload} refreshKey={data.loadedAt} />
      ) : null}
      {ev.date_mode === 'fixed' && published && canManage ? (
        <TicketsManager eventId={ev.id} enabled={!!ev.tickets_enabled} canToggle onToggled={reload}
          refreshKey={`${paymentsSeen}|${ev.rsvps.map((r) => `${r.user_id}:${r.status}:${r.waitlisted}`).join(',')}`} />
      ) : null}
      {ev.date_mode === 'fixed' && published && canManage && (ev.price_chf ?? 0) > 0 && (ev.payment_mode ?? 'organizer') !== 'on_site' ? (
        <PendingPayments eventId={ev.id} price={ev.price_chf!} online={ev.payment_mode === 'online'} refreshKey={`${paymentsTick}|${ev.rsvps.map((r) => `${r.user_id}:${r.status}`).join(',')}`}
          onConfirmed={() => setPaymentsSeen((n) => n + 1)} />
      ) : null}

      <BringSection items={ev.bring_items} me={me.id} eventId={ev.id} names={data.names} canParticipate={published} onChange={reload} />

      {/* Pronos de la soirée (avis f071c5f46e3d, 17.11) : pour l'honneur, participants et organisation. */}
      {published && pronosOn ? <EventPronos eventId={ev.id} /> : null}

      <T muted size={13}>Proposé par {ev.author ? (
        <NameLinks people={[{ id: ev.author.id ?? ev.created_by, label: personLabel(contacts, ev.author.id ?? ev.created_by, ev.author.display_name).primary || '?' }]} size={13} />
      ) : '?'}{data.muted ? ' · notifications coupées pour cet événement' : ''}</T>
      {shownTags.length ? (
        <View style={s.wrap}>
          {shownTags.map(({ tags: t }) => <T key={t.id} size={13} weight="semibold" color={t.color}>#{t.name}</T>)}
        </View>
      ) : null}
      {/* Apple 1.2 : titre, description et photo sont du contenu de membre ; tout le monde peut les signaler sauf l'auteur. */}
      {ev.created_by !== me.id ? (
        <Button small variant="ghost" label="Signaler cet événement" style={{ alignSelf: 'flex-start' }}
          onPress={() => setReport({ kind: 'event', id: ev.id, label: 'cet événement' })} />
      ) : null}

      <ErrorText error={error} />
      {compagnonOn && published && ev.date_mode === 'fixed' ? <EventGiftsLink eventId={ev.id} canManage={canManage} /> : null}
      {!invitesV2On && canManage && published && ev.visibility === 'invited' && step !== 'online' ? <InviteLinkCard kind="event" id={ev.id} /> : null}
      {canManage && published ? (
        <View style={st.orgZone}>
          <T muted size={12} weight="bold">ZONE ORGANISATEUR</T>
          {ev.date_mode === 'fixed' && ev.tickets_enabled ? (
            <Button label="📷 Scanner les billets" onPress={() => router.push(`/event/${ev.id}/scan`)} />
          ) : ev.date_mode === 'fixed' && (ev.price_chf ?? 0) > 0 && ev.payment_mode === 'on_site' ? (
            <Button label="Entrée : arrivées et paiements" variant="secondary" onPress={() => router.push(`/event/${ev.id}/scan`)} />
          ) : null}
          {barOn ? <BarEntry eventId={ev.id} zone="organizer" /> : null}
          {/* La base exige le droit de modifier pour annuler, sauf pour le créateur (campagne 2, lot A) : un co-organisateur
              « Membre » sans « Modifier » ne voit plus « Annuler l’événement ». */}
          {canEdit || ev.created_by === me.id ? <ConfirmButton
            small
            label="Annuler l’événement"
            confirmLabel="Oui, annuler"
            onConfirm={() => run(supabase.from('events').update({ status: 'cancelled' }).eq('id', ev.id)).then(() => notifyWallet(ev.id))}
          /> : null}
        </View>
      ) : null}
      {/* « Retirer / annuler les événements des autres » (22.11) sans organiser l'événement : annuler seulement. */}
      {!canManage && published && can('events.remove_others') ? (
        <View style={st.orgZone}>
          <T muted size={12} weight="bold">ÉQUIPE VENDREDI PARTY</T>
          <ConfirmButton
            small
            label="Annuler l’événement"
            confirmLabel="Oui, annuler"
            onConfirm={() => run(supabase.from('events').update({ status: 'cancelled' }).eq('id', ev.id)).then(() => notifyWallet(ev.id))}
          />
        </View>
      ) : null}
      {/* Droits « Scanner les billets » (tickets.scan) ou « Confirmer les paiements » (tickets.pay) sans organiser l'événement : l'entrée seulement. */}
      {!canManage && published && ev.date_mode === 'fixed' && (can('tickets.scan') || can('tickets.pay')) ? (
        <View style={st.orgZone}>
          <T muted size={12} weight="bold">ENTRÉE</T>
          <Button label={ev.tickets_enabled ? '📷 Scanner les billets' : 'Entrée : arrivées et paiements'} onPress={() => router.push(`/event/${ev.id}/scan`)} />
        </View>
      ) : null}
      {/* Annulé : l'admin (events.manage_all) le rouvre ; son créateur ou un admin le supprime (base : 20261106200000). */}
      {ev.status === 'cancelled' && (isAdmin || ev.created_by === me.id) ? (
        <View style={st.orgZone}>
          <T muted size={12} weight="bold">ÉVÉNEMENT ANNULÉ</T>
          {isAdmin ? (
            <ConfirmButton small label="Rouvrir l’événement" confirmLabel="Oui, rouvrir"
              onConfirm={() => run(supabase.from('events').update({ status: 'published' }).eq('id', ev.id)).then(() => notifyWallet(ev.id))} />
          ) : null}
          <ConfirmButton small label="Supprimer l’événement" confirmLabel="Oui, supprimer"
            onConfirm={async () => {
              const { error: failed } = await supabase.from('events').delete().eq('id', ev.id);
              if (failed) return setError(failed.message);
              // Toujours, couvertures éteintes comprises (prod, app App Store) : l'image de l'IA part avec l'événement.
              void coverDeleted(ev.id);
              if (router.canGoBack()) router.back();
              else router.replace('/');
            }} />
        </View>
      ) : null}
      {ev.created_by === me.id && ['draft', 'pending', 'rejected'].includes(ev.status) ? (
        <ConfirmButton
          label="Supprimer la proposition"
          confirmLabel="Oui, supprimer"
          onConfirm={async () => {
            await run(supabase.from('events').delete().eq('id', ev.id));
            void coverDeleted(ev.id);  // le serveur n'efface que si la base ne montre plus l'événement
            if (router.canGoBack()) router.back();
            else router.replace('/');
          }}
        />
      ) : null}
      {/* Avis de l'admin (13.11) : tout en bas de chaque fiche, quand l'événement (ou le sondage) a été créé et modifié. */}
      {createdText ? <T muted size={12} style={{ textAlign: 'center' }}>{createdText}</T> : null}
      </Cascade>
    </Screen>
    {shareNote === 'Lien copié' ? <Toast message="Lien copié" onHide={() => setShareNote('')} /> : null}
    <ReportSheet target={report} onClose={() => setReport(null)} />
    </>
  );
}

/** Chargement impossible : jamais une impasse ni l'anglais de la base. Supprimé / pas ouvert : pas de « Réessayer » inutile ;
 * hors ligne : « Pas de connexion », la fiche se recharge seule au retour du réseau. */
const STORE_UNAVAILABLE = 'Cet événement n’est pas disponible dans l’app.';
const BLOCKED_UNAVAILABLE = 'Cet événement est indisponible.';

function LoadProblem({ error, online, onRetry }: { error: string | null; online: boolean; onRetry: () => void }) {
  const gone = !!error && (isGoneError(error) || error === STORE_UNAVAILABLE || error === BLOCKED_UNAVAILABLE);
  const offline = !online || (!!error && isNetworkError(error));
  const text = error === BLOCKED_UNAVAILABLE ? BLOCKED_UNAVAILABLE : gone ? GONE_TEXT
    : offline ? 'Pas de connexion. Vérifie ton réseau : la fiche se chargera dès qu’il revient.'
    : error ?? 'Le chargement prend plus de temps que prévu.';
  return (
    <Screen edges={[]}>
      <Stack.Screen options={{ title: 'Événement', ...(router.canGoBack() ? {} : { headerLeft: () => <HeaderBack label="Événements" onPress={() => router.replace('/')} /> }) }} />
      <ErrorText error={text} />
      {gone ? (
        <Button label="Retour aux événements" variant="secondary" onPress={() => (router.canGoBack() ? router.back() : router.replace('/'))} />
      ) : (
        <Button label="Réessayer" variant="secondary" onPress={onRetry} />
      )}
    </Screen>
  );
}

/** Fiche fantôme pendant le chargement : titre, date, lieu et carte de réponse prennent déjà leur place. */
function EventSkeleton() {
  return (
    <Screen edges={[]}>
      <View accessibilityRole="progressbar" accessibilityLabel="Chargement de l’événement…" style={{ gap: 14 }}>
        <Skeleton width={84} height={22} radius={radius.pill} />
        <Skeleton width="85%" height={32} />
        <Skeleton width="50%" height={32} />
        {[0, 1].map((i) => (
          <View key={i} style={st.keyRow}>
            <Skeleton width={40} height={40} radius={radius.sm} />
            <View style={{ flex: 1, gap: 6 }}>
              <Skeleton width="65%" height={16} />
              <Skeleton width="40%" height={12} />
            </View>
          </View>
        ))}
        <Card>
          <Skeleton width="40%" height={18} />
          <View style={s.row}>
            {[0, 1, 2].map((i) => <Skeleton key={i} height={60} radius={radius.md} style={{ flex: 1 }} />)}
          </View>
        </Card>
      </View>
    </Screen>
  );
}

const st = StyleSheet.create({
  keyRow: { flexDirection: 'row', alignItems: 'center', gap: 12 },
  // Étiquettes à gauche (au moins une catégorie), pastille à droite ; trop étroit : la pastille passe dessous.
  badges: { flexGrow: 1, flexShrink: 1, flexBasis: 0, minWidth: 110 },
  titleRow: { flexDirection: 'row', flexWrap: 'wrap', alignItems: 'flex-start', justifyContent: 'flex-end', gap: 12 },
  keyIcon: { width: 40, height: 40, borderRadius: radius.sm, backgroundColor: colors.surface, borderWidth: 1, borderColor: colors.line, alignItems: 'center', justifyContent: 'center' },
  notice: { padding: 12, borderRadius: radius.md },
  divided: { borderTopWidth: 1, borderTopColor: colors.line, paddingTop: 12 },
  orgZone: { padding: 12, borderRadius: radius.md, borderWidth: 1, borderColor: colors.line, borderStyle: 'dashed', gap: 8 },
});
