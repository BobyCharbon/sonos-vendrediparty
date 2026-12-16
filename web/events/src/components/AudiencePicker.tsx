import { useState } from 'react';
import { View } from 'react-native';

import { invitesV2On } from '@/lib/features';
import { check, supabase } from '@/lib/supabase';
import { parseLoginPhone } from '@/lib/phone';
import { belowVip, roleName } from '@/lib/roles';
import { VIP_GROUP_KEY, type MemberGroup, type MemberRole } from '@/lib/types';
import { Button, Chip, ErrorText, Input, s, T } from './ui';

/** Qui voit la sortie (base : can_see_event, migration 20261025160000) :
 * - « public » : tous les comptes (Guests compris) et le lien public → visibility 'all' + public_link ;
 * - « invite » : groupe Vendredi Party (vip) et/ou groupes choisis, plus des personnes ajoutées une à une
 *   (compte ou numéro de téléphone) → visibility 'all' si Vendredi Party est coché, sinon 'invited'. */
export type Audience = 'public' | 'invite';
export type AudienceValue = { audience: Audience; vip: boolean; group_ids: string[]; invitees: string[]; phones: string[] };
export type Person = { id: string; display_name: string; role: MemberRole };

export const DEFAULT_AUDIENCE: AudienceValue = { audience: 'invite', vip: true, group_ids: [], invitees: [], phones: [] };

export function audienceFromEvent(e: {
  visibility: 'all' | 'invited'; public_link: boolean; event_groups: { group_id: string }[];
  event_invites: { user_id: string; via_group: boolean }[]; event_phone_invites?: { phone: string }[];
}): AudienceValue {
  return {
    audience: e.visibility === 'all' && e.public_link ? 'public' : 'invite',
    vip: e.visibility === 'all' && !e.public_link,
    group_ids: e.event_groups.map((g) => g.group_id),
    invitees: e.event_invites.filter((i) => !i.via_group).map((i) => i.user_id),
    phones: (e.event_phone_invites ?? []).map((p) => p.phone),
  };
}

export function audienceToEvent(v: AudienceValue): { visibility: 'all' | 'invited'; public_link: boolean } {
  if (v.audience === 'public') return { visibility: 'all', public_link: true };
  return { visibility: v.vip ? 'all' : 'invited', public_link: false };
}

/** Ce qui est réellement enregistré (une sortie publique n'a ni groupes ni invités un à un). */
export function audienceChildren(v: AudienceValue) {
  const invite = v.audience === 'invite';
  return { group_ids: invite ? v.group_ids : [], invitees: invite ? v.invitees : [], phones: invite ? v.phones : [] };
}

/**
 * Groupes, invités un à un et numéros enregistrés (formulaire, étape « Les invités » de l'assistant IA). La base recopie
 * les membres des groupes (via_group). people false : les invités un à un ne sont pas touchés (invitations v2 : ajoutés
 * par la feuille « Inviter »). Seulement ceux qu'on a enlevés partent : les autres gardent « invité par », « venu par le lien ».
 */
export async function saveAudience(id: string, v: AudienceValue, { people = true }: { people?: boolean } = {}) {
  const who = audienceChildren(v);
  const groupIds = who.group_ids;
  const staleGroups = supabase.from('event_groups').delete().eq('event_id', id);
  check(await (groupIds.length ? staleGroups.not('group_id', 'in', `(${groupIds.join(',')})`) : staleGroups));
  if (groupIds.length) {
    check(await supabase.from('event_groups').upsert(groupIds.map((group_id) => ({ event_id: id, group_id })), { ignoreDuplicates: true }));
  }
  if (!people) return;
  const staleInvites = supabase.from('event_invites').delete().eq('event_id', id).eq('via_group', false);
  check(await (who.invitees.length ? staleInvites.not('user_id', 'in', `(${who.invitees.join(',')})`) : staleInvites));
  if (who.invitees.length) {
    check(await supabase.from('event_invites').upsert(who.invitees.map((user_id) => ({ event_id: id, user_id })), { ignoreDuplicates: true }));
  }
  // Numéros : on ne retire que ceux enlevés (pas de seconde invitation pour ceux déjà invités).
  const stalePhones = supabase.from('event_phone_invites').delete().eq('event_id', id);
  check(await (who.phones.length ? stalePhones.not('phone', 'in', `(${who.phones.join(',')})`) : stalePhones));
  if (who.phones.length) {
    check(await supabase.from('event_phone_invites').upsert(who.phones.map((phone) => ({ event_id: id, phone })), { ignoreDuplicates: true }));
  }
}

// Invitations v2 : « Sur invitation » sans groupe est permis, les personnes s'invitent ensuite sur la fiche (carte
// « Invités »), comme le dit le formulaire ; sans v2, il faut choisir qui inviter ici même.
export function audienceError(v: AudienceValue, v2: boolean = invitesV2On): string | null {
  if (v2) return null;
  if (v.audience === 'invite' && !v.vip && !v.group_ids.length && !v.invitees.length && !v.phones.length) {
    return 'Choisis qui inviter : le groupe Vendredi Party, un groupe ou des personnes';
  }
  return null;
}

