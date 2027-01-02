import { Children, isValidElement, useEffect, useRef, useState, type ReactNode, type Ref } from 'react';
import {
  ActivityIndicator,
  Image,
  Pressable,
  ScrollView,
  StyleSheet,
  Switch,
  Text,
  TextInput,
  useWindowDimensions,
  View,
  type StyleProp,
  type TextInputProps,
  type TextStyle,
  type ViewStyle,
} from 'react-native';
import { SafeAreaView, type Edge } from 'react-native-safe-area-context';

import { useMaySeePhoto } from '@/lib/auth';
import { openMiniProfile } from '@/lib/miniProfile';
import { shownError } from '@/lib/errors';
import { avatarColor, initials } from '@/lib/format';
import { duration, ease, enter, pressTransition, transition, type Enter } from '@/lib/motion';
import { colors, font, radius, type FontWeight } from '@/lib/theme';
import { PROFILE_PHOTOS } from '@/lib/photos';
import { supabase } from '@/lib/supabase';

export function Screen({
  children,
  scroll = true,
  edges = ['top'],
  contentStyle,
}: {
  children: ReactNode;
  scroll?: boolean;
  edges?: Edge[];
  contentStyle?: StyleProp<ViewStyle>;
}) {
  return (
    <SafeAreaView style={s.screen} edges={[...new Set<Edge>([...edges, 'left', 'right'])]}>
      {scroll ? (
        <ScrollView contentContainerStyle={[s.content, contentStyle]} keyboardShouldPersistTaps="handled">
          {children}
        </ScrollView>
      ) : (
        <View style={[{ flex: 1 }, contentStyle]}>{children}</View>
      )}
    </SafeAreaView>
  );
}

/** level : vrai titre pour les lecteurs d'écran (h1 de la page quand l'en-tête n'en montre pas). */
export function Title({ children, size = 28, style, level }: { children: ReactNode; size?: number; style?: StyleProp<TextStyle>; level?: 1 | 2 }) {
  return <Text role={level ? 'heading' : undefined} aria-level={level} style={[s.title, { fontSize: size }, style]}>{children}</Text>;
}

export function T({
  children,
  muted,
  size = 15,
  weight = 'body',
  color,
  style,
  numberOfLines,
}: {
  children: ReactNode;
  muted?: boolean;
  size?: number;
  weight?: FontWeight;
  color?: string;
  style?: StyleProp<TextStyle>;
  numberOfLines?: number;
}) {
  return (
    <Text
      numberOfLines={numberOfLines}
      style={[{ color: color ?? (muted ? colors.muted : colors.text), fontSize: size, ...font[weight] }, style]}
    >
      {children}
    </Text>
  );
}

export function Card({ children, style }: { children: ReactNode; style?: StyleProp<ViewStyle> }) {
  return <View style={[s.card, style]}>{children}</View>;
}

export function Section({ title, right, children, style }: { title: string; right?: ReactNode; children: ReactNode; style?: StyleProp<ViewStyle> }) {
  return (
    <Card style={style}>
      <View style={s.rowBetween}>
        <Title size={18} style={{ flexShrink: 1 }}>{title}</Title>
        {right}
      </View>
      {children}
    </Card>
  );
}

type ButtonVariant = 'primary' | 'secondary' | 'ghost' | 'danger' | 'dangerSolid';

