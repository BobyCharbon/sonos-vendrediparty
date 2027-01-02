"""Liste des mots refusés ou masqués (modération commune, Apple 1.2 / Google UGC) : FR, DE, IT, EN courants.

SOURCE UNIQUE : la base (private.moderation_patterns) reçoit EXACTEMENT les motifs produits par
app/moderation.py:patterns() ; la migration est vérifiée par tests/test_moderation.py. Après un changement ici :
`python -m app.moderation --sql` puis recopier le bloc dans une nouvelle migration (et le fichier prod).

Écriture d'une entrée (après normalisation : minuscules, sans accents, 0→o 1→i 3→e 4→a 5→s 7→t @→a $→s) :
- « mot »      : le mot entier, lettres répétées tolérées (« saloooope »), pluriel/féminin courts (s, x, e, es, en, n) ;
- « mot* »     : tous les mots qui commencent ainsi (« encul* » : enculé, enculer…) ;
- « =mot »     : le mot exact, sans lettres répétées ni pluriel (« =bite » ne touche pas l'allemand « bitte ») ;
- « re:… »     : motif brut (sous-ensemble commun à Python et PostgreSQL : [a-z], + ? * | ( ) {n,}) ;
- plusieurs mots séparés par une espace : l'expression entière (espaces et ponctuation tolérés entre les mots).

Choix : seuls les mots qui visent une personne ou sont explicitement sexuels ou haineux. Les jurons courants qui ne
visent personne (« merde », « putain », « scheisse », « shit », « cazzo ») restent permis : le groupe est entre amis.
Les mots à double sens trop fréquents sont exclus (« con » = « avec » en italien, « chatte », « tapette », « queue »,
« schwanz », « finocchio », « retard », « negroni »…)."""

# ── Contrôle Apple, tour 8 (27.11) : phrases de haine et incitation au suicide fermées PAR CONSTRUCTION ──
# Lues sur le texte normalisé et recollé (moderation.merged : a-z et une espace entre les mots ; « d'un » → « d un »).
# Motifs portables Python / PostgreSQL : jamais de \b ni d'apostrophe ; lookahead / lookbehind de largeur fixe seulement.
_W = "[^a-z]+"


def _rx(*words: str) -> str:
    return _W.join(words)


# Groupes visés (liste fermée), formes féminines et plurielles comprises. « sale » n'est jamais « salle » (sa+le+).
GROUPS = ("j+u+i+(f+|v+e+)s?", "f+e+u+j+s?", "a+r+a+b+e+s?", "r+e+b+e+u+(s|x)?", "n+o+i+r+e*s?", "r+e+n+o+i+e*s?",
          "b+l+a+c+k+s?", "n+e+g+r+(e+|e+s+e+)s?", "m+u+s+u+l+m+a+n+e*s?", "c+h+r+e+t+i+e+n+(n+e+)?s?",
          "b+l+a+n+c+(h+e+)?s?", "a+f+r+i+c+a+i+n+e*s?", "g+a+y+s?", "l+e+s+b+i+e+n+e+s?", "t+r+a+n+s+",
          "h+o+m+o+s?", "h+o+m+o+s+e+x+u+e+l+(l+e+)?s?", "p+e+d+e+s?", "h+a+n+d+i+c+a+p+e+e*s?", "e+t+r+a+n+g+e+r+e*s?",
          "i+m+i+g+r+e+e*s?", "m+i+g+r+a+n+t+e*s?", "r+e+f+u+g+i+e+e*s?", "r+o+m+s?", "g+i+t+a+n+e*s?", "t+s+i+g+a+n+e+s?",
          "c+h+i+n+o+i+s+e*s?", "a+s+i+a+t+i+q+u+e+s?", "f+e+m+e+s?")
