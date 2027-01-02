#!/usr/bin/env python3
"""Markdown -> HTML A4 du guide de revue Apple (bibliothèque standard seule).

Usage : md2html.py <entrée.md> <sortie.html> [--from "## PART B"]
        md2html.py --self-test
Ne garde le document qu'à partir de la première ligne qui commence par le titre de --from : tout ce qui précède
(dont l'encadré « À FAIRE » de l'admin) est ignoré. Titre absent : erreur, jamais le document entier.
"""
import argparse
import html
import re
import sys

TITLE = "Vendredi Party — Guide for App Review"

# Ligatures coupées sur * (un raccourci font: sur un descendant les remettrait) : sinon « fi » devient « ﬁ » dans le PDF.
CSS = """
@page { size: A4; }
* { font-variant-ligatures: none; font-feature-settings: "liga" 0, "clig" 0; }
html { font-family: -apple-system, "Helvetica Neue", Arial, "Apple Color Emoji", sans-serif; font-size: 10.5pt;
       line-height: 1.4; color: #1a1a1a; -webkit-print-color-adjust: exact; print-color-adjust: exact; }
body { margin: 0; overflow-wrap: break-word; }
body > :first-child { margin-top: 0; }
h1, h2, h3, h4, h5, h6 { line-height: 1.25; margin: 1.1em 0 0.35em; break-after: avoid; page-break-after: avoid; }
h1 { font-size: 18pt; }
h2 { font-size: 15pt; }
h3 { font-size: 12.5pt; margin-top: 1.4em; padding-bottom: 2pt; border-bottom: 0.5pt solid #c8c8c8; }
h4 { font-size: 11pt; }
p { margin: 0.4em 0; }
ul, ol { margin: 0.35em 0; padding-left: 1.6em; }
li { margin: 0.12em 0; break-inside: avoid; page-break-inside: avoid; }
li > ul, li > ol { margin: 0.15em 0; }
table { width: 100%; margin: 0.5em 0; border-collapse: collapse; font-size: 9.5pt; }
th, td { padding: 3pt 5pt; border: 0.5pt solid #b5b5b5; text-align: left; vertical-align: top; }
th { background: #eef0f3; }
tr { break-inside: avoid; page-break-inside: avoid; }
code, pre { font-family: "SF Mono", Menlo, monospace; font-size: 0.9em; white-space: pre-wrap; word-break: break-word; }
code { padding: 0 2pt; border-radius: 2pt; background: #f1f1f1; }
pre { padding: 6pt 8pt; border: 0.5pt solid #ddd; background: #f6f6f6; }
pre code { padding: 0; background: none; font-size: 1em; }
blockquote { margin: 0.5em 0; padding: 0.1em 0.8em; border-left: 3pt solid #ccc; color: #333; }
hr { margin: 1em 0; border: 0; border-top: 0.5pt solid #ccc; }
a { color: #0b57d0; text-decoration: none; }
"""

HEADING = re.compile(r"^ {0,3}(#{1,6})[ \t]+(.*?)(?:[ \t]+#+)?[ \t]*$")
HR = re.compile(r"^ {0,3}([-*_])(?: *\1){2,} *$")
QUOTE = re.compile(r"^ {0,3}> ?")
LIST = re.compile(r"^( *)(?:([-*])|(\d{1,9})\.)( +|$)")  # « 3 C'est… » sans point reste une suite de ligne
SEP = re.compile(r"^ *\|? *:?-+:? *(?:\| *:?-+:? *)*\|? *$")
URL = re.compile(r"https?://[^\s<>\"\x00]+")


def esc(s):
    return html.escape(s, quote=False)


def indent(line):
    return len(line) - len(line.lstrip(" "))


def inline(text):
    """Code, liens nus, gras, italique ; le reste échappé."""
    held = []

    def hold(s):
        held.append(s)
        return f"\x00{len(held) - 1}\x00"

    def link(m):
        url, tail = m.group(0), ""
        while url[-1] in ".,;:!?*»”’'\")" and not (url[-1] == ")" and url.count("(") >= url.count(")")):
            url, tail = url[:-1], url[-1] + tail
        return hold(f'<a href="{html.escape(url)}">{esc(url)}</a>') + tail

    text = re.sub(r"(?<!`)(`+)(?!`)(.+?)(?<!`)\1(?!`)", lambda m: hold(f"<code>{esc(m.group(2).strip())}</code>"), text)
    text = esc(URL.sub(link, text))
    text = re.sub(r"\*\*(?=\S)(.+?)(?<=\S)\*\*", r"<strong>\1</strong>", text)
    text = re.sub(r"(?<![\w*])\*(?=[^\s*])(.+?)(?<=[^\s*])\*(?![\w*])", r"<em>\1</em>", text)
    return re.sub("\x00(\\d+)\x00", lambda m: held[int(m.group(1))], text)


