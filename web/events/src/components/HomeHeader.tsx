import { router } from 'expo-router';
import { createElement } from 'react';
import { Pressable, ScrollView, StyleSheet, Text, useWindowDimensions, View } from 'react-native';
import { useSafeAreaInsets } from 'react-native-safe-area-context';

import { Title } from '@/components/ui';
import { BADGE_RED } from '@/lib/activityBadge';
import { duration, enter, pressTransition, transition } from '@/lib/motion';
import { agendaOn, storeApp } from '@/lib/features';
import { colors, font } from '@/lib/theme';

/** Icônes au trait (même dessin que les maquettes), en SVG dans la page : le module ne tourne que sur le web. */
export function Icon({ paths }: { paths: string[] }) {
  return createElement('svg', {
    width: 20, height: 20, viewBox: '0 0 24 24', fill: 'none', stroke: colors.text, strokeWidth: 2,
    strokeLinecap: 'round', strokeLinejoin: 'round', 'aria-hidden': true,
  }, paths.map((d) => createElement('path', { key: d, d })));
}
const SEARCH = ['M11 4a7 7 0 1 0 0 14a7 7 0 1 0 0-14', 'M20 20l-3.5-3.5'];
/** ✕ dessiné : le caractère « ✕ » passait par la police des emojis (carré « ? » sur le simulateur iPhone). */
export const CLOSE = ['M6 6l12 12', 'M18 6L6 18'];
const BELL = ['M6 8a6 6 0 1 1 12 0c0 7 3 8 3 8H3s3-1 3-8', 'M10 20a2 2 0 0 0 4 0'];

type HeaderProps = {
  searchOpen: boolean;
  onToggleSearch: () => void;
  important: number;
  onBell: () => void;
  /** Demandes de rendez-vous en attente (Agenda) : pastille du bouton « 📅 Agenda ». */
  agendaPending?: number;
  /** Haut de la liste : « + » dans l'en-tête plutôt que le bouton flottant, qui recouvrait « Absent » de la première
   * carte (recette du 27.11). Plus bas, le bouton flottant « + Proposer » reprend la main. */
  onPropose?: (() => void) | null;
};

/** « Événements » sur une ligne, « 📅 Agenda » (texte, pas une icône seule ; pastille des demandes de rendez-vous),
 * loupe et cloche à bulle rouge (nouveautés importantes non lues). */
export function HomeHeader({ searchOpen, onToggleSearch, important, onBell, agendaPending = 0, onPropose }: HeaderProps) {
  const many = important > 1 ? 's' : '';
  const bellLabel = important ? `Activité, ${important} nouveauté${many} importante${many}` : 'Activité';
  const screen = useWindowDimensions();
  const side = useSafeAreaInsets();
  // Largeur vraiment disponible : sans la colonne de la barre d'état de l'iPhone Duo plié (sinon titre en 28 et coupé).
  const width = screen.width - side.left - side.right;
  // App App Store (contrôle du 23.12) : « + Proposer » toujours en toutes lettres, le mot des notes de revue (iPad en mode
  // compatible = écran étroit) : titre en 20 sous 385 pt, et sous 375 pt « + Proposer » passe sur une deuxième ligne.
  const storeNarrow = storeApp && !!onPropose && width < 385;
  const stacked = storeNarrow && width < 375;
  // Le titre cède un peu de place au bouton Agenda sur un téléphone (jamais coupé : « Événem… »).
  const titleSize = storeNarrow && !stacked ? 20 : width < 380 ? 22 : width < 430 ? (onPropose ? 22 : 24) : 28;
  // « + Proposer » en toutes lettres (c'est le mot des notes de revue Apple) ; très petit écran : « + » seul (site).
  // Avec « 📅 Agenda » sur un téléphone, la place manque : l'Agenda passe en icône et « + Proposer » en « + ».
  const crowded = !!onPropose && agendaOn && width < 430;
  const proposeLabel = !storeApp && (width < 385 || crowded) ? '+' : '+ Proposer';
  const many2 = agendaPending > 1 ? 's' : '';
  const propose = onPropose ? (
    <Pressable accessibilityRole="button" accessibilityLabel="Proposer un événement" testID="home-propose" onPress={onPropose}
      style={({ pressed }) => [st.propose, pressTransition, pressed && st.pressed]}>
      <Text style={proposeLabel === '+' ? st.proposePlus : st.proposeText}>{proposeLabel}</Text>
    </Pressable>
  ) : null;
  const header = (
    <View style={st.header}>
      <Title level={1} size={titleSize} style={st.title}>Événements</Title>
      {agendaOn ? <Pressable accessibilityRole="button" testID="home-agenda"
        accessibilityLabel={agendaPending ? `Agenda, ${agendaPending} demande${many2} de rendez-vous` : 'Agenda'}
        onPress={() => router.push('/agenda')} style={({ pressed }) => [st.agenda, pressTransition, pressed && st.pressed]}>
        {/* Très petit écran (320 px) : l’icône seule, VoiceOver lit toujours « Agenda ». */}
        <Text style={st.agendaText}>{width < 360 || crowded ? '📅' : '📅 Agenda'}</Text>
        {agendaPending ? (
          <View key={agendaPending} testID="home-agenda-badge" style={[st.badge, enter('pop')]}>
            <Text style={st.badgeText}>{agendaPending > 99 ? '99+' : agendaPending}</Text>
          </View>
        ) : null}
      </Pressable> : null}
      {stacked ? null : propose}
      <Pressable accessibilityRole="button" accessibilityLabel={searchOpen ? 'Fermer la recherche' : 'Rechercher'}
        accessibilityState={{ expanded: searchOpen }} testID="home-search" onPress={onToggleSearch}
        style={({ pressed }) => [st.round, searchOpen && st.roundOn, pressTransition, pressed && st.pressed]}>
        <Icon paths={SEARCH} />
      </Pressable>
      <Pressable accessibilityRole="button" accessibilityLabel={bellLabel} testID="home-bell" onPress={onBell}
        style={({ pressed }) => [st.round, pressTransition, pressed && st.pressed]}>
        <Icon paths={BELL} />
        {important ? (
          <View key={important} testID="home-bell-badge" style={[st.badge, enter('pop')]}>
            <Text style={st.badgeText}>{important > 99 ? '99+' : important}</Text>
          </View>
        ) : null}
      </Pressable>
    </View>
  );
  // Deuxième ligne alignée à droite, au-dessus de « ✨ Avec l'IA » (même colonne).
  return stacked ? <>{header}<View style={st.under}>{propose}</View></> : header;
}