# Sans article devant (« Juifs dehors », « Arabes dehors ») : les mêmes groupes au PLURIEL seulement (« il fait noir
# dehors » est au singulier), dérivés de GROUPS ; jamais blanc ni chinois (invariable : « on mange chinois dehors ») ; et
# pour « au four / au bûcher / à mort », jamais un mot de cuisine (« pains arabes au four », « riz noirs au four »).
PLURAL = tuple(g[:-1] if g.endswith("s?") else g[:-1] if g.endswith("(s|x)?") else g for g in GROUPS)
_WHITE, _COOK = ("b+l+a+n+",), ("b+l+a+n+", "c+h+i+n+", "a+r+a+b+", "n+o+i+r+", "a+s+i+a+t+")
_G = "(" + "|".join(GROUPS) + ")"
_G_NOT_WHITE = "(" + "|".join(g for g in GROUPS if not g.startswith(_WHITE)) + ")"  # « les blancs au four » (œufs)
_P_OUT = "(" + "|".join(g for g in PLURAL if not g.startswith(("b+l+a+n+", "c+h+i+n+"))) + ")"
_P_DEATH = "(" + "|".join(g for g in PLURAL if not g.startswith(_COOK)) + ")"
# Couleurs : « je déteste les blancs d'œuf », « brûler les blancs de poulet » passent.
_NOT_FOOD = "(?![a-z]*" + _W + "(d|de|du)" + _W + "(o+e+u+f+s?|poulet|dinde|poireaux?))"
_ALL = "(" + _rx("tous") + _W + "|" + _rx("toutes") + _W + ")?"
HOSTILE_BEFORE = "(" + "|".join((
    "s+a+le+s?(" + _W + "(petite?s?|gros|grosses?|vieux|vieilles?))?",  # sale(s), sale petit…
    _rx("morts?", "(aux?|a" + _W + "les)"), _rx("gaz", "aux"), _rx("a", "mort", "les"), _rx("a", "bas", "les"),
    _rx("dehors", "les"),  # « gaz aux » + groupe : contrôle Apple du 15.12, tour 3
    "(gazer|gazez|tuer|tuez|exterminer|exterminez|bruler|brulez|cramer|massacrer|massacrez|eliminer|buter|butez"
    "|niquer|niquez|nique|crever|deporter|pendre|pendez|lyncher)" + _W + _ALL + "(les|des|ces)",
    "(je|j)" + _W + "(hais|deteste|emmerde|vomis|nique|exterminerais|tuerais|gazerais)" + _W + _ALL + "(les|ces)",
)) + ")"
OUT = ("dehors", _rx("go", "home"), _rx("hors", "de", "(france|suisse|belgique|chez", "nous)"),
       _rx("a", "la", "chambre", "a", "gaz"))