def cells(row):
    row = row.strip()
    row = row[1:] if row.startswith("|") else row
    row = row[:-1] if row.endswith("|") else row
    return [c.strip() for c in row.split("|")]  # shortcut: « \| » échappé non géré, à ajouter si un tableau en a besoin


def table(head, rows):
    names = cells(head)
    out = ["<table><thead><tr>", *(f"<th>{inline(c)}</th>" for c in names), "</tr></thead><tbody>"]
    for row in rows:
        out += ["<tr>", *(f"<td>{inline(c)}</td>" for c in (cells(row) + [""] * len(names))[:len(names)]), "</tr>"]
    return "".join(out + ["</tbody></table>"])


def starts_block(line):
    """Ligne qui coupe un paragraphe ; comme CommonMark, une liste numérotée ne coupe que si elle commence à 1."""
    m = LIST.match(line)
    return bool(HEADING.match(line) or HR.match(line) or QUOTE.match(line) or line.lstrip().startswith("```")
                or (m and (m.group(2) or int(m.group(3)) == 1)))


def parse_list(lines, i):
    """Liste qui commence à lines[i] -> (html, ligne suivante).

    Une ligne sans marqueur revenue au retrait du marqueur termine la liste (pas de suite « paresseuse ») :
    après une sous-liste, le texte au retrait du parent reste dans l'élément parent.
    """
    ordered = LIST.match(lines[i]).group(3) is not None
    items, loose, n = [], False, len(lines)
    while True:
        m = LIST.match(lines[i])
        ind, col = len(m.group(1)), m.end() + (0 if m.group(4) else 1)
        body = [lines[i][m.end():]]
        i += 1
        while i < n:
            line = lines[i]
            if not line.strip():
                j = i
                while j < n and not lines[j].strip():
                    j += 1
                if j < n and indent(lines[j]) >= col:  # ligne vide puis suite indentée : même élément
                    body += [""] * (j - i)
                    i, loose = j, True
                    continue
                break
            k = indent(line)
            if k < col and (k <= ind or LIST.match(line)):
                break
            body.append(line[min(k, col):])
            i += 1
        items.append((m.group(3), body))
        j = i
        while j < n and not lines[j].strip():
            j += 1
        nxt = LIST.match(lines[j]) if j < n else None
        if not nxt or (nxt.group(3) is not None) != ordered:
            break
        loose = loose or j > i
        i = j
    start = int(items[0][0]) if ordered else 0
    out = [f'<ol start="{start}">' if ordered else "<ul>"]
    for k, (num, body) in enumerate(items):
        parts = blocks(body)
        if not loose:  # liste serrée : pas de <p> dans les éléments
            parts = [p[3:-4] if p.startswith("<p>") else p for p in parts]
        value = f' value="{int(num)}"' if ordered and int(num) != start + k else ""  # garde le numéro écrit
        out.append(f"<li{value}>{''.join(parts)}</li>")
    out.append("</ol>" if ordered else "</ul>")
    return "".join(out), i


def blocks(lines):
    """Lignes d'un conteneur (document, citation, élément de liste) -> blocs HTML."""
    out, i, n = [], 0, len(lines)
    while i < n:
        line = lines[i]
        if not line.strip():
            i += 1
        elif line.lstrip().startswith("```"):
            j = i + 1
            while j < n and not lines[j].lstrip().startswith("```"):
                j += 1
            out.append("<pre><code>" + esc("\n".join(lines[i + 1:j])) + "</code></pre>")
            i = j + 1
        elif m := HEADING.match(line):
            level = len(m.group(1))
            out.append(f"<h{level}>{inline(m.group(2))}</h{level}>")
            i += 1
        elif HR.match(line):
            out.append("<hr>")
            i += 1
        elif QUOTE.match(line):
            j = i
            while j < n and QUOTE.match(lines[j]):
                j += 1
            out.append("<blockquote>" + "".join(blocks([QUOTE.sub("", l, count=1) for l in lines[i:j]])) + "</blockquote>")
            i = j
        elif "|" in line and i + 1 < n and "|" in lines[i + 1] and SEP.match(lines[i + 1]):
            j = i + 2
            while j < n and "|" in lines[j]:
                j += 1
            out.append(table(line, lines[i + 2:j]))
            i = j
        elif LIST.match(line):
            block, i = parse_list(lines, i)
            out.append(block)
        else:  # paragraphe : lignes fusionnées avant l'inline (un gras peut chevaucher deux lignes)
            # shortcut: un tableau collé au paragraphe (sans ligne vide avant) y est avalé ; tester SEP ici si besoin.
            j = i + 1
            while j < n and lines[j].strip() and not starts_block(lines[j]):
                j += 1
            out.append("<p>" + inline(" ".join(l.strip() for l in lines[i:j])) + "</p>")
            i = j
    return out


