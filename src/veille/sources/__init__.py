"""Sources d'offres hors JobSpy (Indeed et LinkedIn : collecte_jobspy.py).

Une source = un fichier de ce dossier, avec une fonction `fetch_<source>(ctx)`
qui renvoie une liste d'offres au format standard (title, recruiter, location,
is_remote, job_type, min_amount, max_amount, currency, date_posted, description,
job_url, site, recherche ; voir `record` dans _commun.py).

Chaque source ne connaît pas le reste du programme : la collecte lui passe un
objet `ctx` qui fournit
  - ctx.since(source) -> datetime UTC : date du dernier succès de la source
    (moins la marge de chevauchement) ;
  - ctx.ok(source, n) / ctx.error(source, note, fatal=False) : bilan par source ;
  - ctx.terms_fr / ctx.terms_en : mots-clés de recherche (listes de str) ;
  - ctx.searches : la liste complète des recherches (dictionnaires term / ft) ;
  - ctx.max_desc : longueur maximale des descriptions.

Nom des fichiers : celui de la clé de la source dans config/sources.yml (`hip.py` pour `hip`) ;
si la clé commence par un chiffre (Python n'accepte pas un module `80000hours`), le fichier prend
le préfixe `s_` (`80000hours.py`).

Pour ajouter une source : voir docs/ajouter-une-source.md.
"""

from veille.sources import (
    collecte_4dayweek,
    collecte_80000hours,
    collecte_aac,
    collecte_apecita,
    collecte_ea_opportunities,
    collecte_euremotejobs,
    collecte_france_travail,
    collecte_hellowork,
    collecte_hip,
    collecte_idealist,
    collecte_jobgether,
    collecte_jobs_makesense,
    collecte_orientation_durable,
    collecte_probablygood,
    collecte_wttj,
)

# Ordre d'appel et libellés, utilisés par la collecte : (clé, libellé, fonction).
# La clé est celle de config/sources.yml, du bilan et de la date de dernier succès.
FETCHERS = [
    ("france_travail", "France Travail", collecte_france_travail.fetch_france_travail),
    ("jobs_makesense", "jobs.makesense", collecte_jobs_makesense.fetch_jobs_makesense),
    ("orientation_durable", "orientation_durable", collecte_orientation_durable.fetch_orientation_durable),
    ("wttj", "Welcome to the Jungle", collecte_wttj.fetch_wttj),
    ("apecita", "APECITA", collecte_apecita.fetch_apecita),
    ("idealist", "Idealist", collecte_idealist.fetch_idealist),
    ("80000hours", "80,000 Hours", collecte_80000hours.fetch_80000hours),
    ("aac", "Animal Advocacy Careers", collecte_aac.fetch_aac),
    ("hellowork", "Hellowork", collecte_hellowork.fetch_hellowork),
    ("jobgether", "Jobgether", collecte_jobgether.fetch_jobgether),
    ("hip", "High Impact Professionals", collecte_hip.fetch_hip),
    ("probablygood", "Probably Good", collecte_probablygood.fetch_probablygood),
    ("ea_opportunities", "EA Opportunities", collecte_ea_opportunities.fetch_ea_opportunities),
    ("4dayweek", "4dayweek.io", collecte_4dayweek.fetch_4dayweek),
    ("euremotejobs", "EU Remote Jobs", collecte_euremotejobs.fetch_euremotejobs),
]
