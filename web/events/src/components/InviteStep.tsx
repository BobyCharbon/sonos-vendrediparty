import { router, Stack } from 'expo-router';
import { useRef, useState } from 'react';
import { useWindowDimensions, View } from 'react-native';

import { AIEventSteps } from './AIEventSteps';
import { GuestGroupSettingCard, useSaveGuestGroup } from './GuestGroup';
import { audienceFromEvent, audienceToEvent, choosableGroups, mayUseVip, saveAudience } from './AudiencePicker';
import { Button, Card, ErrorText, HeaderBack, Loading, Screen, T, Title } from './ui';
import { PublishChoice, VISIBILITIES, withVisibility, type Visibility } from './VisibilityChoice';
import { useAuth, useMe } from '@/lib/auth';
import { useLivePing, useQuery } from '@/lib/data';
import { invitesV2On } from '@/lib/features';
import { dbMessage } from '@/lib/moderation';
import { check, must, supabase } from '@/lib/supabase';
import { fetchEventGuestGroup, type GuestGroupSetting } from '@/lib/guestGroup';
import type { EventRow, MemberGroup } from '@/lib/types';

const UUID = /^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$/i;
const MAX_IDS = 50;

/** « ?suggested=id1,id2 » (personnes citées à l'IA) ou « ?groups=… » → identifiants sûrs, jamais autre chose. */
export function parseIds(raw: string | string[] | undefined): string[] {
  const text = Array.isArray(raw) ? raw.join(',') : raw ?? '';
  return [...new Set(text.split(',').map((x) => x.trim()).filter((x) => UUID.test(x)))].slice(0, MAX_IDS);
}

/** « ?audience=vip » : ce que la personne a dit spontanément à l'IA (pré-réglage) ; sinon le défaut, public + lien. */
export function parseVisibility(raw: string | string[] | undefined): Visibility {
  const value = Array.isArray(raw) ? raw[0] : raw;
  return (VISIBILITIES as readonly string[]).includes(value ?? '') ? (value as Visibility) : 'public';
}

/** Après un échec de publication : « qui voit » et groupes d'avant, sans annonce (au mieux : l'erreur reste affichée). */
async function restoreDraft(ev: Draft) {
  try {
    const before = audienceFromEvent(ev);
    await supabase.from('events').update({ ...audienceToEvent(before), announce_group: false }).eq('id', ev.id).eq('status', 'draft');
    await saveAudience(ev.id, { ...before, invitees: [], phones: [] }, { people: false });
  } catch {
    // Réseau coupé : le brouillon reste invisible pour les autres ; le prochain essai réécrit tout.
  }
}

export type Preset = { visibility: Visibility; groups: string[]; suggested: string[] };

type Draft = Pick<EventRow, 'id' | 'title' | 'status' | 'created_by' | 'starts_at' | 'ends_at' | 'all_day' | 'visibility' | 'public_link'> & {
  event_groups: { group_id: string }[];
  event_invites: { user_id: string; via_group: boolean }[];
  event_phone_invites: { phone: string }[];
};

/**
 * Après la publication : où aller. Sur invitation (v2) : la fiche ouvre aussitôt la feuille « Inviter », lien prêt, personnes
 * citées cochées ; un groupe ou les Membres : la fiche, carte « Invités » en avant ; public : la fiche. Proposé (validation) :
 * la fiche, qui dit que le lien arrive après la validation. v1 (invitations v2 éteintes) : la fiche et sa carte du lien.
 */
export function afterPublish(id: string, kind: Visibility, published: boolean, suggested: string[], v2: boolean): string {
  const base = `/event/${id}?step=online`;
  if (!published || !v2) return base;
  if (kind === 'invite') return `${base}&invite=link${suggested.length ? `&suggested=${suggested.join(',')}` : ''}`;
  if (kind === 'vip' || kind === 'group') return `${base}&invite=more`;
  return base;
}

/**
 * Étape 2 « Qui est invité » de « Créer avec l'IA » (retours de l'admin, 06.11) : l'événement est un brouillon. Un toucher
 * sur « qui voit » le publie (ou l'envoie pour validation) ; on invite ENSUITE, l'événement en ligne, avec le lien prêt.
 * Jamais de lien « pas encore disponible ». La fiche s'ouvre ensuite (étape 3).
 */