export function Button({
  label,
  onPress,
  variant = 'primary',
  disabled,
  loading,
  style,
  small,
  accessibilityLabel,
  href,
}: {
  label: string;
  onPress?: () => void;
  /** Lien externe (paiement…) : un vrai <a target="_blank">, que Safari ouvre toujours dans un nouvel onglet (navigation
   * privée comprise ; window.open depuis le toucher y était ignoré). La page de l'événement reste ouverte derrière. */
  href?: string;
  variant?: ButtonVariant;
  disabled?: boolean;
  loading?: boolean;
  style?: StyleProp<ViewStyle>;
  small?: boolean;
  /** Libellé lu par VoiceOver quand le texte visible ne suffit pas (« + » → « Ajouter un accompagnant »). */
  accessibilityLabel?: string;
}) {
  const v = buttonVariants[variant];
  const link = href && !disabled ? ({ href, hrefAttrs: { target: '_blank', rel: 'noopener noreferrer' } } as object) : {};
  return (
    <Pressable
      {...link}
      accessibilityRole={href ? 'link' : 'button'}
      accessibilityLabel={accessibilityLabel ?? label}
      accessibilityState={{ disabled: !!(disabled || loading), busy: !!loading }}
      onPress={href ? undefined : onPress}
      disabled={disabled || loading}
      style={({ pressed }) => [
        s.button,
        pressTransition,
        small && { minHeight: 44, paddingHorizontal: 14 },
        { backgroundColor: v.bg, borderColor: v.border, opacity: disabled ? 0.45 : pressed ? 0.88 : 1 },
        pressed && !disabled && s.pressed,
        style,
      ]}
    >
      {loading ? (
        <ActivityIndicator color={v.fg} />
      ) : (
        <Text style={{ color: v.fg, ...font.bold, fontSize: small ? 13 : 15 }}>{label}</Text>
      )}
    </Pressable>
  );
}

const buttonVariants: Record<ButtonVariant, { bg: string; fg: string; border: string }> = {
  // Plein et lisible : rose profond + texte blanc ; secondaire = remplissage translucide (pas de simple contour).
  primary: { bg: colors.action, fg: colors.onAction, border: colors.action },
  secondary: { bg: colors.fill, fg: colors.text, border: 'transparent' },
  ghost: { bg: 'transparent', fg: colors.accent, border: 'transparent' },
  danger: { bg: 'rgba(255,99,99,0.12)', fg: colors.redSoft, border: 'transparent' },
  dangerSolid: { bg: colors.red, fg: colors.onRed, border: colors.red },
};

export function Chip({
  label,
  selected,
  onPress,
  color = colors.accent,
  disabled = false,
}: {
  label: string;
  selected?: boolean;
  onPress?: () => void;
  color?: string;
  disabled?: boolean;
}) {
  return (
    <Pressable
      accessibilityRole="button"
      accessibilityState={{ selected, disabled }}
      onPress={onPress}
      disabled={disabled}
      style={({ pressed }) => [
        s.chip,
        pressTransition,
        pressed && !disabled && s.pressed,
        selected ? { backgroundColor: color, borderColor: color } : { backgroundColor: colors.fill, borderColor: 'transparent' },
        disabled && { opacity: 0.45 },
      ]}
    >
      <Text numberOfLines={1} style={{ color: selected ? colors.onAccent : colors.textSoft, ...(selected ? font.bold : font.semibold), fontSize: 13 }}>{selected && !/^[✕✓+]/.test(label) ? '✓ ' : ''}{label}</Text>
    </Pressable>
  );
}

export function Badge({ label, fg, bg }: { label: string; fg: string; bg: string }) {
  return (
    <View style={[s.badge, { backgroundColor: bg }]}>
      <Text style={{ color: fg, ...font.bold, fontSize: 12 }}>{label}</Text>
    </View>
  );
}

/** Largeur d'écran (px) sous laquelle quatre / cinq onglets passent en grille au lieu d'être coupés. */
const GRID_BELOW_FOUR = 360;
const GRID_BELOW_FIVE = 384;