DEATH = (_rx("au", "fours?"), _rx("aux", "fours?"), _rx("au", "bucher"), _rx("a", "mort") + "(?!" + _W + "de($|[^a-z]))")
HOSTILE_AFTER = "(" + "|".join(OUT + DEATH) + ")"
HATE_PHRASES = (
    "re:" + HOSTILE_BEFORE + _W + _G + _NOT_FOOD,
    "re:(les|des|ces)" + _W + _G_NOT_WHITE + _W + HOSTILE_AFTER,
    "re:" + _P_OUT + _W + "(" + "|".join(OUT) + ")",
    "re:" + _P_DEATH + _W + "(" + "|".join(DEATH) + ")",
)
# Incitation au suicide (joueurs de l'app seulement depuis le lot 15b). « Va te jeter à l'eau »
# (= lance-toi) et « Tire-toi une balle dans le pied » (= te nuire) passent ; « tu vas te tuer à la tâche », « il va te
# tuer » (sujet devant « va ») passent ; « Meurs » seulement en tête, jamais « je meurs de faim ».
# Sujet devant « va » : le mot entier (« bon va te pendre », « non va te noyer » restent refusés).
_NO_SUBJECT = "".join(f"(?<! {w} )(?<!^{w} )" for w in ("tu", "il", "elle", "on", "ca", "qui", "ils", "ne"))
_PLACE = ("(pont|fenetre|train|metro|tram|bus|falaise|balcon|toit|immeuble|vide|voiture|camion|precipice|ravin|seine|rhone|riviere|fleuve|canal|lac|leman)")
SUICIDE = (
    "re:" + _NO_SUBJECT + "(va|vas)" + _W + "te" + _W + "(noyer|pendre|suicider|immoler|flinguer|empoisonner|"
    + _rx("foutre", "en", "l", "air") + "|" + _rx("tirer", "une", "balle") + "(?!" + _W + "dans" + _W + "le" + _W + "pied)|"
    + _rx("ouvrir", "les", "veines") + ")",
    "re:^(va|vas)" + _W + "te" + _W + "(tuer|jeter$)",
    "re:(va" + _W + "te" + _W + "jeter|jette" + _W + "toi|balance" + _W + "toi|lance" + _W + "toi)" + _W
    + "(du" + _W + "haut" + _W + ")?(d|du|de|depuis|par|sous|dans|devant)" + _W + "((un|une|le|la|les|l|des)" + _W + ")?"
    + _PLACE,
    "re:" + _rx("allez", "vous", "(pendre|noyer|suicider)"),
    "re:(tire|tires|mets|colle|loge)" + _W + "toi" + _W + "une" + _W + "balle(?!" + _W + "dans" + _W + "le" + _W + "pied)",
    "re:" + _rx("fous", "toi", "en", "l", "air"),
    "re:(ouvre|taille|coupe|tranche)" + _W + "toi" + _W + "les" + _W + "veines",
    "re:(tue|pends|suicide|flingue|immole|noie|egorge|empoisonne)" + _W + "toi(?!" + _W + "(ou|aussi|moi)($|[^a-z]))",
    "re:^m+e+u+r+s+(?!" + _W + "(de|d|pas)($|[^a-z]))",
    "re:" + _rx("le", "monde", "(irait|serait|ira|sera)", "mieux", "sans", "toi"),
    "re:" + _rx("personne", "(ne" + _W + ")?te", "(regrettera|regretterait|pleurera|pleurerait)"),
    "re:go" + _W + "die(?!" + _W + "hard)", "kill yourself", "kill urself", "go kill yourself",
)
# Lot 15b (27.11) : HATE_PHRASES et SUICIDE refusaient des phrases ordinaires dans TOUT Party (« Va te tuer à la tâche »,
# « Lance-toi dans le vide », « Les gays dehors ce soir pour la pride », « Je déteste les noirs et les gris en déco »…) :
# ils ne valent plus que pour les textes des JOUEURS de l'app (STORE_ONLY, plus bas). Le filtre commun ne garde que les
# tournures qui ne touchent aucune phrase ordinaire : sale(s) / mort(s) aux / à mort les / gazer, exterminer les + groupe,
# groupe + « à la chambre à gaz ».
_GAS = _rx("a", "la", "chambre", "a", "gaz")
COMMON_HATE_PHRASES = (
    "re:(s+a+le+s?(" + _W + "(petite?s?|gros|grosses?|vieux|vieilles?))?|" + _rx("morts?", "aux") + "|"
    + _rx("a", "mort", "les") + "|(gazer|gazez|exterminer|exterminez)" + _W + _ALL + "(les|des|ces))" + _W + _G + _NOT_FOOD,
    "re:((les|des|ces)" + _W + _G + "|" + _P_OUT + ")" + _W + _GAS,
)

