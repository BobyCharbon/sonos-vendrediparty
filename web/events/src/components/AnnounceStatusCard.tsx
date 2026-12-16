import { useCallback, useEffect, useState } from 'react';
import { Modal, StyleSheet, View } from 'react-native';

import { formatShort } from '@/lib/format';
import { announceSentence, fetchAnnounceModes, fetchAnnounceStatus, statusLine, turnOnAnnounce, type AnnounceMode, type AnnounceStatus } from '@/lib/groupAnnounce';
import { colors, radius } from '@/lib/theme';
import { AnnounceToggle } from './AnnounceToggle';
import { SheetBackdrop } from './SheetGesture';
import { Button, Card, ErrorText, T } from './ui';

type Props = {
  eventId: string;
  /** Groupes choisis qui voient l'événement. */
  groupIds: string[];
  /** Réservé aux Membres Vendredi Party. */
  vip: boolean;
  announceOn: boolean;
  /** Noms des groupes prévenus (titre de la confirmation). */
  names?: string;
  refreshKey?: string;
  onChanged: () => void;
};

/**
 * Fiche, pour l'organisateur d'un événement de groupe publié : où en est l'annonce (« Annonce en attente / envoyée /
 * refusée », groupe en attente de validation) ; « Prévenir le groupe » s'allume encore ici après la publication.
 */
export function AnnounceStatusCard({ eventId, groupIds, vip, announceOn, names, refreshKey, onChanged }: Props) {
  const [rows, setRows] = useState<AnnounceStatus[] | null>(null);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  // Prévenir part tout de suite et ne s'annule pas (16.12) : une confirmation d'abord, comme « Fixer cette date ».
  const [asking, setAsking] = useState<AnnounceMode[] | null>(null);
  const ask = () => fetchAnnounceModes(groupIds, vip).then((m) => setAsking(Object.values(m)), () => setAsking(['request']));

  const load = useCallback(() => fetchAnnounceStatus(eventId).then(setRows, () => setRows([])), [eventId]);
  useEffect(() => { void load(); }, [load, refreshKey, announceOn]);

  async function turnOn(on: boolean) {
    if (!on) return;
    setBusy(true);
    setError(null);
    try {
      await turnOnAnnounce(eventId);
      onChanged();
      await load();
    } catch {
      setError('« Prévenir le groupe » n’a pas été enregistré. Réessaie.');
    } finally {
      setBusy(false);
    }
  }

  if ((!groupIds.length && !vip) || rows === null) return null;
  return (
    <Card>
      <T weight="bold">Annonce au groupe</T>
      {rows.map((r) => (
        <View key={`${r.group}:${r.status}`} accessibilityRole="text">
          <T size={14} color={r.status === 'refused' || r.status === 'group_refused' ? colors.coral : r.status.includes('pending') ? colors.textSoft : colors.mint}>
            {statusLine(r, formatShort)}
          </T>
        </View>
      ))}
      {!announceOn ? <AnnounceToggle groupIds={groupIds} vip={vip} value={false} onChange={(v) => { if (v) void ask(); }} disabled={busy} /> : null}
      {announceOn && !rows.some((r) => !r.status.startsWith('group_')) ? (
        <T muted size={13}>L’annonce partira dès que le groupe verra l’événement.</T>
      ) : null}
      <ErrorText error={error} />
      <Modal visible={!!asking} transparent animationType="fade" onRequestClose={() => setAsking(null)}>
        <View style={st.overlay}>
          <SheetBackdrop onPress={() => setAsking(null)} />
          <View style={st.card} accessibilityViewIsModal accessibilityRole="alert">
            <T weight="bold" size={18}>{names ? `Prévenir le groupe « ${names} » ?` : 'Prévenir le groupe ?'}</T>
            <T size={14} color={colors.textSoft}>{announceSentence(true, asking ?? [])} Ça ne s’annule pas.</T>
            <Button label="Prévenir" loading={busy} disabled={busy} onPress={async () => {
              await turnOn(true);
              setAsking(null);
            }} />
            <Button label="Annuler" variant="secondary" onPress={() => setAsking(null)} />
          </View>
        </View>
      </Modal>
    </Card>
  );
}

const st = StyleSheet.create({
  overlay: { flex: 1, backgroundColor: 'rgba(10,6,22,0.85)', alignItems: 'center', justifyContent: 'center', padding: 16 },
  card: { width: '100%', maxWidth: 380, gap: 12, padding: 20, borderRadius: radius.lg, backgroundColor: colors.surface, borderWidth: 1, borderColor: colors.lineStrong },
});