export function Segmented<K extends string>({
  options,
  value,
  onChange,
  disabled = false,
}: {
  options: { key: K; label: string; dot?: boolean }[];
  value: K;
  onChange: (k: K) => void;
  disabled?: boolean;
}) {
  const { width } = useWindowDimensions();
  // Quatre onglets ne tiennent pas sur une ligne sous 360 px, cinq sous 390 px (« À ve… » à 360) :
  // grille régulière (2 ou 3 par ligne).
  const grid = options.length > 3 && width < (options.length > 4 ? GRID_BELOW_FIVE : GRID_BELOW_FOUR);
  // Cinq onglets et plus : texte et marges un peu réduits, pour tenir sur une ligne dès 343 px.
  const compact = options.length > 4;
  // Pastille du choix qui glisse d'un onglet à l'autre (comme iOS), une fois les onglets mesurés ;
  // en grille, chaque onglet garde son propre fond.
  const [frames, setFrames] = useState<Partial<Record<K, { x: number; width: number }>>>({});
  const frame = grid ? undefined : frames[value];
  return (
    <View style={[s.segmented, grid && { flexWrap: 'wrap' }]} accessibilityRole="tablist">
      {frame ? (
        <View pointerEvents="none" style={[s.segmentOn, s.segmentThumb,
          { width: frame.width, transform: [{ translateX: frame.x }] }, transition('transform, width', 320, ease.out)]} />
      ) : null}
      {options.map((o) => {
        const on = o.key === value;
        return (
          <Pressable
            key={o.key}
            accessibilityRole="tab"
            accessibilityLabel={o.label}
            accessibilityState={{ selected: on, disabled }}
            aria-selected={on}
            disabled={disabled}
            onPress={() => onChange(o.key)}
            onLayout={(e) => {
              const { x, width: w } = e.nativeEvent.layout;
              setFrames((prev) => (prev[o.key]?.x === x && prev[o.key]?.width === w ? prev : { ...prev, [o.key]: { x, width: w } }));
            }}
            style={({ pressed }) => [
              s.segment,
              transition('background-color', duration.fast),
              grid && { flexBasis: options.length > 4 ? '30%' : '45%' },
              compact && { paddingHorizontal: 6 },
              on && !frame && s.segmentOn,
              pressed && !on && { backgroundColor: colors.fill },
            ]}
          >
            <Text numberOfLines={1} style={[{ color: on ? colors.onAction : colors.textSoft, ...font.semibold, fontSize: compact ? 12 : 13 }, transition('color', duration.base) as TextStyle]}>{o.label}</Text>
            {o.dot ? <View style={[s.dot, on && { backgroundColor: colors.onAccent }]} /> : null}
          </Pressable>
        );
      })}
    </View>
  );
}

/** Bouton en deux temps pour les actions irréversibles (pas de boîte de dialogue navigateur). */
export function ConfirmButton({
  label,
  confirmLabel,
  onConfirm,
  small,
  style,
  accessibilityLabel,
}: {
  label: string;
  confirmLabel: string;
  onConfirm: () => void | Promise<unknown>;
  small?: boolean;
  style?: StyleProp<ViewStyle>;
  /** Nom lu par VoiceOver du premier bouton (« Supprimer la demande de Zoé ») ; sinon le texte affiché. */
  accessibilityLabel?: string;
}) {
  const [armed, setArmed] = useState(false);
  const [busy, setBusy] = useState(false);
  if (!armed) return <Button small={small} variant="danger" label={label} style={style} accessibilityLabel={accessibilityLabel} onPress={() => setArmed(true)} />;
  return (
    <View style={[s.row, enter('fade'), style]}>
      <Button small={small} variant="secondary" label="Garder" style={{ flex: 1 }} onPress={() => setArmed(false)} />
      <Button
        small={small}
        variant="dangerSolid"
        label={confirmLabel}
        loading={busy}
        style={{ flex: 1 }}
        onPress={async () => {
          setBusy(true);
          try {
            await onConfirm();
          } finally {
            setBusy(false);
            setArmed(false);
          }
        }}
      />
    </View>
  );
}

/** Pastilles d’avatars qui se chevauchent, avec « +N » au-delà de la limite. */
export function AvatarStack({ people, max = 5, size = 26 }: { people: { id: string; name: string }[]; max?: number; size?: number }) {
  if (!people.length) return null;
  const shown = people.slice(0, max);
  const rest = people.length - shown.length;
  return (
    <View style={{ flexDirection: 'row', alignItems: 'center' }} accessibilityLabel={people.map((p) => p.name).join(', ')}>
      {shown.map((p, i) => (
        <View key={p.id} style={{ marginLeft: i ? -size * 0.3 : 0, borderRadius: 999, borderWidth: 2, borderColor: colors.surface }}>
          <Avatar id={p.id} name={p.name} size={size} profile={false} />
        </View>
      ))}
      {rest > 0 ? <T muted size={12} style={{ marginLeft: 6 }}>+{rest}</T> : null}
    </View>
  );
}

