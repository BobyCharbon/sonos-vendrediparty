import { useEffect, useState, type ReactNode } from 'react';
import { Platform } from 'react-native';
import { SafeAreaInsetsContext } from 'react-native-safe-area-context';

type Insets = { top: number; right: number; bottom: number; left: number };

/** Marges fournies par Party quand le module est affiché dans son cadre (même origine). */
function readShellInsets(): Insets | null {
  if (Platform.OS !== 'web' || typeof window === 'undefined' || window.parent === window) return null;
  try {
    const party = (window.parent as Window & { PartyEvents?: { frameInsets?: () => Insets } }).PartyEvents;
    return typeof party?.frameInsets === 'function' ? party.frameInsets() : null;
  } catch {
    return null; // Autre origine : on garde les marges du navigateur.
  }
}

/**
 * Dans Party, le cadre va jusqu’au bord haut de l’écran : on applique exactement la marge
 * de l’iPhone (encoche, Dynamic Island) une seule fois, quel que soit le modèle,
 * au lieu de la laisser s’additionner à celle de la page parente.
 */
export function ShellSafeArea({ children }: { children: ReactNode }) {
  const [insets, setInsets] = useState<Insets | null>(readShellInsets);
  useEffect(() => {
    if (!insets) return;
    const refresh = () => setInsets(readShellInsets());
    const onMessage = (event: MessageEvent) => {
      if (event.origin === window.location.origin && event.data?.type === 'party-shell:insets') refresh();
    };
    window.addEventListener('message', onMessage);
    window.addEventListener('resize', refresh);
    return () => {
      window.removeEventListener('message', onMessage);
      window.removeEventListener('resize', refresh);
    };
  }, [insets]);
  // Feuilles et fenêtres (Modal) : rendues hors de cet arbre, elles ne lisent pas ce contexte. Les côtés passent par
  // --shell-left / --shell-right, que la règle [aria-modal] d'app-shell (scripts/postbuild.mjs) réserve à TOUTES :
  // barre d'onglets verticale de l'iPhone Duo (écran extérieur) et colonne de la barre d'état ; 0 sur les autres iPhone.
  useEffect(() => {
    const root = document.documentElement.style;
    root.setProperty('--shell-left', `${insets?.left ?? 0}px`);
    root.setProperty('--shell-right', `${insets?.right ?? 0}px`);
  }, [insets?.left, insets?.right]);
  if (!insets) return <>{children}</>;
  return <SafeAreaInsetsContext.Provider value={insets}>{children}</SafeAreaInsetsContext.Provider>;
}
