import { useEffect, useRef, useState, type RefObject } from 'react';
import { Image, Modal, Pressable, ScrollView, StyleSheet, View } from 'react-native';

import { AnnounceToggle } from './AnnounceToggle';
import { SheetBackdrop, SheetClose, SheetTop, useSheetDrag, useSheetTop } from './SheetGesture';
import { Avatar, Button, ErrorText, Input, Segmented, T, Toast } from './ui';
import { useAuth } from '@/lib/auth';
import { dbMessage } from '@/lib/moderation';
import { useQuery } from '@/lib/data';
import { formatShort } from '@/lib/format';
import {
  UNLIMITED_SEATS, copyText, createInvite, inviteLinkUrl, inviteMessage, invitePeople, openMessages, openWhatsApp, ruleSentence, shareInvite, stopLink,
  unlimited, type GuestList, type SentLink,
} from '@/lib/invites';
import { pressTransition } from '@/lib/motion';
import { supabase } from '@/lib/supabase';
import { colors, radius } from '@/lib/theme';
import { qrDataUri } from '@/lib/tickets';
import type { EventRow } from '@/lib/types';

type Ev = Pick<EventRow, 'id' | 'title' | 'starts_at' | 'ends_at' | 'all_day' | 'announce_group'>;
type Mode = 'one' | 'several';
type Person = { id: string; display_name: string; avatar_url: string | null };
type Group = { id: string; name: string; created_by: string | null; system_key: string | null; member_group_members: { user_id: string }[] };

const MAX_PLACES = 50;
const RESULTS_SHOWN = 12;
type How = 'share' | 'whatsapp' | 'sms' | 'copy' | 'qr';
const HOW_LABEL: Record<How, string> = { share: 'Partager le lien…', whatsapp: 'WhatsApp', sms: 'Messages', copy: 'Copier', qr: 'QR code' };

/** Un lien « Plusieurs » à moi, jamais ouvert, aux mêmes réglages : repris tel quel (« le même lien, jamais un nouveau »),
 * plutôt qu'un lien de plus dans « Liens envoyés » à chaque ouverture de la feuille. */
function reusableLink(links: SentLink[], me: string, guest: boolean, places: number, label: string): SentLink | null {
  const name = label.trim() || null;
  return links.find((l) => (guest || l.created_by_id === me) && l.state === 'pending' && l.uses === 0 && l.max_uses > 1
    && (l.label?.trim() || null) === name && (places === UNLIMITED_SEATS ? unlimited(l.max_uses) : l.max_uses === places)) ?? null;
}

/**
 * Feuille « Inviter » (bêta invites_v2, maquette A) : en haut le lien prêt à partager (feuille de partage du téléphone,
 * WhatsApp, Messages, QR), pour une personne ou pour plusieurs avec places et date limite ; dessous, ajouter des gens de
 * Party (même hors du groupe) ou un groupe, en puces ; en bas, la règle en une phrase. Personne n'entre dans un groupe.
 * Toujours ouverte sur un événement publié : le lien est toujours disponible (jamais « après la publication »).
 * headline : « C'est en ligne : envoie le lien à tes invités » juste après la publication (assistant IA) ;
 * initialPeople : les personnes citées à l'IA, déjà cochées (jamais invitées sans son « Inviter »).
 */