export function ToggleRow({
  label,
  hint,
  value,
  onChange,
  disabled = false,
}: {
  label: string;
  hint?: string;
  value: boolean;
  onChange: (v: boolean) => void;
  disabled?: boolean;
}) {
  return (
    // Toute la ligne se touche (52 px de haut) : l'interrupteur seul ne faisait que 40 × 20.
    <Pressable accessibilityRole="switch" aria-checked={value} accessibilityState={{ checked: value, disabled }} accessibilityLabel={label}
      disabled={disabled} onPress={() => onChange(!value)} style={s.toggleRow}>
      <View style={{ flex: 1, gap: 2 }}>
        <T>{label}</T>
        {hint ? <T muted size={12}>{hint}</T> : null}
      </View>
      {/* Dessin seulement : sur le web, seul aria-hidden cache l'interrupteur, et disabled ôte son <input> du focus (la
          ligne est l'interrupteur ; axe : label, nested-interactive). Couleurs données : même rendu, désactivé ou non. */}
      <View pointerEvents="none" aria-hidden accessibilityElementsHidden importantForAccessibility="no-hide-descendants">
        <Switch
          value={value}
          disabled
          trackColor={{ false: colors.fillStrong, true: colors.mint }}
          thumbColor="#FFFFFF"
          {...{ activeThumbColor: '#FFFFFF' }}
          ios_backgroundColor={colors.fillStrong}
        />
      </View>
    </Pressable>
  );
}

/** Champ qui s’entoure d’un halo néon tant qu’il a le focus (on voit où l’on écrit). */
function useFocusRing(props: TextInputProps) {
  const [focused, setFocused] = useState(false);
  return {
    focused,
    handlers: {
      onFocus: (e: Parameters<NonNullable<TextInputProps['onFocus']>>[0]) => { setFocused(true); props.onFocus?.(e); },
      onBlur: (e: Parameters<NonNullable<TextInputProps['onBlur']>>[0]) => { setFocused(false); props.onBlur?.(e); },
    },
  };
}

const inputTransition = transition('border-color, background-color', duration.base) as TextStyle;

export function Field({ label, hint, ...props }: TextInputProps & { label: string; hint?: string }) {
  const ring = useFocusRing(props);
  return (
    <View style={{ gap: 6 }}>
      <T muted size={13} weight="medium">{label}</T>
      <TextInput
        placeholderTextColor={colors.muted}
        accessibilityLabel={label}
        {...props}
        {...ring.handlers}
        style={[s.input, inputTransition, ring.focused && s.inputFocus, props.multiline && { height: 104, paddingTop: 12, textAlignVertical: 'top' }, props.style]}
      />
      {hint ? <T muted size={12}>{hint}</T> : null}
    </View>
  );
}

/** inputRef : pour redonner le focus au champ (ex. après le choix d'une suggestion d'@ dans une discussion). */
export function Input({ inputRef, ...props }: TextInputProps & { inputRef?: Ref<TextInput> }) {
  const ring = useFocusRing(props);
  return <TextInput ref={inputRef} placeholderTextColor={colors.muted} {...props} {...ring.handlers} style={[s.input, inputTransition, ring.focused && s.inputFocus, props.style]} />;
}

/** Cible tactile minimale (Apple, WCAG 2.5.8). */
const MIN_TARGET = 44;
const MEMBER_ID = /^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$/;

/** Photo ronde d'un membre ; toucher ouvre son mini-profil (partout : participants, discussions, groupes…).
 * profile={false} : simple image (ma propre carte, liste où toute la ligne ouvre déjà autre chose). */
export function Avatar({ id, name, size = 32, photo, profile = true }: { id: string; name: string; size?: number; photo?: string | null; profile?: boolean }) {
  const face = <AvatarFace id={id} name={name} size={size} photo={photo} />;
  if (!profile || !MEMBER_ID.test(id)) return face;
  return (
    // Cible de 44 px même pour une petite photo (hitSlop est ignoré sur le web) : marge négative, la mise en page ne bouge pas.
    <Pressable accessibilityRole="button" accessibilityLabel={`Profil de ${name}`} hitSlop={6} onPress={() => openMiniProfile(id)}
      style={{ padding: Math.max(0, (MIN_TARGET - size) / 2), margin: -Math.max(0, (MIN_TARGET - size) / 2) }}>
      {face}
    </Pressable>
  );
}

