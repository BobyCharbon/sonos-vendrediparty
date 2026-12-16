/** « Installer Party » selon l'appareil (campagne 2, 07.11 : sur Android le bouton ouvrait l'App Store d'Apple).
 * iPhone, iPad, ordinateur : l'App Store (ou TestFlight sur le site de test). Android : la page web s'installe sur
 * l'écran d'accueil quand Chrome le propose (beforeinstallprompt), sinon pas de bouton. */

type InstallEvent = Event & { prompt: () => Promise<void>; userChoice?: Promise<{ outcome: string }> };

let deferred: InstallEvent | null = null;

if (typeof window !== 'undefined') {
  // Chrome l'envoie tôt, avant que l'écran de confirmation ne s'affiche : on le garde pour le geste de la personne.
  window.addEventListener('beforeinstallprompt', (e) => {
    e.preventDefault();
    deferred = e as InstallEvent;
  });
}

export function isAndroid(): boolean {
  return typeof navigator !== 'undefined' && /Android/i.test(navigator.userAgent);
}

/** Android : l'installation de la page est-elle possible maintenant ? */
export function canInstallWebApp(): boolean {
  return deferred !== null;
}

/** Ouvre la fenêtre d'installation de Chrome ; false si elle n'est pas disponible ou refusée. */
export async function installWebApp(): Promise<boolean> {
  const event = deferred;
  if (!event) return false;
  deferred = null;  // Chrome ne la propose qu'une fois
  await event.prompt();
  const choice = await event.userChoice?.catch(() => null);
  return choice?.outcome !== 'dismissed';
}

/** App iPhone (vue web) : son User-Agent porte « PartyApp-iOS/x.y », même avant (ou sans) le pont PartyNative. */
export function insideIosApp(): boolean {
  return typeof navigator !== 'undefined' && navigator.userAgent.includes('PartyApp-iOS/');
}

/** Déjà dans Party installée (app iPhone : pont PartyNative ou User-Agent ; app web sur l'écran d'accueil), y compris
 * depuis le cadre de la page Party : rien ne propose d'installer l'app (recette réelle du 10.11.2026, simulateur iPhone). */
export function insideInstalledApp(): boolean {
  if (typeof window === 'undefined') return false;
  if (insideIosApp()) return true;
  const frames: Window[] = [window];
  try { if (window.parent && window.parent !== window) frames.push(window.parent); } catch { /* Autre origine. */ }
  return frames.some((w) => {
    try {
      return !!(w as Window & { PartyNative?: unknown }).PartyNative
        || (w.navigator as Navigator & { standalone?: boolean }).standalone === true
        || w.matchMedia?.('(display-mode: standalone)').matches === true;
    } catch { return false; }
  });
}

/** Fin d'un parcours d'invitation : « Découvrir Party » ouvre l'app ; déjà dans l'app, on y voit ses événements. */
export function discoverLabel(): string {
  return insideInstalledApp() ? 'Voir mes événements' : 'Découvrir Party';
}