const PHONE_EXAMPLES = 'ex. +41 79 123 45 67 ou +34 612 345 678';

/**
 * Numéro saisi AVEC son indicatif (+41…, +34…, 0041…) → format d'Auth : indicatif + numéro, sans « + ».
 * L'indicatif est obligatoire : sans lui, un numéro étranger passe pour un numéro suisse valide
 * (un portable espagnol 612 345 678 deviendrait un fixe de Bâle) et l'invitation n'arriverait jamais.
 */
export function phoneForInvite(raw: string): { phone: string; formatted: string } | { error: string } {
  const parsed = parseLoginPhone(raw, 'international');
  if (parsed) return { phone: parsed.number.replace(/^\+/, ''), formatted: parsed.formatted };
  const typed = raw.trim();
  if (!typed) return { error: `Écris un numéro avec l’indicatif du pays, ${PHONE_EXAMPLES}.` };
  if (/^(\+|00)/.test(typed)) return { error: `Numéro invalide pour cet indicatif (${PHONE_EXAMPLES}).` };
  // Sans indicatif : on ne devine pas, mais on montre la version suisse si c'en est une.
  const swiss = parseLoginPhone(typed, 'CH');
  return { error: swiss
    ? `Ajoute l’indicatif du pays. Numéro suisse ? Écris ${swiss.formatted}. Étranger : +33, +34…`
    : `Ajoute l’indicatif du pays, ${PHONE_EXAMPLES}.` };
}

/** Numéro enregistré (41791234567) → « 🇨🇭 +41 79 123 45 67 », pour vérifier d'un coup d'œil le pays. */
export function displayInvitePhone(phone: string): string {
  const parsed = parseLoginPhone(`+${phone}`, 'international');
  if (!parsed) return `+${phone}`;
  const flag = parsed.country
    ? String.fromCodePoint(...[...parsed.country].map((c) => 0x1f1e6 + c.charCodeAt(0) - 65))
    : '';
  return `${flag ? `${flag} ` : ''}${parsed.formatted}`;
}

const PEOPLE_SHOWN = 24;

export function AudiencePicker({ value, onChange, groups, people, meId, allGroups, peopleNote }: {
  value: AudienceValue;
  onChange: (v: AudienceValue) => void;
  groups: MemberGroup[];
  people: Person[];
  meId: string;
  allGroups: boolean;  // admins : tous les groupes ; sinon ceux qu'on a créés ou dont on fait partie
  peopleNote?: string;  // invitations v2 : où se font les invitations en plus (sinon la carte « Invités » de la fiche)
}) {
  const set = (patch: Partial<AudienceValue>) => onChange({ ...value, ...patch });
  const vipGroup = groups.find((g) => g.system_key === VIP_GROUP_KEY);
  const choosable = choosableGroups(groups, meId, allGroups);
  const vipOk = mayUseVip(groups, meId, allGroups) || value.vip;  // déjà réservé à Vendredi Party : reste affiché

  return (
    <View style={{ gap: 10 }}>
      <T muted size={13}>Qui est invité ?</T>
      <View style={s.wrap} accessibilityRole="radiogroup" accessibilityLabel="Qui est invité">
        <Chip label="Sur invitation" selected={value.audience === 'invite'} onPress={() => set({ audience: 'invite' })} />
        <Chip label="Public + lien" selected={value.audience === 'public'} onPress={() => set({ audience: 'public' })} />
      </View>
      {value.audience === 'public' ? (
        <T muted size={13}>Tous les comptes Party le voient, même les tout nouveaux, ainsi que toute personne qui a le lien : elle voit l’essentiel et peut répondre après connexion par SMS. Un événement public ne prévient personne : partage le lien.</T>
      ) : (
        <>
          {vipOk ? (<>
          <Chip
            label={`👥 Vendredi Party${vipGroup ? ` · ${vipGroup.member_group_members.length}` : ''}`}
            selected={value.vip}
            onPress={() => set({ vip: !value.vip })}
          />
          <T muted size={13}>{invitesV2On ? 'Tous les Membres VIP et au-dessus. Ajoute d’autres groupes en plus si tu veux.'
            : 'Tous les Membres VIP et au-dessus. Ajoute d’autres groupes ou des personnes en plus si tu veux.'}</T>
          </>) : <T muted size={13}>{invitesV2On ? 'Choisis un ou plusieurs de tes groupes.' : 'Choisis un de tes groupes ou des personnes.'}</T>}
          {choosable.length ? (
            <View style={s.wrap}>
              {choosable.map((g) => (
                <Chip key={g.id} label={`${g.name} · ${g.member_group_members.length}`} selected={value.group_ids.includes(g.id)}
                  onPress={() => set({ group_ids: value.group_ids.includes(g.id) ? value.group_ids.filter((x) => x !== g.id) : [...value.group_ids, g.id] })} />
              ))}
            </View>
          ) : null}
          {invitesV2On ? (
            // Invitations v2 : les personnes en plus (même hors du groupe) et les liens se gèrent sur la fiche, carte « Invités ».
            // « Inviter par numéro » disparaît : il ne prévenait personne (remplacé par le lien pour une personne).
            <T muted size={13}>{peopleNote ?? 'Pour inviter des personnes en plus ou envoyer un lien, utilise la carte « Invités » sur la fiche de l’événement, une fois publié. Elles n’entrent pas dans le groupe.'}</T>
          ) : <PeoplePicker value={value} onChange={onChange} people={people} meId={meId} />}
        </>
      )}
    </View>
  );
}