/** Durée des liens signés des photos ; on les réutilise jusqu'à 1 min avant leur fin. */
const PHOTO_URL_TTL_S = 300;
const PHOTO_URL_REUSE_MS = (PHOTO_URL_TTL_S - 60) * 1000;
const signedPhotos = new Map<string, { at: number; url: Promise<string | null> }>();

/** Un seul lien signé par photo pour toute la page (campagne 2 : la même photo était signée et téléchargée 3 à 5 fois,
 * une fois par carte ou à chaque nouvel affichage, chaque lien neuf déjouant le cache du navigateur). */
export function signedPhotoUrl(path: string): Promise<string | null> {
  const hit = signedPhotos.get(path);
  if (hit && Date.now() - hit.at < PHOTO_URL_REUSE_MS) return hit.url;
  const url = supabase.storage.from(PROFILE_PHOTOS).createSignedUrl(path, PHOTO_URL_TTL_S)
    .then(({ data }) => data?.signedUrl ?? null)
    .catch(() => null);
  signedPhotos.set(path, { at: Date.now(), url });
  void url.then((u) => { if (!u) signedPhotos.delete(path); });
  return url;
}

function AvatarFace({ id, name, size, photo }: { id: string; name: string; size: number; photo?: string | null }) {
  const [signed, setSigned] = useState<{ path: string; url: string } | null>(null);
  const url = signed && signed.path === photo ? signed.url : null;
  const maySee = useMaySeePhoto();
  const allowed = !!photo && maySee(photo);
  useEffect(() => {
    let mounted = true;
    if (photo && allowed) {
      void signedPhotoUrl(photo).then((signedUrl) => {
        if (mounted && signedUrl) setSigned({ path: photo, url: signedUrl });
      });
    }
    return () => { mounted = false; };
  }, [photo, allowed]);
  return (
    <View style={[s.avatar, { width: size, height: size, backgroundColor: avatarColor(id) }]}>
      {url
        ? <Image accessibilityLabel={`Photo de ${name}`} source={{ uri: url }} style={{ width: size, height: size, borderRadius: size / 2 }} onError={() => { if (photo) signedPhotos.delete(photo); setSigned(null); }} />
        : <Text style={{ color: colors.onAccent, ...font.bold, fontSize: size * 0.36 }}>{initials(name)}</Text>}
    </View>
  );
}

export function Loading() {
  return (
    <View style={{ flex: 1, alignItems: 'center', justifyContent: 'center', backgroundColor: colors.bg }}>
      {/* Nommé : sur le web, une barre de progression sans nom (axe aria-progressbar-name, page encore en chargement). */}
      <ActivityIndicator color={colors.accent} accessibilityLabel="Chargement…" />
    </View>
  );
}

/** Contenu qui apparaît en douceur quand il est affiché (nouvelle section, nouvelle ligne…). L’animation est
 * fixée à l’apparition : changer `kind` ensuite ne la rejoue pas (une nouvelle animation CSS repartirait). */
export function Reveal({ children, kind = 'rise', index = 0, style }: { children: ReactNode; kind?: Enter | null; index?: number; style?: StyleProp<ViewStyle> }) {
  const [motion] = useState(() => (kind ? enter(kind, index) : undefined));
  return <View style={[motion, style]}>{children}</View>;
}

/** Chaque bloc d’un écran entre en cascade à l’ouverture ; un bloc qui apparaît plus tard entre seul. */
export function Cascade({ children }: { children: ReactNode }) {
  return (
    <>
      {Children.toArray(children).map((child, i) => (
        <Reveal key={isValidElement(child) ? child.key ?? i : i} index={i}>{child}</Reveal>
      ))}
    </>
  );
}

/**
 * Jauge : chaque part est une couche qui s’étire (transform scaleX), jamais une largeur qui change.
 * Elle se remplit depuis la gauche à son apparition, puis glisse d’une valeur à l’autre.
 */