def convert(md, start="## PART B"):
    lines = md.expandtabs(4).splitlines()
    first = next((k for k, line in enumerate(lines) if line.startswith(start)), None)
    if first is None:
        raise ValueError(f"titre introuvable : {start!r}")
    # Le PDF est joint seul (sans la partie A) : son titre ne dit pas « PART B » (tour 3 de contrôle, 23.12).
    lines[first] = lines[first].replace("PART B — ", "", 1)
    body = "\n".join(blocks(lines[first:]))
    return (f'<!DOCTYPE html>\n<html lang="en">\n<head>\n<meta charset="utf-8">\n<title>{esc(TITLE)}</title>\n'
            f"<style>{CSS}</style>\n</head>\n<body>\n{body}\n</body>\n</html>\n")


def _self_test():
    sample = "\n".join([
        "Avant le titre (encadré à ignorer)",
        "# Titre <b> & co",
        "Intro **gras sur",
        "deux lignes** et `a<b>` puis *italique* : https://example.com/x?a=1&b=2 ;",
        "",
        "3. Étape trois",
        "   3 C'est la suite, pas une étape.",
        "4. Étape quatre",
        "   - sous-point",
        "     suite du sous-point",
        "   retour au parent",
        "",
        "> citation **forte**",
        "",
        "---",
        "",
        "| A | B |",
        "|---|---|",
        "| **x** | `y` |",
        "",
        "```",
        "<brut> **pas gras**",
        "```",
    ])
    out = convert(sample, "# Titre")
    for want in [
        "<h1>Titre &lt;b&gt; &amp; co</h1>",
        "<p>Intro <strong>gras sur deux lignes</strong> et <code>a&lt;b&gt;</code> puis <em>italique</em> : "
        '<a href="https://example.com/x?a=1&amp;b=2">https://example.com/x?a=1&amp;b=2</a> ;</p>',
        "<ol start=\"3\"><li>Étape trois 3 C'est la suite, pas une étape.</li>",
        "<li>Étape quatre<ul><li>sous-point suite du sous-point</li></ul>retour au parent</li></ol>",
        "<blockquote><p>citation <strong>forte</strong></p></blockquote>",
        "<hr>",
        "<tr><th>A</th><th>B</th></tr>",
        "<tr><td><strong>x</strong></td><td><code>y</code></td></tr>",
        "<pre><code>&lt;brut&gt; **pas gras**</code></pre>",
    ]:
        assert want in out, f"absent du HTML : {want}\n---\n{out}"
    assert out.count("<li") == 3 and "Avant le titre" not in out, out
    try:
        convert(sample, "## PART B")
    except ValueError:
        pass
    else:
        raise AssertionError("titre absent : le document entier ne doit jamais sortir")


def main():
    ap = argparse.ArgumentParser(description="Markdown -> HTML A4 du guide de revue Apple.")
    ap.add_argument("source", nargs="?", help="fichier Markdown (docs/app-store/notes-for-review.md)")
    ap.add_argument("dest", nargs="?", help="fichier HTML à écrire")
    ap.add_argument("--from", dest="start", default="## PART B", help="début de la ligne de titre à partir de laquelle garder")
    ap.add_argument("--self-test", action="store_true", help="lancer l'auto-contrôle")
    args = ap.parse_args()
    if args.self_test:
        _self_test()
        print("md2html : auto-contrôle OK")
        return
    if not (args.source and args.dest):
        ap.error("il faut <entrée.md> et <sortie.html>")
    with open(args.source, encoding="utf-8") as f:
        md = f.read()
    try:
        page = convert(md, args.start)
    except ValueError as e:
        sys.exit(f"md2html : {e}")
    with open(args.dest, "w", encoding="utf-8") as f:
        f.write(page)
    print(f"md2html : {args.dest} écrit")


if __name__ == "__main__":
    main()
