import { router, type Href } from 'expo-router';
import { Pressable, View } from 'react-native';

import { useAgendaBadge } from '@/lib/agenda';
import { openPronoList, usePronoBadge } from '@/lib/pronos';
import { useAuth } from '@/lib/auth';
import { agendaOn, discussionsOn, pronosOn, storeApp } from '@/lib/features';
import { useShellFeedback } from '@/lib/shellFeedback';
import { hasCompleteIdentity } from '@/lib/profile';
import { roleName, roleRank } from '@/lib/roles';
import { AppInviteCard } from './AppInviteCard';
import { ZicouBubbleToggle } from './ZicouBubbleToggle';
import { IdentityForm } from './IdentityForm';
import { MoonBanner, MoonButton, usePause } from './NotificationPause';
import { Avatar, Button, Card, LinkRow, RowDivider, s, Screen, Section, T, Title } from './ui';
import { colors } from '@/lib/theme';

/** Demande à la page Party qui entoure le module d'ouvrir un de ses onglets (Ton avis, Événements…). */
export function openPartyTab(tab: string, path?: string) {
  if (typeof window === 'undefined') return;
  if (window.parent !== window) window.parent.postMessage({ type: 'party-events:open-tab', tab, path }, location.origin);
  else if (path) router.push(path as Href);
}