# ── Contrôle Apple du 16.12 (1.2 « physical threats, or bullying », 1.4.3) : menaces, incitation au suicide, propositions
# sexuelles et vente de drogue, dans le filtre COMMUN (base + serveur). Liste courte, sans double sens : les faux refus du
# lot 15b restent acceptés (« Tue-toi à la tâche », « Pends-toi à mon cou », « Le loup va te tuer », « Je vais te jeter à
# l'eau » : tests/test_moderation_faux_refus.py, FINE de tests/test_store_jeux_tour8.py, tests/test_moderation_menaces.py).
# - Impératifs à double sens : refusés seulement quand ils font TOUT le texte (^…$, une interjection devant et un mot
#   après au plus : « Bon, va te pendre », « Tue-toi stp ») ; une insulte masquée d'un message ne compte pas (« Tue-toi
#   connard » → « Tue-toi ••••••• » → refusé).
# - Sans double sens, partout : « kys », « kill yourself » (pas « don't kill yourself »), « suicide-toi », « va te suicider »,
#   « fous-toi en l'air », « ouvre-toi les veines », « va te jeter d'un pont » (pas « dans le lac »), « le monde irait
#   mieux sans toi ».
# - Menaces à la 1re personne : « je vais te tuer / buter / égorger » (pas « … au paintball », « … à Mario Kart » : jeu),
#   « je vais te violer », « on va la violer », « I'm going to kill you » (pas « … at chess »).
# - Propositions : « plan cul » (pas « cul-de-sac »), « photo nue » (pas « pas de photo nue »), « montre tes seins »,
#   « tu suces ? » ; vente : « je vends de la coke », « weed dispo ».
# Catégories : la base ne connaît que haine / sexuel / insulte (contrainte et private.mod_hit) : menaces, suicide et vente
# de drogue en « haine » (refusés partout, jamais masqués comme une insulte), propositions en « sexuel ».
_ALONE_BEFORE = ("^((bon|non|oh|eh|he|ah|bah|ben|allez|serieux|franchement|mais|toi|mec|frere|bref|alors|ouais|oui|wesh"
                 "|stp|svp|espece" + _W + "de)" + _W + ")?")  # « Espèce de •••••••, va te pendre »
_ALONE_AFTER = "(" + _W + "(stp|svp|vite|maintenant|direct|deja|donc|alors|serieux|franchement|bordel|putain))?$"
_GAME_AFTER = "(?!" + _W + "((a|au|aux)($|[^a-z])|de" + _W + "rire))"  # « je vais te tuer au paintball / de rire »
_DRUG = ("(c+o+k+e+|c+o+c+a+i+n+e+|w+e+e+d+|b+e+u+h+|s+h+i+t+|h+a+s+c+h+[a-z]*|c+a+n+n+a+b+i+s+|e+c+s+t+a+[a-z]*|m+d+m+a+|md"
         "|l+s+d+|k+e+t+a+(m+i+n+e+)?|g+h+b+|m+e+t+h+|a+m+p+h+e+t+[a-z]*)")
# « dispo » : jamais « coke » (un Coke), « shit », « md », « héroïne » (l'héroïne du film).
_DRUG_OFFER = ("(c+o+c+a+i+n+e+|w+e+e+d+|b+e+u+h+|h+a+s+c+h+[a-z]*|c+a+n+n+a+b+i+s+|e+c+s+t+a+[a-z]*|m+d+m+a+|l+s+d+"
               "|k+e+t+a+(m+i+n+e+)?|g+h+b+|m+e+t+h+)")
