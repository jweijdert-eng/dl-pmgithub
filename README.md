# Package Monitor GitHub

Laat [Package Monitor](https://gitlab.com/ErikKalkoken/aa-package-monitor) ook
updates zien van plugins die je met `pip install git+https://github.com/...`
installeert.

## Het probleem

Package Monitor kent alleen PyPI: per pakket haalt het
`pypi.org/pypi/<naam>/json` op. Staat een plugin daar niet, dan blijft
`latest_version` leeg en verschijnt hij onderaan bij **Unknown packages** — je
ziet dus nooit dat er een nieuwe versie is.

## De oplossing

Deze plugin voegt geen tweede pagina toe. Hij vult de tabel van Package Monitor
zelf aan met de laatste **GitHub-release** van je eigen repo's. Daardoor doen de
bestaande pagina, de "outdated"-teller én de bestaande update-meldingen gewoon
mee — die lezen de database, niet PyPI.

Volgorde is belangrijk: `Distribution.objects.update_all()` schrijft elke ronde
de PyPI-uitkomst weg en zet `latest_version` weer op leeg. Onze aanvulling moet
er dus **in dezelfde taak** achteraan. Daarom vervangt
`pmgithub.tasks.update_distributions` de gelijknamige taak van Package Monitor
in je schema: hij doet eerst hetzelfde werk en vult daarna aan.

## Installatie

```bash
pip install git+https://github.com/jweijdert-eng/aa-pmgithub.git
```

In `local.py`:

```python
INSTALLED_APPS += ['pmgithub']

# GitHub-account waarvan repo's automatisch op naam gematcht mogen worden
PMGITHUB_ACCOUNT = "jouw-github-account"

# Optioneel: zonder token staat GitHub 60 verzoeken per uur per IP toe.
# PMGITHUB_TOKEN = "github_pat_..."

# Vervang de taak van Package Monitor door die van ons (zelfde werk + aanvulling)
CELERYBEAT_SCHEDULE['package_monitor_update_distributions'] = {
    'task': 'pmgithub.tasks.update_distributions',
    'schedule': crontab(minute=0, hour='*'),
}
```

Daarna:

```bash
python manage.py migrate pmgithub
python manage.py pmgithub_discover
```

Die laatste zoekt bij elk geïnstalleerd pakket de repo op — eerst uit de
metadata van het pakket (`[project.urls]`), daarna door de pakketnaam te matchen
tegen de repo's van `PMGITHUB_ACCOUNT` — en haalt meteen de versies op.

## Handmatig bijsturen

Wat niet automatisch te vinden is, zet je zelf in **admin → Package Monitor
GitHub → repo-koppelingen**: pakketnaam + `eigenaar/repo`. Dat is nodig voor
pakketten waarvan de naam afwijkt van de repo (`aa-finance` in
`aa-CharacterInfo`) of die helemaal geen URL in hun metadata hebben. Per rij zie
je wanneer er voor het laatst gekeken is, welke versie gevonden werd en wat er
eventueel misging. De actie *Versies nu ophalen* werkt alles direct bij.

Geen release in een repo? Dan valt de plugin terug op de **tags**, en pakt de
hoogste `v1.2.3`-achtige daaruit.