/** Réglages du compte Party : profil (prénom, nom, surnom, photo), accès aux événements, notifications, compte. */
export function Settings({ topInset = false }: { topInset?: boolean }) {
  const { profile, signOut, can, rank, isAdmin, eventsOpen } = useAuth();
  const pause = usePause();
  const feedback = useShellFeedback();
  const agendaPending = useAgendaBadge(agendaOn && profile && eventsOpen && hasCompleteIdentity(profile) ? profile.id : null);
  const pronoTodo = usePronoBadge(pronosOn && profile && eventsOpen && hasCompleteIdentity(profile) ? profile.id : null);
  if (!profile) return null;
  const complete = hasCompleteIdentity(profile);
  const active = eventsOpen && complete;
  const status = profile.status === 'banned' ? 'Accès retiré' : rank >= 99 ? 'Root' : roleName(profile.role);

  return (
    <Screen edges={topInset ? ['top'] : []}>
      {/* Lune en haut à droite (avis de l'admin) : pause de toutes les notifications, sauf celles d'admin. */}
      <View style={{ zIndex: 20 }}>
        <Title>Réglages</Title>
        <MoonButton pause={pause} />
      </View>
      <MoonBanner pause={pause} />
      {/* Carte du compte : comme l'identifiant Apple en tête des Réglages, elle ouvre « Mon profil ». */}
      <Pressable
        accessibilityRole="button"
        accessibilityLabel={`Mon profil : ${profile.display_name || 'profil à compléter'}`}
        disabled={!complete}
        onPress={() => router.push('/settings/profile')}
        style={({ pressed }) => [s.card, s.row, { gap: 14 }, pressed && { backgroundColor: colors.surface2 }]}
      >
        <Avatar id={profile.id} name={profile.display_name || '?'} photo={profile.avatar_url} size={60} profile={false} />
        <View style={{ flex: 1, gap: 2 }}>
          <T weight="bold" size={19}>{profile.display_name || 'Profil à compléter'}</T>
          <T muted size={13}>{status}{profile.phone ? ` · +${profile.phone.replace(/^\+/, '')}` : ''}</T>
          {complete ? <T muted size={13}>Mon profil : surnom, photo, prénom et nom</T> : null}
        </View>
        {complete ? <View style={{ width: 8, height: 8, borderRightWidth: 2, borderTopWidth: 2, borderColor: colors.muted, opacity: 0.7, transform: [{ rotate: '45deg' }] }} /> : null}
      </Pressable>

      {/* Profil incomplet : le formulaire reste ici, c'est la seule chose à faire. */}
      {!complete ? (
        <Section title="Complète ton profil">
          <T muted size={14}>{storeApp  // version 1.0 de l'app App Store (16.12) : ni Jeux ni Musique
            ? 'Ton surnom et ta photo apparaîtront dans les événements.'
            : 'Ton surnom et ta photo apparaîtront dans les jeux et les événements.'}</T>
          <IdentityForm profile={profile} submitLabel="Enregistrer" />
        </Section>
      ) : null}

      <Section title="Événements du groupe">
        {active ? <T muted size={14}>{can('events.view') ? `Tu fais partie du groupe Vendredi Party : événements, sondages${discussionsOn ? ' et discussions' : ''}.` : 'Tu vois les événements publics et ceux où on t’invite.'}</T> : null}
        {eventsOpen && !complete ? <T muted size={14}>Complète ton profil (prénom, nom et surnom) pour voir les événements.</T> : null}
        {profile.status === 'banned' ? <T muted size={14}>Ton accès a été retiré par un admin.</T> : null}
        {active ? <Button label="Voir les événements" variant="secondary" onPress={() => openPartyTab('events')} /> : null}
      </Section>

      {/* Inviter des amis dans Party (avis 84fab3987f68) : tout rôle qui a le droit « Inviter dans Party ». */}
      {/* Lien personnel « X t'invite sur Party » : « Mes amis dans Party », absent de l'app App Store (manifeste de la 1.0 ;
          recette de la BETA 240 : la carte restait dans la page derrière les Réglages natifs). */}
      {complete && can('members.invite') && !storeApp ? <AppInviteCard /> : null}

      {/* Autres apps (17.11) : ce ne sont pas des réglages mais des apps de Party, à part (iOS : SettingsView, même section). */}
      {active && (agendaOn || pronosOn) ? (
        <View style={{ gap: 6 }} testID="settings-other-apps">
          <T size={12} weight="bold" color={colors.muted} style={{ letterSpacing: 1, paddingHorizontal: 4 }}>AUTRES APPS</T>
          <Card style={{ gap: 0, paddingVertical: 4 }}>
            {agendaOn ? <LinkRow icon="📅" tint="#D92A73" label="Agenda" hint={agendaPending ? `${agendaPending} demande${agendaPending > 1 ? 's' : ''} de rendez-vous` : 'Ta semaine et qui est libre'}
              badge={agendaPending ? String(agendaPending > 99 ? '99+' : agendaPending) : null} onPress={() => router.push('/agenda?from=settings')} /> : null}
            {agendaOn && pronosOn ? <RowDivider /> : null}
            {pronosOn ? <LinkRow icon="🔮" tint="#7B6CF6" label="Pronos" hint={pronoTodo ? `${pronoTodo} à jouer ou à dévoiler` : 'Devine, joue pour l’honneur, grimpe au classement'}
              badge={pronoTodo ? String(pronoTodo > 99 ? '99+' : pronoTodo) : null} onPress={() => openPronoList(undefined, (path) => router.push(path as never))} /> : null}
          </Card>
        </View>
      ) : null}

      <Card style={{ gap: 0, paddingVertical: 4 }}>
        {active ? (
          <>
            <LinkRow icon="🔔" tint="#FF5A5F" label="Notifications" hint="Ce que tu reçois, quand ; catégories et tags suivis" onPress={() => router.push('/settings/notifications')} />
            <RowDivider />
            <LinkRow icon="👥" tint="#0A84FF" label="Groupes" hint="Les groupes dont tu fais partie ; crée les tiens" onPress={() => router.push('/groups')} />
            <RowDivider />
            <LinkRow icon="📆" tint="#FF9F0A" label="Agenda Vendredi Party" hint="Le rajouter dans l’agenda de ton téléphone" onPress={() => router.push('/settings/calendar')} />
            <RowDivider />
          </>
        ) : null}
        {isAdmin ? (
          <>
            <LinkRow icon="🛡️" tint="#5E5CE6" label="Administration" hint="Demandes, membres, rôles et droits" onPress={() => router.push('/admin')} />
            <RowDivider />
            {rank >= roleRank('admin') ? (
              <>
                {/* Avis 0abef7ffe7ba (13.11) : les connexions récentes en un toucher depuis les Réglages. */}
                <LinkRow icon="🕒" tint="#30B0C7" label="Connexions récentes" hint="Qui s’est connecté aujourd’hui, hier, cette semaine" onPress={() => router.push('/admin/users')} />
                <RowDivider />
              </>
            ) : null}
          </>
        ) : null}
        {can('party.admin') && can('party.settings') ? (
          <>
            {/* Page de Party (hors du module) : ce qui concerne toute la soirée, pas seulement la musique.
                App App Store, version 1.0 (16.12) : ni Musique ni Jeux, ni leur admin (gérés sur le site). */}
            {storeApp ? null : (
              <>
                <LinkRow icon="👥" tint="#0A84FF" label="Invités, messages et notifications" hint="Messages des invités, invités, bannis, notifications de l’hôte" onPress={() => openPartyTab('host')} />
                <RowDivider />
              </>
            )}
            {/* Avis eb710b132330 : un message pour tout le monde (maintenance, information, annonce), sur tous les onglets. */}
            <LinkRow icon="📣" tint="#FF9F0A" label="Annonce et maintenance" hint="Un message pour tout le monde, sur tous les onglets" onPress={() => openPartyTab('notice')} />
            <RowDivider />
            {/* Page admin de Party (hors du module) : entrée avec le compte, sans code PIN. Gardée en secours. */}
            {storeApp ? null : (
              <>
                <LinkRow icon="🎛️" tint="#636366" label="Admin de la soirée" hint="Musique, enceintes, joueurs, jeux et réglages du site" onPress={() => { window.top!.location.href = '/admin'; }} />
                <RowDivider />
              </>
            )}
          </>
        ) : null}
        {/* Page de Party (hors du module) : un onglet par jeu (Purify Test pour commencer), à montrer si on veut. */}
        {/* App App Store : pas de Purify Test (refus 1.4.3, 25.11), donc pas de ses stats. */}
        {storeApp ? null : (
          <>
            <LinkRow icon="🏆" tint="#FF9F0A" label="Mes stats de jeu" hint="Purify Test : ton dernier score, ton radar et ton record" onPress={() => openPartyTab('stats')} />
            <RowDivider />
          </>
        )}
        {/* « Ton avis » : Guest+ et au-dessus (droit « Écrire un avis »), et l’hôte (« Retours »). Sorti de la barre
            d’onglets le 4.11 (onglet Zicou) : la pastille des avis à traiter / réponses reçues est sur cette ligne. Sorti de
            l’app App Store le 16.12 (le serveur refuse /api/feedback* à l’app) : jamais dans l’app. */}
        {!storeApp && (can('feedback.write') || feedback?.allowed) ? (
          <>
            <LinkRow icon="💬" tint="#30D158" label={feedback?.label ?? 'Ton avis'}
              hint={feedback?.label === 'Retours' ? 'Les idées et bugs des invités ; ton avis aussi' : 'Une idée, un bug ? Écris à l’organisateur'}
              badge={feedback?.badge} onPress={() => openPartyTab('feedback')} />
            <RowDivider />
          </>
        ) : null}
        <LinkRow icon="🔒" tint="#0A84FF" label="Confidentialité" hint="Personnes bloquées, conditions d’utilisation, tes données" onPress={() => router.push('/settings/privacy')} />
        <RowDivider />
        <LinkRow icon="⚙️" tint="#636366" label="Gérer mon compte" hint="Suppression du compte" onPress={() => router.push('/settings/account')} />
      </Card>

      <ZicouBubbleToggle />

      <Button label="Se déconnecter" variant="danger" onPress={signOut} />
    </Screen>
  );
}
