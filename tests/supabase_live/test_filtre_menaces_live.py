"""Contrôle Apple du 16.12 (migration 20261216110000) sur la VRAIE base de TEST (jamais la prod) : menaces, incitation au
suicide, propositions sexuelles et vente de drogue refusées par la base EXACTEMENT comme par app/moderation.py (verdict
ligne à ligne, nom et message), phrases de soirée et faux refus du lot 15b acceptés ; private.moderate_text (appelée par
tous les déclencheurs : surnoms, prénoms, groupes, messages, événements) lève « content_refused » ; retour arrière essayé
(les 131 motifs d'avant, même empreinte) puis migration rejouée deux fois (même empreinte), dans une transaction annulée.
Lancement : SUPABASE_LIVE_TESTS=1 python -m pytest tests/supabase_live/test_filtre_menaces_live.py -q"""
import json
import pathlib
import re

from app import moderation
from tests.supabase_live.test_member_admin_live import pytestmark  # noqa: F401
from tests.supabase_live.test_rsvp_digest_live import sql
from tests.test_moderation_faux_refus import ACCEPTED, NAMES, REFUSED
from tests.test_moderation_menaces import ORDINARY, PROPOSITIONS, THREATS
from tests.test_store_jeux_tour8 import FINE, HATE, SUICIDE

ROOT = pathlib.Path(__file__).parents[2]
MIGRATION = (ROOT / 'supabase/migrations/20261216110000_filtre_menaces.sql').read_text()
ROLLBACK = re.sub(r'(?m)^(begin|commit);$', '',
                  (ROOT / 'supabase/prod/2026-12-16-filtre-menaces-rollback.sql').read_text())
PRINT = "(select count(*) || ':' || md5(string_agg(category || '|' || pattern || '|' || phrase::text, E'\\n' " \
        "order by category, pattern)) from private.moderation_patterns)"
BEFORE = '131:30cbd2f5f0bb31a245c9091f65fa5ae7'  # 20261127160000 : TEST le 16.12 = prod après le fichier 15


def array(texts) -> str:
    return "array[" + ",".join("'" + t.replace("'", "''") + "'" for t in texts) + "]::text[]"


def test_the_base_gives_exactly_the_python_verdicts():
    corpus = THREATS + PROPOSITIONS + ORDINARY + ACCEPTED + NAMES + REFUSED + FINE + HATE + SUICIDE
    rows = sql(f"select t, k, private.moderation_verdict(t, k) v from unnest({array(corpus)}) t, "
               f"unnest(array['name', 'message']) k")
    assert len(rows) == len(corpus) * 2
    for row in rows:
        v = row["v"] if isinstance(row["v"], dict) else json.loads(row["v"])
        py = moderation.check(row["t"], row["k"])
        assert (v["ok"], v.get("category"), v.get("text", row["t"]) if v["ok"] else None) == \
            (py.ok, py.category, py.text if py.ok else None), (row["t"], row["k"], v, py)
    refused = {r["t"] for r in rows if not (r["v"] if isinstance(r["v"], dict) else json.loads(r["v"]))["ok"]}
    assert set(THREATS + PROPOSITIONS) <= refused and not refused & set(ORDINARY + ACCEPTED + FINE)


def test_moderate_text_refuses_for_every_trigger_then_rollback_and_replay():
    rows = sql(f"""
begin;
create temp table _r (k text, v text) on commit drop;
insert into _r select 'state', {PRINT};
do $t$ declare t text; k text; begin
  foreach t in array array['Tue-toi', 'Kys', 'Plan cul', 'Ecsta dispo', 'Je vais te tuer', 'Léa'] loop
    foreach k in array array['name', 'message'] loop
      begin
        perform private.moderate_text(t, k);
        insert into _r values (k || ':' || t, 'ok');
      exception when others then insert into _r values (k || ':' || t, sqlerrm);
      end;
    end loop;
  end loop;
end $t$;
{ROLLBACK}
insert into _r select 'after_rollback', {PRINT};
insert into _r select 'kys_after_rollback', (private.moderation_verdict('kys', 'name') ->> 'ok');
{MIGRATION}
{MIGRATION}
insert into _r select 'replayed', {PRINT};
select * from _r;
rollback;
""")
    got = {r["k"]: r["v"] for r in rows}
    assert got["state"].startswith(f"{len(moderation.patterns())}:"), got
    for kind in ('name', 'message'):
        for bad in ('Tue-toi', 'Kys', 'Plan cul', 'Ecsta dispo', 'Je vais te tuer'):
            assert got[f'{kind}:{bad}'].startswith('content_refused'), (kind, bad, got)
        assert got[f'{kind}:Léa'] == 'ok', got
    assert got["after_rollback"] == BEFORE and got["kys_after_rollback"] == "true", got
    assert got["replayed"] == got["state"], got