/**
 * Groupes qu'on peut inviter (hors Vendredi Party) : seulement ceux dont on FAIT PARTIE (question de l'admin, 06.11 ;
 * la base le garantit : migration 20261106090000). Un admin (events.manage_all) : tous ceux qu'il voit, comme avant.
 */
export function choosableGroups(groups: MemberGroup[], meId: string, allGroups: boolean): MemberGroup[] {
  return groups.filter((g) => g.system_key !== VIP_GROUP_KEY && (allGroups || g.member_group_members.some((m) => m.user_id === meId)));
}

/** « Membres Vendredi Party » : seulement pour qui est dans le groupe Vendredi Party (ou un admin). */
export function mayUseVip(groups: MemberGroup[], meId: string, allGroups: boolean): boolean {
  return allGroups || groups.some((g) => g.system_key === VIP_GROUP_KEY && g.member_group_members.some((m) => m.user_id === meId));
}

/** Personnes ajoutées une à une (compte ou numéro avec indicatif), sans invitations v2. */
export function PeoplePicker({ value, onChange, people, meId }: {
  value: AudienceValue; onChange: (v: AudienceValue) => void; people: Person[]; meId: string;
}) {
  const [search, setSearch] = useState('');
  const [phone, setPhone] = useState('');
  const [phoneError, setPhoneError] = useState<string | null>(null);
  const set = (patch: Partial<AudienceValue>) => onChange({ ...value, ...patch });
  const toggle = (id: string) => set({ invitees: value.invitees.includes(id) ? value.invitees.filter((x) => x !== id) : [...value.invitees, id] });
  const q = search.trim().toLowerCase();
  const others = people.filter((p) => p.id !== meId);
  const picked = others.filter((p) => value.invitees.includes(p.id));
  const found = q ? others.filter((p) => !value.invitees.includes(p.id) && p.display_name.toLowerCase().includes(q)).slice(0, PEOPLE_SHOWN) : [];
  const label = (p: Person) => (belowVip(p.role) && p.role !== 'basic' ? `${p.display_name} · ${roleName(p.role)}` : p.display_name);

  function addPhone() {
    const parsed = phoneForInvite(phone);
    if ('error' in parsed) return setPhoneError(parsed.error);
    setPhoneError(null);
    setPhone('');
    if (!value.phones.includes(parsed.phone)) set({ phones: [...value.phones, parsed.phone] });
  }

  return (
    <View style={{ gap: 10 }}>
      <T muted size={13}>Ajouter des personnes</T>
      {picked.length ? (
        <View style={s.wrap}>{picked.map((p) => <Chip key={p.id} label={`✕ ${label(p)}`} selected onPress={() => toggle(p.id)} />)}</View>
      ) : null}
      <Input accessibilityLabel="Chercher une personne à inviter" placeholder="Chercher par surnom" value={search} onChangeText={setSearch} />
      {found.length ? <View style={s.wrap}>{found.map((p) => <Chip key={p.id} label={`+ ${label(p)}`} onPress={() => toggle(p.id)} />)}</View> : null}
      {q && !found.length ? <T muted size={13}>Personne avec ce surnom : invite par numéro ci-dessous.</T> : null}
      <View style={s.row}>
        <Input accessibilityLabel="Inviter par numéro de téléphone" placeholder="+41 79 123 45 67" keyboardType="phone-pad" value={phone}
          onChangeText={setPhone} onSubmitEditing={addPhone} style={{ flex: 1 }} />
        <Button small label="Inviter" disabled={!phone.trim()} onPress={addPhone} />
      </View>
      <ErrorText error={phoneError} />
      {value.phones.length ? (
        <View style={s.wrap}>{value.phones.map((p) => <Chip key={p} label={`✕ ${displayInvitePhone(p)}`} selected onPress={() => set({ phones: value.phones.filter((x) => x !== p) })} />)}</View>
      ) : null}
      <T muted size={13}>Avec l’indicatif du pays (+41, +33, +34…). Un numéro sans compte voit l’événement dès qu’il se connecte à Party avec ce numéro ; les invités reçoivent une invitation privée dans l’app (pas de SMS).</T>
    </View>
  );
}