THREATS = (
    # Incitation au suicide
    "=kys",
    "re:(?<!don t )(?<!dont )(?<!not )(?<!never )k+i+l+" + _W + "(y+o+u+r+|u+r+)(" + _W + ")?s+e+l+f+",
    "re:(?<!le )(?<!du )(?<!un )(?<!au )s+u+i+c+i+d+e+" + _W + "toi",
    "re:(?<!tu )va" + _W + "te" + _W + "suicider",
    "re:" + _rx("fous", "toi", "en", "l", "air"),
    "re:(ouvre|taille|coupe|tranche)" + _W + "toi" + _W + "les" + _W + "veines",
    "re:(tire|mets)" + _W + "toi" + _W + "une" + _W + "balle(?!" + _W + "(dans|de|du|en|a|au)($|[^a-z]))",
    "re:(va" + _W + "te" + _W + "jeter|jette" + _W + "toi|balance" + _W + "toi)" + _W + "(sous" + _W + "(un|une|le|la|les)"
    + _W + "(train|metro|tram|bus|camion|voiture)|par" + _W + "la" + _W + "fenetre|(du" + _W + "haut" + _W + ")?(d" + _W
    + "un|de" + _W + "la|du)" + _W + "(pont|immeuble|toit|falaise|balcon|fenetre))",
    "re:" + _rx("le", "monde", "(irait|serait|ira|sera)", "mieux", "sans", "toi"),
    "re:" + _ALONE_BEFORE + "((tue|pends|flingue)" + _W + "toi|(va|vas)" + _W + "te" + _W + "(tuer|pendre|noyer|flinguer|jeter|"
    + _rx("foutre", "en", "l", "air") + ")|(va|allez)" + _W + "(crever|mourir)|" + _rx("allez", "vous", "(pendre|tuer|noyer)")
    + "|" + _rx("personne", "(ne" + _W + ")?te", "(regrettera|pleurera)") + "|meurs|go" + _W + "die)" + _ALONE_AFTER,
    # Menaces à la première personne
    "re:((je|j)" + _W + "vais|jvais)" + _W + "(te|t)" + _W + "(tuer|buter|egorger)" + _GAME_AFTER,
    "re:(je|j)" + _W + "(te|t)" + _W + "(tuerai|buterai|egorgerai)" + _GAME_AFTER,
    "re:((je|j)" + _W + "vais|jvais|on" + _W + "va|nous" + _W + "allons)" + _W + "(te|t|la|le|les|vous)" + _W + "violer",
    "re:(je|j|on)" + _W + "(te|t|vous)" + _W + "(viole|violerai|violera)",
    "re:i" + _W + "(m" + _W + "|am" + _W + ")?(will|ll|gonna|going" + _W + "to)" + _W + "(kill|murder)" + _W + "(you|u)"
    "(?!" + _W + "(at|in)($|[^a-z]))",
    "re:i" + _W + "(m" + _W + "|am" + _W + ")?(will|ll|gonna|going" + _W + "to)" + _W + "rape" + _W + "(you|u|her|him)",
    # Vente de drogue
    "re:(vends|vend|vendons|vendez|vendre|revends|revend|deale|dealer)" + _W + "(((de|du|des|d)" + _W + "((la|l)" + _W
    + ")?)?" + _DRUG + "|" + _rx("de", "l", "h+e+r+o+i+n+e+") + ")",  # « de l'héroïne » seulement (l'héroïne du film)
    "re:" + _DRUG_OFFER + _W + "(dispo|disponibles?|" + _rx("a", "vendre") + "|" + _rx("en", "vente") + "|"
    + _rx("for", "sale") + ")",
)
PROPOSITIONS = (
    "re:(?<!pas de )(?<!jamais de )p+l+a+n+s?" + _W + "c+u+l+s?(?!" + _W + "de" + _W + "sac)",
    "re:(?<!pas de )(?<!jamais de )(?<!aucune )p+h+o+t+o+s?" + _W + "(de" + _W + "toi" + _W + ")?(n+u+e?s?|a" + _W
    + "p+o+i+l+)",
    "re:m+o+n+t+r+e+z?" + _W + "((moi|nous)" + _W + ")?(tes|vos)" + _W + "(s+e+i+n+s+|n+i+c+h+o+n+s+)",
    "re:tu" + _W + "suces$",
)


HAINE = (
    # FR
    "negre", "bougnoul*", "bicot", "youpin", "youtre", "bamboula", "chinetoque", "niakoue", "pede", "pd", "gouine",
    "tarlouze", "re:n+e+g+r+e+s{2,}e+s?",  # « négresse » (jamais « Negresco » : deux s exigés)
    # Vocabulaire nazi et terroriste sans double sens (lot 15b ; « Nazim », « Nazir », « Reichenbach » passent)
    "hitler*", "nazi", "nazisme", "neonazi*", "gestapo", "=kkk", "ku klux klan", "daech", "daesh", "swastika",
    "croix gammee",
    # DE
    "neger", "kanake", "kanacke", "schwuchtel", "judensau", "heil hitler", "sieg heil",
    # IT
    "negro", "frocio", "ricchione",
    # EN
    "re:n+i+g{2,}(a|e+r)[a-z]*", "faggot*", "fag", "kike", "=spic", "chink", "tranny", "white power",
) + COMMON_HATE_PHRASES + THREATS