export function Meter({ parts, height = 6, track = colors.line, style }: {
  /** height={null} : la jauge prend la hauteur que lui donne `style` (fond d’une option de sondage). */
  parts: { fraction: number; color: string }[]; height?: number | null; track?: string; style?: StyleProp<ViewStyle>;
}) {
  // Couches cumulées, la plus longue dessous : « 3 oui + 2 si besoin » = rose sur lavande.
  const layers = parts.map((p, i) => ({
    color: p.color,
    end: Math.max(0, Math.min(1, parts.slice(0, i + 1).reduce((total, q) => total + q.fraction, 0))),
  })).reverse();
  return (
    <View style={[{ borderRadius: 99, backgroundColor: track, overflow: 'hidden' }, height != null && { height }, style]}>
      <View style={[StyleSheet.absoluteFill, enter('grow')]}>
        {layers.map((l, i) => (
          <View key={i} style={[StyleSheet.absoluteFill, s.meterFill, { backgroundColor: l.color, transform: [{ scaleX: l.end }] },
            transition('transform', duration.slow)]} />
        ))}
      </View>
    </View>
  );
}

/** Bloc gris qui respire pendant un chargement, à la place du contenu attendu. */
export function Skeleton({ width = '100%', height = 14, radius: r = 8, style }: { width?: ViewStyle['width']; height?: number; radius?: number; style?: StyleProp<ViewStyle> }) {
  return <View style={[{ width, height, borderRadius: r, backgroundColor: colors.fillStrong }, enter('shimmer'), style]} />;
}

const TOAST_MS = 2400;

/** Confirmation courte en bas de l’écran (« Lien copié »…) : monte, reste un instant, puis s’efface. */
export function Toast({ message, onHide }: { message: string; onHide: () => void }) {
  const [leaving, setLeaving] = useState(false);
  const hide = useRef(onHide);
  useEffect(() => { hide.current = onHide; }, [onHide]);
  useEffect(() => {
    const out = setTimeout(() => setLeaving(true), TOAST_MS);
    const done = setTimeout(() => hide.current(), TOAST_MS + duration.base);
    return () => { clearTimeout(out); clearTimeout(done); };
  }, []);
  return (
    <View pointerEvents="none" style={s.toastWrap}>
      <View accessibilityRole="alert" accessibilityLiveRegion="polite"
        style={[s.toast, enter('rise'), transition('opacity, transform', duration.base), leaving && { opacity: 0, transform: [{ translateY: 8 }] }]}>
        <Text style={{ color: colors.text, ...font.semibold, fontSize: 14, textAlign: 'center' }}>{shownError(message)}</Text>
      </View>
    </View>
  );
}

export function ErrorText({ error }: { error: string | null }) {
  if (!error) return null;
  return <Text accessibilityRole="alert" accessibilityLiveRegion="polite" style={{ color: colors.coralSoft, fontSize: 14, ...font.body }}>{shownError(error)}</Text>;
}

export function Empty({ children }: { children: ReactNode }) {
  return (
    <View style={{ padding: 24, alignItems: 'center' }}>
      <T muted style={{ textAlign: 'center' }}>{children}</T>
    </View>
  );
}

/** Ligne de réglage iOS : pictogramme sur pastille colorée, libellé, aide, chevron ; surlignée sous le doigt. */
export function LinkRow({ label, hint, onPress, icon, tint = colors.surface2, badge }: {
  label: string; hint?: string; onPress: () => void; icon?: string; tint?: string;
  /** Pastille rouge (nombre), comme sur une ligne des Réglages de l'iPhone. */
  badge?: string | null;
}) {
  return (
    <Pressable accessibilityRole="button" onPress={onPress} accessibilityLabel={badge ? `${label}, ${badge} à voir` : undefined}
      style={({ pressed }) => [s.toggleRow, s.linkRow, transition('background-color', duration.fast), pressed && { backgroundColor: 'rgba(255,255,255,0.06)' }]}>
      {icon ? <View style={[s.iconTile, { backgroundColor: tint }]}><Text style={{ fontSize: 16 }}>{icon}</Text></View> : null}
      <View style={{ flex: 1, gap: 2 }}>
        <T>{label}</T>
        {hint ? <T muted size={12}>{hint}</T> : null}
      </View>
      {badge ? <View style={s.rowBadge}><Text style={s.rowBadgeText}>{badge}</Text></View> : null}
      <View style={s.disclosure} />
    </Pressable>
  );
}