export function InviteSheet({ visible, event, me, list, onClose, onInvited, headline, initialPeople = [], guest = false }: {
  visible: boolean; event: Ev; me: { id: string; display_name: string }; list: GuestList; onClose: () => void; onInvited: () => void;
  headline?: string; initialPeople?: string[];
  /** Un invité (avis 83ebee37aa0f, 11.11) : il envoie ses propres liens, sans ajouter de gens de Party ni de groupe. */
  guest?: boolean;
}) {
  const { can } = useAuth();
  const [mode, setMode] = useState<Mode>('several');
  // Sans limite par défaut (retour de l'admin, 11.11) ; − / + pour choisir un nombre de places.
  const [places, setPlaces] = useState(UNLIMITED_SEATS);
  const [label, setLabel] = useState('');
  // Le lien prêt et les réglages pour lesquels il a été créé : un réglage changé, ce n'est plus le bon lien.
  const [ready, setReady] = useState<{ url: string; key: string } | null>(null);
  const settings = `${mode}|${mode === 'one' ? 1 : places}|${label.trim()}`;
  const link = ready?.key === settings ? ready.url : null;
  const [qr, setQr] = useState(false);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  // Où montrer l'erreur : sous le bouton touché (le lien en haut, « Inviter … » plus bas), jamais hors de l'écran.
  const [errorAt, setErrorAt] = useState<'link' | 'people'>('link');
  const fail = (at: 'link' | 'people', e: unknown) => {
    const message = e instanceof Error ? e.message : String(e);
    setErrorAt(at);
    setError(dbMessage(message, message));
  };
  // Double toucher : un seul lien créé, une seule invitation envoyée (le lien en cours de création est attendu).
  const creating = useRef<{ key: string; made: Promise<string | null> } | null>(null);
  const inviting = useRef(false);
  const [note, setNote] = useState<string | null>(null);
  const [search, setSearch] = useState('');
  const [people, setPeople] = useState<Person[]>([]);
  const [groups, setGroups] = useState<Group[]>([]);
  // « Prévenir le groupe » pour les groupes ajoutés ici (éteint par défaut ; déjà allumé : les nouveaux groupes suivent).
  const [announce, setAnnounce] = useState(false);

  const { data: directory } = useQuery(async () => {
    if (!visible || guest) return null;
    const [p, g] = await Promise.all([
      supabase.from('profiles').select('id, display_name, avatar_url').eq('status', 'active').order('display_name'),
      supabase.from('member_groups').select('id, name, created_by, system_key, member_group_members(user_id)').order('name'),
    ]);
    return { people: (p.data ?? []) as Person[], groups: (g.data ?? []) as Group[] };
  }, [visible]);

  // Pré-sélection (une seule fois, dès que l'annuaire est lu) : les personnes citées, pas encore invitées.
  const preselected = useRef(false);
  const sheetRef = useRef<View>(null);
  const scrollRef = useRef<ScrollView>(null);
  const qrRef = useRef<View>(null);
  // « Nouveau lien (pour quelqu'un d'autre) » : jamais le lien repris.
  const fresh = useRef(false);
  // Liens de la carte, lus par la préparation du lien « Plusieurs » sans la relancer à chaque relecture (jamais écrits
  // pendant le rendu : règle du compilateur React, CI du 16.12).
  const links = useRef(list.links);
  useEffect(() => { links.current = list.links; }, [list.links]);
  // Lien « Plusieurs » préparé d'avance par CETTE feuille : arrêté s'il n'a servi à rien (feuille fermée, « Nouveau lien »).
  // Un lien arrêté jamais ouvert n'apparaît plus dans « Mes liens » ni dans les limites (tests réels du 16.12).
  const prepared = useRef<{ url: string; token: string; used: boolean } | null>(null);
  function dropPrepared() {
    const p = prepared.current;
    prepared.current = null;
    if (p && !p.used) void stopLink(p.token).then(() => onInvited(), () => undefined);
  }
  useEffect(() => {
    if (!visible) dropPrepared();
  }, [visible]);  // eslint-disable-line react-hooks/exhaustive-deps
  // Glisser vers le bas (poignée, titre, ou contenu tout en haut) ferme la feuille, comme sur iPhone ; le QR se ferme pareil.
  useSheetDrag(visible, onClose, sheetRef, scrollRef);
  const top = useSheetTop();
  useSheetDrag(visible && qr, () => setQr(false), qrRef);
  useEffect(() => {
    if (preselected.current || !directory || !initialPeople.length) return;
    preselected.current = true;
    const already = new Set(list.people.map((p) => p.id));
    setPeople(directory.people.filter((p) => initialPeople.includes(p.id) && p.id !== me.id && !already.has(p.id)));
  }, [directory, initialPeople, list.people, me.id]);

  const host = me.display_name.trim() || 'Moi';
  const when = event.starts_at ? formatShort(event.starts_at).toLowerCase() : null;
  const message = (url: string) => inviteMessage({ name: mode === 'one' ? label : null, host, title: event.title, when, url });
  const reset = () => setReady(null);  // « Nouveau lien » : le prochain envoi en crée un autre, même aux mêmes réglages

  /** Le lien des réglages choisis (jamais de bouton « Créer un lien ») : créé une fois, le même attendu par tous.
   * background : préparé d'avance (ouverture, réglage changé) ; un échec n'y est pas affiché, le toucher réessaiera. */
  function ensureLink(background = false): Promise<string | null> {
    if (link) return Promise.resolve(link);
    const key = settings;
    if (creating.current?.key === key) return creating.current.made;
    if (!background) {
      setBusy(true);
      setError(null);
    }
    // Valable jusqu'au lendemain de l'événement (la base suit sa date) ; l'organisateur peut l'arrêter à tout moment.
    // Un nom pour chaque lien, « Plusieurs » compris (« Groupe foot ») : on sait à qui on l'a donné (11.11).
    const made = createInvite(event.id, mode === 'one' ? 1 : places, null, label.trim() || null).then((r) => {
      const url = inviteLinkUrl(r.token);
      fresh.current = false;
      if (background) prepared.current = { url, token: r.token, used: false };
      setReady({ url, key });
      onInvited();
      return url;
    }, (e: unknown) => {
      if (!background) fail('link', e);
      return null;
    }).finally(() => {
      if (creating.current?.key === key) creating.current = null;
      if (!background) setBusy(false);
    });
    creating.current = { key, made };
    return made;
  }

  // Le lien « Plusieurs » (réglage par défaut) est prêt AVANT le toucher : Safari et l'app iPhone refusent le partage,
  // la copie et l'ouverture de WhatsApp / Messages après une attente du réseau (contrôle Apple du 16.12 : le premier
  // toucher de « Partager le lien… » restait sans effet). Repris s'il existe déjà ; « Une personne » : au toucher.
  useEffect(() => {
    if (!visible || mode !== 'several' || link) return undefined;
    const again = fresh.current ? null : reusableLink(links.current, me.id, guest, places, label);
    if (again) {
      setReady({ url: inviteLinkUrl(again.token), key: settings });
      return undefined;
    }
    // Seul le lien par défaut (« Plusieurs », sans nom, sans limite) se prépare d'avance. Un nom tapé ou un nombre de places
    // créait un lien à chaque pause de la saisie, jamais envoyé mais gardé dans « Mes liens » et compté dans les limites
    // (tests réels du 16.12) : ces liens-là se créent au toucher, puis « Lien prêt : touche encore… ».
    if (label.trim() || places !== UNLIMITED_SEATS) return undefined;
    void ensureLink(true);
    return undefined;
  }, [visible, settings, link]);  // eslint-disable-line react-hooks/exhaustive-deps

  /** Toujours dans le toucher quand le lien est prêt (aucune attente avant le partage). */
  function act(how: How, url: string): Promise<boolean> | boolean {
    if (prepared.current?.url === url) prepared.current.used = true;  // envoyé, copié ou montré : il reste
    const text = message(url);
    if (how === 'whatsapp') { openWhatsApp(text); return true; }
    if (how === 'sms') { openMessages(text); return true; }
    if (how === 'qr') { setQr(true); return true; }
    if (how === 'copy') {
      return copyText(url).then((ok) => { if (ok) setNote('Lien copié'); return ok; });
    }
    return shareInvite(text, url, event.title).then((done) => {
      if (done === 'copied') setNote('Message copié : colle-le où tu veux');
      return done !== 'failed';
    });
  }

  function send(how: How) {
    if (link) {
      void Promise.resolve(act(how, link)).then((ok) => {
        if (!ok) setNote(how === 'copy' ? 'Copie impossible : touche le lien pour le sélectionner' : 'Partage impossible : essaie « Copier » ou WhatsApp');
      });
      return;
    }
    // Lien pas encore prêt (« Une personne », réseau lent) : il se crée, puis on essaie ; hors du toucher, le téléphone
    // peut refuser : jamais un bouton muet, on dit de toucher encore (le lien est prêt, le même servira).
    void ensureLink().then(async (url) => {
      if (!url) return;
      const done = how === 'qr' || how === 'share' || how === 'copy' ? await act(how, url) : false;
      if (!done) setNote(`Lien prêt : touche encore « ${HOW_LABEL[how]} »`);
    });
  }

  // Ajouter des gens de Party : déjà invités signalés, membres du groupe Vendredi Party aussi.
  const invited = new Set(list.people.map((p) => p.id));
  const inVip = new Set(list.people.filter((p) => p.source === 'vip').map((p) => p.id));
  const q = search.trim().toLowerCase();
  const choosable = (directory?.groups ?? []).filter((g) => !g.system_key && !list.groups.some((x) => x.id === g.id)
    && (can('events.manage_all') || g.member_group_members.some((m) => m.user_id === me.id)));  // ses groupes seulement (06.11)
  const foundGroups = choosable.filter((g) => !groups.some((x) => x.id === g.id) && (!q || g.name.toLowerCase().includes(q))).slice(0, q ? RESULTS_SHOWN : 4);
  const matches = q ? (directory?.people ?? []).filter((p) => p.id !== me.id && p.display_name.toLowerCase().includes(q)) : [];
  const foundPeople = matches.filter((p) => !people.some((x) => x.id === p.id)).slice(0, RESULTS_SHOWN);
  const picked = people.length + groups.length;
  const after = { ...list, groups: [...list.groups, ...groups.map((g) => ({ id: g.id, name: g.name, members: g.member_group_members.length }))],
    people: [...list.people, ...people.filter((p) => !invited.has(p.id)).map((p) => ({ source: 'person' as const, id: p.id }))] } as GuestList;

  async function addPeople() {
    if (inviting.current) return;
    inviting.current = true;
    setBusy(true);
    setError(null);
    try {
      // « Prévenir le groupe » vaut pour les groupes ajoutés ici, jamais pour ceux déjà là (base : event_groups.announce).
      const done = await invitePeople(event.id, people.map((p) => p.id), groups.map((g) => g.id), groups.length > 0 && announce && !event.announce_group);
      const total = done.people + done.groups;
      const who = people.map((p) => p.display_name).concat(groups.map((g) => g.name)).join(', ');
      const groupsTold = !groups.length || announce || event.announce_group;
      setNote(total ? `${who} : invités${groupsTold ? ', prévenus dans Party' : ' (le groupe le voit dans Party, sans notification)'}` : 'Déjà invités');
      setAnnounce(false);
      setPeople([]);
      setGroups([]);
      setSearch('');
      onInvited();
    } catch (e) {
      fail('people', e);
    } finally {
      inviting.current = false;
      setBusy(false);
    }
  }

  const names = people.map((p) => p.display_name).concat(groups.map((g) => g.name));

  return (
    // Nom de la fenêtre (role=dialog) : sur le Modal lui-même, sinon le lecteur d'écran annonce une fenêtre sans nom.
    <Modal visible={visible} transparent animationType="slide" onRequestClose={onClose} aria-label={`Inviter à ${event.title}`}>
      <View style={[st.overlay, { paddingTop: top }]}>
        <SheetBackdrop onPress={onClose} />
        {/* Le nom est sur la fenêtre (role=dialog) : le répéter ici le faisait lire deux fois. */}
        <View ref={sheetRef} style={st.sheet} accessibilityViewIsModal testID="invite-sheet">
          <View style={st.grabber} />
          <View style={st.head}>
            <View style={{ flex: 1 }}>
              <T weight="bold" size={20} numberOfLines={1}>Inviter</T>
              <T muted size={13} numberOfLines={2}>À {event.title}, et seulement à cet événement.</T>
            </View>
            <SheetClose onPress={onClose} />
          </View>
          <ScrollView ref={scrollRef} contentContainerStyle={{ gap: 18, paddingBottom: 32 }} keyboardShouldPersistTaps="handled">
            {headline ? (
              <View style={st.headline} accessibilityRole="header">
                <T weight="bold" size={17}>{headline}</T>
              </View>
            ) : null}
            {/* 1. Le lien, prêt à partager */}
            <View style={st.linkCard}>
              <T weight="bold" size={17}>🔗 Envoyer le lien</T>
              <T size={13} color={colors.textSoft}>Même sans l’app : la personne répond depuis le lien, en quelques secondes.</T>
              <Segmented options={[{ key: 'one', label: 'Une personne' }, { key: 'several', label: 'Plusieurs' }]} value={mode}
                onChange={(m) => { setMode(m); setLabel(''); reset(); }} />
              {mode === 'one' ? (
                <View style={{ gap: 4 }}>
                  <Input accessibilityLabel="Pour qui ? (facultatif)" placeholder="Pour qui ? Prénom (facultatif)" value={label} maxLength={40}
                    onChangeText={(v) => { setLabel(v); reset(); }} autoCapitalize="words" />
                  <T muted size={12}>Le lien ne sert qu’à cette personne. Tu verras quand elle l’ouvre et {guest ? 'si elle répond' : 'ce qu’elle répond'}.</T>
                </View>
              ) : (
                <View style={{ gap: 12 }}>
                <View style={{ gap: 4 }}>
                  <Input accessibilityLabel="Nom du lien (facultatif)" placeholder="Nom du lien, ex. Groupe foot (facultatif)" value={label} maxLength={40}
                    onChangeText={(v) => { setLabel(v); reset(); }} autoCapitalize="sentences" />
                  <T muted size={12}>Pour savoir à qui tu l’as donné. Il s’affiche aussi sur l’invitation.</T>
                </View>
                <View style={st.stepperRow}>
                  <View style={{ flex: 1 }}>
                    <T weight="semibold" size={15}>Nombre de places</T>
                    <T muted size={12}>{places === UNLIMITED_SEATS ? 'Sans limite : tous ceux qui ont le lien peuvent répondre.' : `Les ${places} premiers qui répondent ; ensuite le lien se ferme.`}</T>
                  </View>
                  <Stepper value={places} onChange={(n) => { setPlaces(n); reset(); }} />
                </View>
                </View>
              )}
              <T muted size={12}>Valable jusqu’au lendemain de l’événement. Tu peux le recopier ou l’arrêter à tout moment dans {guest ? '« Mes liens »' : 'la liste des invités'}.</T>
              {guest && !list.public ? (
                <T size={12} weight="semibold" color={colors.coralSoft}>Chaque personne que tu invites attend l’accord de l’organisateur avant de voir l’événement.</T>
              ) : null}
              <View style={st.bubble}>
                <T size={13} color={colors.text}>{message(link ?? inviteLinkUrl('…').replace(/^https?:\/\//, ''))}</T>
              </View>
              {link ? <T size={12} muted numberOfLines={1}>✓ Lien prêt : {link.replace(/^https?:\/\//, '')}</T> : null}
              <Button label="Partager le lien…" loading={busy} onPress={() => void send('share')} />
              <View style={st.shareRow}>
                {([['whatsapp', '💬', 'WhatsApp'], ['sms', '✉︎', 'Messages'], ['qr', '▦', 'QR code'], ['copy', '⧉', 'Copier']] as const).map(([k, icon, l]) => (
                  <Pressable key={k} accessibilityRole="button" accessibilityLabel={l} disabled={busy} onPress={() => void send(k)}
                    style={({ pressed }) => [st.shareBtn, pressTransition, pressed && { transform: [{ scale: 0.95 }] }]}>
                    <T size={20}>{icon}</T>
                    <T size={12} weight="semibold" color={colors.textSoft}>{l}</T>
                  </Pressable>
                ))}
              </View>
              {errorAt === 'link' ? <ErrorText error={error} /> : null}
              {link ? <Button small variant="ghost" label="Nouveau lien (pour quelqu’un d’autre)" onPress={() => { fresh.current = true; dropPrepared(); reset(); setLabel(''); }} /> : null}
            </View>

            {/* 2. Des gens de Party, même hors du groupe, ou un groupe (organisateurs seulement) */}
            {guest ? null : <>
            <View style={{ gap: 10 }}>
              <T weight="bold" size={17}>Ajouter des gens de Party</T>
              <Input accessibilityLabel="Chercher une personne ou un groupe" placeholder="🔍 Un surnom ou un groupe…" value={search} onChangeText={setSearch} />
              {picked ? (
                <View style={st.chips}>
                  {groups.map((g) => <PickedChip key={g.id} label={`👥 ${g.name}`} onRemove={() => setGroups(groups.filter((x) => x.id !== g.id))} />)}
                  {people.map((p) => <PickedChip key={p.id} label={p.display_name} onRemove={() => setPeople(people.filter((x) => x.id !== p.id))} />)}
                </View>
              ) : null}
              {foundGroups.length ? <T size={12} weight="bold" color={colors.muted}>GROUPES</T> : null}
              {foundGroups.map((g) => (
                <ResultRow key={g.id} title={g.name} hint={`Groupe · ${g.member_group_members.length} personnes`} icon="👥"
                  onPress={() => setGroups([...groups, g])} />
              ))}
              {foundPeople.length ? <T size={12} weight="bold" color={colors.muted}>PERSONNES</T> : null}
              {foundPeople.map((p) => {
                const already = invited.has(p.id);
                return (
                  <ResultRow key={p.id} title={p.display_name} person={p} disabled={already}
                    hint={inVip.has(p.id) ? `Déjà invité · ${list.vip_name ?? 'Vendredi Party'}` : already ? 'Déjà invité' : list.vip ? `Pas dans ${list.vip_name ?? 'Vendredi Party'}` : 'Sur Party'}
                    onPress={() => setPeople([...people, p])} />
                );
              })}
              {q && !matches.length && !foundGroups.length ? (
                <Pressable accessibilityRole="button" onPress={() => { setMode('one'); setLabel(search.trim()); reset(); setSearch(''); }} style={st.notFound}>
                  <T size={14} weight="semibold">« {search.trim()} » n’est pas sur Party ?</T>
                  <T size={13} color={colors.accent} weight="semibold">Envoie-lui un lien pour une personne ›</T>
                </Pressable>
              ) : null}
              {groups.length && !event.announce_group ? (
                <AnnounceToggle groupIds={groups.map((g) => g.id)} value={announce} onChange={setAnnounce} disabled={busy} />
              ) : null}
              {picked ? <Button label={`Inviter ${names.join(', ')}`} loading={busy} onPress={() => void addPeople()} /> : null}
              {errorAt === 'people' ? <ErrorText error={error} /> : null}
            </View>

            {/* 3. La règle, en une phrase */}
            <View style={st.rule}>
              <T weight="bold" size={15}>{ruleSentence(after)}</T>
              <T muted size={13}>
                {names.length ? `${names.join(', ')} ${names.length > 1 ? 'voient' : 'voit'} l’événement` : 'Les invités voient l’événement'} sans entrer dans le groupe.
                {' Ils reçoivent une notification Party s’ils ont l’app.'}
              </T>
            </View>
            </>}
          </ScrollView>
        </View>
        {qr && link ? <QrOverlay cardRef={qrRef} url={link} title={event.title} when={when} places={mode === 'several' ? places : 1} onClose={() => setQr(false)} /> : null}
        {note ? <Toast message={note} onHide={() => setNote(null)} /> : null}
      </View>
    </Modal>
  );
}

/** Places d'un lien « Plusieurs » : ∞ (sans limite, par défaut), puis − pour 50, 49… jusqu'à 2 ; + revient à ∞. */
function Stepper({ value, onChange }: { value: number; onChange: (n: number) => void }) {
  const open = value === UNLIMITED_SEATS;
  const less = open ? MAX_PLACES : value - 1;
  const more = value >= MAX_PLACES ? UNLIMITED_SEATS : value + 1;
  return (
    <View style={st.stepper}>
      <Pressable accessibilityRole="button" accessibilityLabel="Une place de moins" disabled={!open && value <= 2} onPress={() => onChange(less)} style={st.stepBtn}>
        <T size={20} weight="bold" color={!open && value <= 2 ? colors.muted : colors.text}>−</T>
      </Pressable>
      <View accessible accessibilityLabel={open ? 'Sans limite' : `${value} places`}>
        <T size={open ? 22 : 17} weight="bold" style={{ minWidth: 28, textAlign: 'center' }}>{open ? '∞' : value}</T>
      </View>
      <Pressable accessibilityRole="button" accessibilityLabel={value >= MAX_PLACES ? 'Sans limite' : 'Une place de plus'} disabled={open} onPress={() => onChange(more)} style={st.stepBtn}>
        <T size={20} weight="bold" color={open ? colors.muted : colors.text}>+</T>
      </Pressable>
    </View>
  );
}

export function PickedChip({ label, onRemove }: { label: string; onRemove: () => void }) {
  return (
    <Pressable accessibilityRole="button" accessibilityLabel={`Retirer ${label}`} onPress={onRemove} style={[st.chip, st.chipOn]}>
      <T size={13} weight="bold" color={colors.onAction} numberOfLines={1}>{label}  ✕</T>
    </Pressable>
  );
}

export function ResultRow({ title, hint, icon, person, disabled, onPress }: {
  title: string; hint: string; icon?: string; person?: Person; disabled?: boolean; onPress: () => void;
}) {
  return (
    <Pressable accessibilityRole="button" accessibilityLabel={`Ajouter ${title}`} accessibilityState={{ disabled }} disabled={disabled} onPress={onPress}
      style={({ pressed }) => [st.result, disabled && { opacity: 0.5 }, pressed && { backgroundColor: colors.fill }]}>
      {person ? <Avatar id={person.id} name={person.display_name} photo={person.avatar_url} size={36} profile={false} />
        : <View style={st.resultIcon}><T size={17}>{icon}</T></View>}
      <View style={{ flex: 1, minWidth: 0 }}>
        <T weight="semibold" size={15} numberOfLines={1}>{title}</T>
        <T muted size={12} numberOfLines={1}>{hint}</T>
      </View>
      <T size={20} color={disabled ? colors.muted : colors.accent}>{disabled ? '✓' : '＋'}</T>
    </Pressable>
  );
}

/** QR code pour quelqu'un en face : l'appareil photo du téléphone ouvre l'invitation, sans app. */
export function QrOverlay({ url, title, when, places = 1, caption, hint, onClose, cardRef }: {
  url: string; title: string; when: string | null; places?: number; onClose: () => void; cardRef: RefObject<View | null>;
  /** Autre chose qu'un lien d'événement (lien d'un groupe) : la ligne du lien et la consigne, à la place. */
  caption?: string; hint?: string;
}) {
  return (
    <View style={[st.qrOverlay, { paddingTop: useSheetTop() }]} accessibilityViewIsModal accessibilityLabel="QR code de l’invitation">
      <SheetBackdrop onPress={onClose} />
      <View ref={cardRef} style={st.qrCard}>
        <SheetTop onClose={onClose} />
        <T weight="bold" size={20} style={{ textAlign: 'center' }}>Montre ce code</T>
        <T muted size={13} style={{ textAlign: 'center' }} numberOfLines={2}>{title}{when ? ` · ${when}` : ''}</T>
        <Image source={{ uri: qrDataUri(url) }} style={st.qr} accessibilityLabel="QR code du lien d’invitation" />
        <T size={13} weight="semibold" color={colors.textSoft} style={{ textAlign: 'center' }}>
          {caption ?? (places === UNLIMITED_SEATS ? '👥 Pour plusieurs · sans limite' : places > 1 ? `👥 Pour plusieurs · ${places} places` : '🔗 Pour une personne')}
        </T>
        <T muted size={12} style={{ textAlign: 'center' }}>{hint ?? 'La personne vise le code avec l’appareil photo et répond. Pas besoin de l’app.'}</T>
        <Button label="Fermer" variant="secondary" onPress={onClose} />
      </View>
    </View>
  );
}

/** Mêmes formes pour la feuille « Ajouter au groupe » (GroupAddSheet). */
export const st = StyleSheet.create({
  overlay: { flex: 1, backgroundColor: 'rgba(8,5,20,0.6)', justifyContent: 'flex-end' },
  sheet: { maxHeight: '100%', backgroundColor: colors.bg, borderTopLeftRadius: 24, borderTopRightRadius: 24, borderWidth: 1,
    borderColor: colors.line, paddingHorizontal: 16, paddingTop: 8, width: '100%', maxWidth: 640, alignSelf: 'center' },
  grabber: { alignSelf: 'center', width: 40, height: 5, borderRadius: 3, backgroundColor: colors.lineStrong, marginBottom: 10 },
  head: { flexDirection: 'row', alignItems: 'center', gap: 12, marginBottom: 14 },
  headline: { padding: 14, borderRadius: radius.md, backgroundColor: colors.accentDim, borderWidth: 1, borderColor: '#5A2346' },
  linkCard: { gap: 12, padding: 16, borderRadius: radius.lg, backgroundColor: colors.accentDim, borderWidth: 1, borderColor: '#5A2346' },
  stepperRow: { flexDirection: 'row', alignItems: 'center', gap: 12 },
  stepper: { flexDirection: 'row', alignItems: 'center', gap: 4, padding: 3, borderRadius: radius.pill, backgroundColor: colors.fillStrong },
  stepBtn: { width: 40, height: 40, borderRadius: 20, alignItems: 'center', justifyContent: 'center' },
  chips: { flexDirection: 'row', flexWrap: 'wrap', gap: 6 },
  chip: { minHeight: 36, paddingHorizontal: 12, borderRadius: radius.pill, backgroundColor: colors.fill, alignItems: 'center', justifyContent: 'center', maxWidth: '100%' },
  chipOn: { backgroundColor: colors.action },
  bubble: { padding: 12, borderRadius: 16, borderBottomLeftRadius: 4, backgroundColor: colors.surface2 },
  shareRow: { flexDirection: 'row', gap: 8 },
  shareBtn: { flex: 1, minHeight: 60, borderRadius: radius.md, backgroundColor: colors.fillStrong, alignItems: 'center', justifyContent: 'center', gap: 2 },
  result: { flexDirection: 'row', alignItems: 'center', gap: 12, minHeight: 52, paddingHorizontal: 6, borderRadius: radius.md },
  resultIcon: { width: 36, height: 36, borderRadius: 18, backgroundColor: colors.lavenderDim, alignItems: 'center', justifyContent: 'center' },
  notFound: { gap: 4, padding: 12, borderRadius: radius.md, borderWidth: 1, borderColor: colors.line, borderStyle: 'dashed' },
  rule: { gap: 4, padding: 14, borderRadius: radius.md, backgroundColor: colors.surface },
  qrOverlay: { position: 'absolute', top: 0, left: 0, right: 0, bottom: 0, backgroundColor: 'rgba(8,5,20,0.85)', alignItems: 'center', justifyContent: 'center', padding: 16 },
  qrCard: { width: '100%', maxWidth: 360, gap: 12, padding: 20, borderRadius: radius.lg, backgroundColor: colors.surface },
  qr: { width: 240, height: 240, alignSelf: 'center', borderRadius: 12 },
});