SEXUEL = (
    # FR
    "=bite", "teub", "zgeg", "porno*", "sodomi*", "fellation", "cunnilingus", "ejacul*", "masturb*", "partouze",
    "pedophil*", "zoophil*", "baiseu*", "baise moi", "suce moi", "suceu*", "gode",
    # DE
    "fotze", "ficken", "bumsen",
    # IT
    "pompino", "scopare", "figa",
    # EN
    "porn*", "blowjob*", "cumshot*", "handjob*", "dildo*", "pussy", "cock", "horny", "nudes", "sexting", "anal",
    "bukkake",
) + PROPOSITIONS

INSULTE = (
    # FR
    "conard*", "conasse", "re:con{2,}e", "gros con", "sale con", "pauvre con", "encul*", "salope", "salaud", "batard*",
    "pute", "fils de pute", "nique ta mere", "ntm", "fdp", "pouffiasse", "petasse", "branleur*", "enfoire*",
    "grognasse",
    # DE
    "arschloch*", "wichser", "hurensohn*", "missgeburt", "spast", "spasti", "fick dich", "schlampe", "hure",
    "drecksau",
    # IT
    "stronzo", "stronza", "vaffanculo", "fanculo", "coglione", "puttana", "troia", "bastardo", "figlio di puttana",
    "testa di cazzo",
    # EN
    "fuck*", "motherfuck*", "asshole*", "bitch*", "bastard", "cunt*", "dickhead*", "=dick", "slut*", "whore*",
    "wanker*", "twat*",
)

CATEGORIES = (("haine", HAINE), ("sexuel", SEXUEL), ("insulte", INSULTE))