/** Liste compacte façon Réglages : les lignes se suivent, séparées par un trait fin (sans grands espaces). */
export function Rows({ children }: { children: ReactNode }) {
  const rows = Children.toArray(children).filter(Boolean);
  return (
    <View>
      {/* Clé de la ligne elle-même : une ligne insérée ne recrée pas (ni ne ré-anime) celles qui suivent. */}
      {rows.map((row, i) => (
        <View key={isValidElement(row) ? row.key ?? i : i}>
          {i ? <View style={s.divider} /> : null}
          {row}
        </View>
      ))}
    </View>
  );
}

/** Séparateur d’une liste groupée, aligné sur le texte (après le pictogramme), comme dans Réglages. */
export function RowDivider({ inset = 58 }: { inset?: number }) {
  return <View style={[s.divider, { marginLeft: inset }]} />;
}

export const s = StyleSheet.create({
  screen: { flex: 1, backgroundColor: colors.bg },
  // Colonne centrée : sur le web desktop l'app garde une largeur de téléphone
  content: { padding: 16, gap: 14, paddingBottom: 48, width: '100%', maxWidth: 640, alignSelf: 'center' },
  title: { color: colors.text, ...font.display, letterSpacing: -0.4 },
  card: { backgroundColor: colors.surface, borderColor: colors.line, borderWidth: 1, borderRadius: radius.lg, padding: 16, gap: 12 },
  rowBetween: { flexDirection: 'row', alignItems: 'center', justifyContent: 'space-between', gap: 12 },
  row: { flexDirection: 'row', alignItems: 'center', gap: 8 },
  wrap: { flexDirection: 'row', flexWrap: 'wrap', gap: 6 },
  button: { minHeight: 52, paddingVertical: 12, borderRadius: radius.md, borderWidth: 1, alignItems: 'center', justifyContent: 'center', paddingHorizontal: 18 },
  // maxWidth : un très long prénom reste dans sa ligne (« … ») au lieu de sortir de l'écran.
  chip: { maxWidth: '100%', minHeight: 44, paddingHorizontal: 12, paddingVertical: 8, borderRadius: radius.pill, borderWidth: 1, alignItems: 'center', justifyContent: 'center' },
  badge: { alignSelf: 'flex-start', paddingHorizontal: 10, paddingVertical: 4, borderRadius: radius.pill },
  segmented: { flexDirection: 'row', gap: 2, padding: 3, borderRadius: 13, backgroundColor: colors.fill },
  segment: { flexGrow: 1, flexShrink: 1, flexBasis: 'auto', minWidth: 0, minHeight: 44, paddingVertical: 8, paddingHorizontal: 10, borderRadius: 10, alignItems: 'center', justifyContent: 'center', flexDirection: 'row', gap: 6 },
  segmentThumb: { position: 'absolute', top: 3, bottom: 3, left: 0, borderRadius: 10 },
  // Blanc sur le rose foncé des gros boutons (AA) : sur #FF4F9A le contraste n'était que de 3,07:1 (campagne 2).
  segmentOn: { backgroundColor: colors.action, shadowColor: colors.accent, shadowOpacity: 0.35, shadowRadius: 10, shadowOffset: { width: 0, height: 3 } },
  dot: { width: 7, height: 7, borderRadius: 4, backgroundColor: colors.accent },
  toggleRow: { flexDirection: 'row', alignItems: 'center', gap: 12, minHeight: 52 },
  input: {
    // Champ + bouton sur une ligne (« Ajouter », « Valider ») : sans minWidth 0, la largeur propre du champ HTML
    // poussait le bouton hors de l'écran sur un petit écran ou avec un texte agrandi.
    minWidth: 0,
    height: 48,
    borderRadius: 12,
    borderWidth: 1.5,
    borderColor: 'transparent',
    backgroundColor: colors.fill,
    color: colors.text,
    paddingHorizontal: 12,
    ...font.body,
    fontSize: 16,
  },
  inputFocus: { borderColor: colors.accent, backgroundColor: colors.fillStrong },
  avatar: { borderRadius: 999, alignItems: 'center', justifyContent: 'center' },
  pressed: { transform: [{ scale: 0.97 }] },
  linkRow: { marginHorizontal: -8, paddingHorizontal: 8, paddingVertical: 8, borderRadius: 12 },
  iconTile: { width: 30, height: 30, borderRadius: 8, alignItems: 'center', justifyContent: 'center' },
  rowBadge: { minWidth: 22, height: 22, paddingHorizontal: 7, borderRadius: 11, backgroundColor: '#D70015', alignItems: 'center', justifyContent: 'center' },
  rowBadgeText: { color: '#fff', fontSize: 13, fontWeight: '700' },
  disclosure: { width: 8, height: 8, borderRightWidth: 2, borderTopWidth: 2, borderColor: colors.muted, opacity: 0.7, transform: [{ rotate: '45deg' }], marginRight: 4 },
  headerButton: { flexDirection: 'row', alignItems: 'center', gap: 4, minHeight: 44, minWidth: 44, paddingHorizontal: 8 },
  chevron: { width: 12, height: 12, borderLeftWidth: 2.5, borderBottomWidth: 2.5, borderColor: colors.accent, transform: [{ rotate: '45deg' }], marginLeft: 6, marginRight: 2 },
  divider: { height: 1, backgroundColor: colors.line },
  // Position fixe (web) : le toast reste en bas de l’écran même quand la page défile.
  meterFill: { transformOrigin: 'left' },
  toastWrap: { position: 'fixed' as 'absolute', left: 16, right: 16, bottom: 88, alignItems: 'center', zIndex: 50 },
  toast: { maxWidth: 420, paddingHorizontal: 18, paddingVertical: 12, borderRadius: radius.pill, backgroundColor: colors.surface2,
    borderWidth: 1, borderColor: colors.lineStrong, shadowColor: '#000', shadowOpacity: 0.4, shadowRadius: 16, shadowOffset: { width: 0, height: 6 } },
});