export type PillItem<K extends string> = { key: K; label: string; count?: number; selected: boolean; outline?: boolean };

/** Rangée de pastilles (sous-onglets + Filtres) qui tient sur une ligne et défile si besoin. */
export function HomePills<K extends string>({ items, onPress }: { items: PillItem<K>[]; onPress: (k: K) => void }) {
  return (
    <View role="tablist" style={st.pillsScroll}>
    <ScrollView horizontal showsHorizontalScrollIndicator={false} contentContainerStyle={st.pills}>
      {items.map((p) => (
        <Pressable key={p.key} accessibilityRole={p.outline ? 'button' : 'tab'} aria-selected={p.outline ? undefined : p.selected}
          accessibilityState={{ selected: p.selected }}
          accessibilityLabel={p.count ? `${p.label}, ${p.count} en attente de ton vote` : p.label}
          testID={`pill-${p.key}`} onPress={() => onPress(p.key)}
          style={({ pressed }) => [st.pill, p.selected ? st.pillOn : p.outline ? st.pillOutline : null,
            transition('background-color', duration.fast), pressed && st.pressed]}>
          <Text numberOfLines={1} style={[st.pillText, p.selected && st.pillTextOn]}>{p.label}</Text>
          {p.count ? (
            <View style={[st.pillBadge, p.selected && st.pillBadgeOn]}>
              <Text style={[st.pillBadgeText, p.selected && { color: colors.action }]}>{p.count}</Text>
            </View>
          ) : null}
        </Pressable>
      ))}
    </ScrollView>
    </View>
  );
}

const st = StyleSheet.create({
  header: { flexDirection: 'row', alignItems: 'center', gap: 8 },
  under: { flexDirection: 'row', justifyContent: 'flex-end' },
  agenda: { flexDirection: 'row', alignItems: 'center', minHeight: 44, paddingHorizontal: 11, borderRadius: 22, backgroundColor: colors.surface,
    borderWidth: 1, borderColor: 'rgba(255,79,154,0.55)' },
  agendaText: { color: colors.text, fontSize: 14, ...font.semibold },
  title: { flex: 1, minWidth: 0 },
  round: { width: 44, height: 44, borderRadius: 22, backgroundColor: colors.surface, alignItems: 'center', justifyContent: 'center',
    borderWidth: 1, borderColor: 'transparent' },
  roundOn: { backgroundColor: colors.surface2, borderColor: colors.accent },
  propose: { minWidth: 44, height: 44, paddingHorizontal: 12, borderRadius: 22, backgroundColor: colors.accent, alignItems: 'center', justifyContent: 'center' },
  proposeText: { color: colors.onAccent, fontSize: 15, ...font.bold },
  proposePlus: { color: colors.onAccent, fontSize: 26, lineHeight: 28, ...font.bold },
  pressed: { opacity: 0.75, transform: [{ scale: 0.95 }] },
  badge: { position: 'absolute', top: 1, right: -1, minWidth: 20, height: 20, paddingHorizontal: 5, borderRadius: 10,
    backgroundColor: BADGE_RED, borderWidth: 2, borderColor: colors.bg, alignItems: 'center', justifyContent: 'center' },
  badgeText: { color: '#FFFFFF', fontSize: 12, lineHeight: 14, ...font.bold },
  pillsScroll: { marginHorizontal: -16, flexGrow: 0 },
  pills: { gap: 6, paddingHorizontal: 16, alignItems: 'center' },
  pill: { flexDirection: 'row', alignItems: 'center', gap: 6, minHeight: 40, paddingHorizontal: 11, borderRadius: 20,
    backgroundColor: colors.surface, borderWidth: 1, borderColor: 'transparent' },
  pillOn: { backgroundColor: colors.action },
  pillOutline: { backgroundColor: 'transparent', borderColor: colors.lineStrong },
  pillText: { color: colors.textSoft, fontSize: 13, ...font.semibold },
  pillTextOn: { color: colors.onAction, ...font.bold },
  pillBadge: { minWidth: 18, height: 18, paddingHorizontal: 5, borderRadius: 9, backgroundColor: BADGE_RED, alignItems: 'center', justifyContent: 'center' },
  pillBadgeOn: { backgroundColor: '#FFFFFF' },
  pillBadgeText: { color: '#FFFFFF', fontSize: 12, ...font.bold },
});
