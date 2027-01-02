# Guide PDF de la revue Apple
Produit `docs/app-store/guide-revue-apple.pdf` (pièce jointe d'App Review) depuis la partie B de `docs/app-store/notes-for-review.md`.
- `md2html.py` : Markdown → HTML A4 (bibliothèque standard seule), à partir de la ligne `## PART B` (`--from "<titre>"` pour un autre début ; titre absent = erreur) ; `--self-test` : auto-contrôle.
- `html2pdf.py` : HTML → PDF A4 par Chromium (Playwright), pied « Vendredi Party · Guide for App Review · page/total » ; affiche le nombre de pages.
- `pdf2png.swift` : chaque page en PNG (~1240 px, `page-01.png`…) pour la relire à l'œil.

Régénérer, depuis la racine du dépôt (`.venv` = Python du dépôt, avec Playwright et son Chromium) :
```sh
.venv/bin/python tools/guide/md2html.py docs/app-store/notes-for-review.md /tmp/guide-revue.html
.venv/bin/python tools/guide/html2pdf.py /tmp/guide-revue.html docs/app-store/guide-revue-apple.pdf
swift tools/guide/pdf2png.swift docs/app-store/guide-revue-apple.pdf /tmp/guide-pages
```
Puis ouvrir chaque `/tmp/guide-pages/page-NN.png` : pied « n/total » lisible, tableaux entiers, emoji présents, rien de coupé à droite.
- Piège des ligatures : sans `font-variant-ligatures: none` et `font-feature-settings: "liga" 0, "clig" 0` sur `*` (CSS de md2html.py), Chromium écrit « ﬀ », « ﬃ », « ﬄ » (et « ﬁ » selon la police) dans le texte du PDF (« official » ne se trouve plus par une recherche).
- Piège du pied de page : son gabarit n'hérite d'aucun style ; sans `font-size` explicite (8px dans html2pdf.py), il est invisible.