/** ‹ Retour d’en-tête, comme sur iPhone : chevron et nom de l’écran précédent, teintés. */
/** Sous cette largeur (petit écran, texte agrandi), le ‹ de retour perd son libellé : il chevauchait les actions de droite. */
const BACK_LABEL_MIN_WIDTH = 330;

/** iconOnly : écran au titre centré (discussion) où le libellé chevaucherait le titre ; VoiceOver lit toujours « Retour : … ». */
export function HeaderBack({ label, onPress, iconOnly = false }: { label: string; onPress: () => void; iconOnly?: boolean }) {
  const { width } = useWindowDimensions();
  return (
    <Pressable accessibilityRole="button" accessibilityLabel={`Retour : ${label}`} onPress={onPress}
      style={({ pressed }) => [s.headerButton, { opacity: pressed ? 0.4 : 1 }]}>
      <View style={s.chevron} />
      {!iconOnly && width >= BACK_LABEL_MIN_WIDTH ? (
        <Text numberOfLines={1} style={{ color: colors.accent, fontSize: 17, maxWidth: 160, ...font.medium }}>{label}</Text>
      ) : null}
    </Pressable>
  );
}

/** Action d’en-tête en texte teinté (« Modifier »…) ; l’action principale est en gras. */
export function HeaderAction({ label, onPress, prominent, accessibilityLabel }: { label: string; onPress: () => void; prominent?: boolean; accessibilityLabel?: string }) {
  return (
    <Pressable accessibilityRole="button" accessibilityLabel={accessibilityLabel ?? label} onPress={onPress}
      style={({ pressed }) => [s.headerButton, { opacity: pressed ? 0.4 : 1 }]}>
      <Text style={{ color: colors.accent, fontSize: 17, ...(prominent ? font.semibold : font.body) }}>{label}</Text>
    </Pressable>
  );
}