export function InviteStep({ eventId, preset }: { eventId: string; preset: Preset }) {
  const me = useMe();
  const { can } = useAuth();
  const direct = can('events.publish_direct');
  const narrow = useWindowDimensions().width < 400;
  const [busy, setBusy] = useState(false);
  const [announce, setAnnounce] = useState(false);  // « Prévenir » les groupes cochés : éteint par défaut
  const publishing = useRef(false);  // double toucher : une seule publication
  const [error, setError] = useState<string | null>(null);
  // « Réunir tes invités dans un groupe » (17.11) : éteint par défaut, appliqué à la publication.
  const [guestGroup, setGuestGroup] = useState<GuestGroupSetting | null>(null);
  const guestSaver = useSaveGuestGroup();

  const { data, error: loadError, reload } = useQuery(async () => {
    const [ev, allGroups, settings, kept, managed] = await Promise.all([
      supabase.from('events').select('id, title, status, created_by, starts_at, ends_at, all_day, visibility, public_link, event_groups(group_id), event_invites(user_id, via_group), event_phone_invites(phone)')
        .eq('id', eventId).single(),
      supabase.from('member_groups').select('id, name, created_by, system_key, member_group_members(user_id)').order('name'),
      supabase.from('group_settings').select('require_approval').single(),
      // Personnes citées à l'IA, gardées avec le brouillon (étape rouverte depuis la fiche) ; base sans la colonne : rien.
      supabase.from('events').select('ai_suggested').eq('id', eventId).maybeSingle(),
      // Groupes qu'il gère et dont il fait partie (base sans la migration du 17.11 : pas de carte).
      fetchEventGuestGroup(eventId).catch(() => null),
    ]);
    const event = must(ev) as unknown as Draft;
    const every = must(allGroups) as MemberGroup[];
    const groups = choosableGroups(every, me.id, can('events.manage_all'));
    const vipOk = mayUseVip(every, me.id, can('events.manage_all'));
    const stored = ((kept.data as { ai_suggested?: string[] } | null)?.ai_suggested ?? []).filter((id) => parseIds(id).length);
    return { event, groups, vipOk, stored, approval: !!(must(settings) as { require_approval: boolean }).require_approval,
      managed: managed?.groups ?? null };
  }, [eventId]);
  // Invités, groupes, demandes « À accepter » ajoutés ailleurs (un autre organisateur, un lien) : aussitôt.
  useLivePing(eventId, reload);

  if (!data) {
    return (
      <Screen edges={[]}>
        {loadError ? <><ErrorText error={loadError} /><Button label="Réessayer" variant="secondary" onPress={reload} /></> : <Loading />}
      </Screen>
    );
  }

  const ev = data.event;
  const proposing = !direct && data.approval;
  const openEvent = () => router.replace(`/event/${ev.id}`);
  // Pré-réglage dit à l'IA, seulement s'il est permis (ses groupes, Vendredi Party s'il en fait partie).
  const knownGroups = preset.groups.filter((id) => data.groups.some((g) => g.id === id));
  const allowed = (preset.visibility !== 'group' || knownGroups.length) && (preset.visibility !== 'vip' || data.vipOk);
  const suggested: Visibility = allowed ? preset.visibility : 'public';
  const named = (preset.suggested.length ? preset.suggested : data.stored).filter((id) => id !== me.id);

  /** Qui voit, puis le statut (publié, ou proposé sans le droit « publier sans validation »), puis la fiche. */
  async function publish(kind: Visibility, groupIds: string[], vip: boolean) {
    if (publishing.current) return;
    publishing.current = true;
    setBusy(true);
    setError(null);
    try {
      const who = withVisibility(audienceFromEvent(ev), kind, groupIds, vip);
      // Public ou sur invitation : jamais d'annonce au groupe ; la base fait valider la demande d'un simple membre.
      // Écrit avec le statut, en dernier : un échec en route ne laisse jamais « Prévenir » allumé sur le brouillon.
      const announceGroup = (kind === 'vip' || kind === 'group') && announce;
      if (guestGroup?.on) {
        // « Nouveau groupe » créé : un nouvel essai après un échec reprend CE groupe, jamais un second.
        const saved = await guestSaver.save(ev.id, guestGroup);
        if (saved?.group) setGuestGroup({ ...guestGroup, group: saved.group.id });
      }
      check(await supabase.from('events').update(audienceToEvent(who)).eq('id', ev.id));
      await saveAudience(ev.id, { ...who, invitees: [], phones: [] }, { people: false });
      // La base décide (guard_event) : réservé à ses groupes, il est publié même sans le droit « publier sans validation ».
      const asked = proposing ? 'pending' : 'published';
      const saved = await supabase.from('events').update({ status: asked, announce_group: announceGroup }).eq('id', ev.id).select('status');
      check(saved);
      const status = (saved.data?.[0] as { status?: string } | undefined)?.status ?? asked;
      // Publié : les personnes citées ne servent plus (elles sont cochées dans la feuille « Inviter », jamais invitées).
      if (data!.stored.length) await supabase.from('events').update({ ai_suggested: [] }).eq('id', ev.id);
      router.replace(afterPublish(ev.id, kind, status === 'published', named, invitesV2On) as never);
    } catch (e) {
      const message = e instanceof Error ? e.message : String(e);
      // Le brouillon reprend son « qui voit » d'avant : un nouvel essai repart du même brouillon, sans état à moitié.
      await restoreDraft(ev);
      setError(`Rien n’est publié, le brouillon est resté tel quel : ${dbMessage(message, message)}`);
      reload();
    } finally {
      publishing.current = false;
      setBusy(false);
    }
  }

  if (ev.status !== 'draft') {
    return (
      <Screen edges={[]}>
        <Stack.Screen options={{ title: '', headerLeft: () => <HeaderBack label="L’événement" onPress={openEvent} /> }} />
        <AIEventSteps current={3} />
        <T>{ev.status === 'pending' ? 'Cet événement attend déjà sa validation.' : 'Cet événement est déjà publié.'}</T>
        <Button label="Ouvrir l’événement" onPress={openEvent} />
      </Screen>
    );
  }

  return (
    <Screen edges={[]}>
      {/* Retour : la fiche du brouillon, jamais l'accueil (on devait deviner qu'il était dans les brouillons, retour du 07.11). */}
      {/* Sous 400 px, « ‹ L'événement » touchait le titre centré (« L’événementQui est invité ») : la flèche seule. */}
      <Stack.Screen options={{ title: 'Qui est invité', headerLeft: () => <HeaderBack label="L’événement" iconOnly={narrow} onPress={openEvent} /> }} />
      <AIEventSteps current={2} />
      <View style={{ gap: 4 }}>
        <T muted size={13}>Brouillon enregistré · encore invisible pour les autres</T>
        <Title size={26}>{ev.title}</Title>
      </View>

      {guestSaver.sheet}
      {data.managed ? (
        <Card>
          <GuestGroupSettingCard value={guestGroup ?? { on: false, group: 'new', name: ev.title }} groups={data.managed} disabled={busy}
            onChange={setGuestGroup} />
        </Card>
      ) : null}

      <Card>
        <T weight="bold" size={17}>Qui voit l’événement ?</T>
        <T muted size={13}>
          {proposing ? 'Tes groupes : un toucher le publie (coche-les d’abord). Public, Membres Vendredi Party ou sur invitation : un toucher l’envoie pour validation, l’équipe de Vendredi Party le valide avant qu’il soit visible.'
            : 'Un toucher le publie (les groupes : coche-les d’abord). Une fois l’événement en ligne, tu invites qui tu veux avec le lien à partager.'}
        </T>
        <PublishChoice groups={data.groups} vipOk={data.vipOk} suggested={suggested} suggestedGroups={knownGroups}
          proposing={proposing} busy={busy} onPublish={(kind, ids, vip) => void publish(kind, ids, vip)}
          announce={announce} onAnnounce={setAnnounce} />
        <ErrorText error={error} />
      </Card>

      <Button variant="ghost" small label="Plus tard : ouvrir la fiche sans publier" disabled={busy} onPress={openEvent} />
    </Screen>
  );
}