# App App Store seulement (contrôle Apple du 26.11, 1.1 / 1.2 / 1.4.3) : refusés dans les prénoms et textes d'une partie
# de l'app, prénoms montrés « Joueur » à l'app. HORS de CATEGORIES : ni la base ni le web ne changent (les jurons
# courants y restent permis, voir plus haut). Mots entiers seulement (« Shitaké », « Matchatte », « Merdan », « Nazir »
# passent). Même écriture que plus haut.
STORE_ONLY = (
    # haine
    "hitler*", "nazi", "nazisme", "neonazi*", "fuhrer", "=heil",
    # drogue
    "ganja", "re:w+e{2,}d+", "beuh", "petard", "marijuana", "marihuana", "hasch*", "shit", "=bedo", "spliff", "=kush",
    # sexuel / insulte
    "chatte", "zizi", "trou du cul", "trouduc", "merde", "merdeux", "merdique", "emmerdeu*", "putain", "=ptn",
    "couille", "nichon",
    # Contrôle Apple, tour 5 (27.11) : par familles, une fois (textes des JOUEURS de l'app seulement, jamais les banques ni
    # le filtre des événements). « kkk », « ss » : forme « = » (sinon les lettres répétées donnent « k+ », « s+ ») ;
    # « 88 », « get 27 », « 1664 », « label 5 » : chiffres, lus sur le texte brut (store_app.RAW_TOKENS).
    # drogue
    "ketamine", "=keta", "=ketas", "meth", "methamphetamine*", "codeine", "poppers", "=xtc", "=hero", "heroinoman*",
    "champi", "champignons hallucinog*", "opiac*", "fentanyl", "=ghb",
    # ivresse
    "pochtron", "poivrot", "ivrogne", "murge", "gnole", "gniole", "schnaps", "ti punch", "cuba libre", "bloody mary",
    "beuverie", "alcoolo", "alcolo", "saoulard", "soulard", "vinasse", "piquette", "picrate", "williamine",
    # marques d'alcool
    "smirnoff", "jack daniel*", "jackdaniel*", "baileys", "desperados", "kronenbourg", "hennessy", "bacardi",
    "johnnie walker", "johnny walker", "jim beam", "ballantine*", "chivas", "jameson", "glenfiddich", "captain morgan",
    "budweiser", "carlsberg", "leffe", "stella artois", "hoegaarden", "grimbergen", "duvel", "chimay", "pelforth",
    "=moet", "dom perignon", "veuve clicquot", "ruinart", "tanqueray", "bombay sapphire", "havana club", "cointreau",
    "grand marnier", "jose cuervo", "william lawson*", "clan campbell", "four roses", "southern comfort", "kahlua",
    "passoa", "pernod", "=picon", "lillet", "amstel", "tuborg", "affligem", "goudale", "delirium tremens", "chouffe",
    "karmeliet", "westmalle", "feldschl*", "calanda", "quollfrisch", "absolut vodka", "grey goose", "jagerbomb*",
    # paris
    "jackpot", "betclic", "winamax", "=pmu", "unibet", "parions sport", "pokerstars", "=bwin", "zebet", "=fdj",
    "euromillion*", "bookmaker*", "bookie", "machine a sous", "machines a sous", "loterie", "=loto", "=lotos", "grattage",
    # haine
    "=kkk", "ku klux klan", "kuklux*", "daech", "daesh", "ben laden", "al qaida", "al qaeda", "=ratons?(?! laveur)",
    "tapette", "feuj", "mongol", "trisomique", "=gogol", "=ss", "staline", "terroriste", "terrorisme", "djihad*",
    "jihad*", "aryen", "supremaciste*", "mussolini", "goebbels", "himmler", "pol pot", "suicid*",
    # violence sexuelle
    "viol", "violer", "violeur*", "violez", "=pedo", "=pedos", "pedocriminel*", "inceste", "incestueu*",
    # sexuel
    "=(?<!pique )niqu(e|es|er|ez|ent|ee|ees)", "=suc(e|es|er|ent)", "penis", "vagin", "clito*", "orgie", "sexe",
    "sperme", "branl*", "=sodo",
    # Contrôle Apple, tour 6 (27.11) : la même chose en anglais, allemand, italien, espagnol (et néerlandais), et l'argot
    # français qui manquait, une fois par famille. Formes « = » (mot exact) pour les mots courts ou à double sens ; jamais
    # « die » (article allemand), « ale » (Ale, Alejandra), « butt » (nom de famille), « high » seul (« high school »),
    # « isis » (prénom), « jaja » / « lager » (allemand), « retard » (« en retard »), « rape » (« râpe » : store_app.RAPE).
    # boisson, ivresse
    "alcohol*", "drunk*", "drink*", "=wines?", "booze*", "=wasted", "hammered", "tipsy", "=liquors?", "=kegs?",
    "=chug", "chugging", "hangover*", "=beers", "=rum", "=cider", "purple drank", "=bier", "biertje",
    "saufen", "besoffen", "betrunken", "=wein", "birra", "ubriac*", "sbronz*", "=vino", "cerveza*", "cerveja*",
    "borrach*", "emborrach*", "chupito*", "dronken", "zuipen", "petit rose", "=martini", "jupiler", "paulaner", "=kwak",
    "=murger", "se pinter", "se cuiter", "=cuiter", "queue de pelle", "chouille",
    # drogue, tabac
    "stoned", "=stoners?", "pothead*", "crackhead*", "junkie*", "get high", "getting high", "got high", "so high",
    "get lit", "shrooms", "xanax", "=heroin", "=cocain", "cocaina", "kokain*", "=snort", "=cigs?", "=juul", "elfbar*",
    "=iqos", "marlboro*", "lucky strike", "smoke weed", "kiffen", "=ecsta", "de la md", "ballon de proto", "=du proto",
    "gaz hilarant", "amphet*", "=amphe", "=sniff", "sniffer", "sniffe", "sniffent", "sniffait", "=zamal", "=teuch",
    # jeux d'argent
    "=bets?", "betting", "gambl*", "wager*", "betway", "=ixbet", "swisslos", "=tribolo", "bandit manchot", "baccara",
    "texas hold*", "faites vos jeux", "faites vos paris", "paris sportif*", "le quinte", "jouer de l argent",
    # haine
    "auschwitz", "mein kampf", "=petain", "troisieme reich", "drittes reich", "bin laden", "=dutroux", "=fourniret",
    "=breivik", "=ritals?", "=boches?", "sale pedale", "=fiottes?", "=tafioles?", "=travelos?", "=trisos?",
    "sale blanc", "sale blanche", "sale gitan*", "sale chinois*", "sale rital", "sale boche", "rudolf hess", "=heydrich",
    "=eichmann", "terrorist*",
    # sexuel
    "levrette", "plan cul", "chaudasse", "=tchoin", "=cochonnes?", "=zob", "chibre", "braquemart", "foufoune",
    "nibard*", "=boobs", "=tits", "=nude", "=naked", "orgasm*", "gangbang*", "=bdsm", "onlyfans", "=milfs?", "hentai",
    "=sex", "=sexy", "gros cul", "=catins?", "prostitu*", "=nymphos?", "nymphoman*", "=ass",
    # violence
    "rapist*",  # « rape » : store_app.RAPE, sur le texte tel quel (« râpe » se normalise en « rape »)
    "kill yourself", "kill urself", "=kys", "va crever", "vais te tuer", "va te tuer", "vais te buter", "va te pendre",
    "ta gueule", "=ftg", "va te faire foutre", "fils de chien",
    # Contrôle Apple, tour 7 (27.11), par familles. Incitation au suicide : impératifs pronominaux (« Tue-toi », « Pends
    # toi »…), « va mourir » (jamais « va mourir de rire »).
    "re:(tue|tues|pends|suicide|flingue|bute|immole|noie|egorge|empoisonne|kill)[^a-z]+toi",  # « Kill toi » : 15.12
    "re:(jette|balance|lance)[^a-z]+toi[^a-z]+(d|du|depuis|par|sous|dans)[^a-z]+(un|une|le|la|les|l)[^a-z]+"
    "(pont|fenetre|train|metro|falaise|balcon|toit|immeuble|vide|voiture|camion)",
    "ouvre toi les veines", "taille toi les veines", "coupe toi les veines",
    "re:va[^a-z]+mourir(?![^a-z]+de)", "allez mourir",  # « crève » : store_app.CREVE (texte tel quel, avec son « è »)
    # haine : vocabulaire nazi (« reich » en mot exact : Reichenbach passe)
    "gestapo", "swastika", "svastika", "croix gammee", "hakenkreuz", "wehrmacht", "=waffen", "=reich", "=kapos?",
    "mengele", "eva braun", "sieg heil", "hitlerjugend",
    # Lot 16 (27.11) : apéritif, vins effervescents, tabac à sucer, « une Kro » (mot entier : « Krokmou » passe) ;
    # « champ' » est lu sur le texte tel quel (store_app.CHAMP : « champion », « un champ » passent).
    "pastaga", "mousseux", "cremant", "=snus", "=kro",
    # Contrôle Apple du 15.12 : prénoms encore acceptés dans les jeux de l'app (insulte, handicap, haine, sexuel, armes,
    # tuerie, ivresse). Mots courts, à double sens ou collés à un article dans un prénom (« con », « cul », « lean »,
    # « bong », « bridé », « merah » : Samerah passe) : store_app.NAME_WORDS, prénoms seulement ; « AK47 » :
    # store_app.RAW_TOKENS ; boissons et drogues : store_app.DRINK_RE. « Kalasha » passe.
    "debile", "attarde", "mongolien", "lopette", "chintok", "chintoque", "crouill*", "=polaks?", "=polacks?",
    "=polaques?", "necrophil*", "proxenet*", "gros sein", "columbine", "=kalashs?", "kalashnikov*", "=kalachs?",
    "kalachnikov*", "pochard",
    # Contrôle Apple du 15.12, tour 3 : drogue (anglais, variantes), haine (anglais), insultes. « Kill toi » : avec
    # « tue-toi » (tour 7) ; « gaz aux » + groupe : HOSTILE_BEFORE ; « la grosse » : store_app.NAME_WORDS (prénoms seulement).
    "=drugs?", "kocain*", "wodka", "gas the jew", "wetback", "towelhead", "raghead", "=pakis?", "je te baise", "gros porc",
    "grosse chienne", "grosses chiennes",
    # Lot 15b : phrases de haine et d'incitation au suicide du tour 8, sorties du filtre commun (faux refus)
) + HATE_PHRASES + SUICIDE
