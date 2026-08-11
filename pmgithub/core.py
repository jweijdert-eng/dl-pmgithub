"""
Package Monitor's eigen tabel aanvullen met GitHub-versies.

De volgorde is het hele punt: `Distribution.objects.update_all()` schrijft elke
ronde de PyPI-uitkomst weg, en zet `latest_version` dus weer op "" voor pakketten
die daar niet staan. Onze aanvulling moet daar **achteraan** komen, in dezelfde
taak — een losse taak op een eigen schema wint de ene ronde en verliest de
volgende.

Verder raken we Package Monitor niet aan: we vullen alleen velden van z'n model,
zodat z'n pagina, z'n "outdated"-teller én z'n bestaande meldingen (die lezen de
database, niet PyPI) vanzelf meedoen.
"""

import logging
from importlib.metadata import distributions

from django.utils import timezone
from packaging.version import InvalidVersion, Version

from . import github
from .models import Repo

logger = logging.getLogger(__name__)


def _normaliseer(naam: str) -> str:
    return (naam or "").strip().lower().replace("_", "-")


def _is_ouder(installed: str, latest: str):
    """None als een van beide geen geldig versienummer is."""
    try:
        return Version(installed) < Version(latest)
    except (InvalidVersion, TypeError):
        return None


def vul_aan() -> dict:
    """Werk de Distribution-rijen bij vanuit GitHub. Geeft een korte samenvatting."""
    try:
        from package_monitor.models import Distribution
    except Exception:  # noqa: BLE001 — Package Monitor niet geïnstalleerd
        logger.warning("Package Monitor is niet geïnstalleerd; niets te doen.")
        return {"bijgewerkt": 0, "verouderd": 0, "fouten": 0, "overgeslagen": 0}

    rijen = {_normaliseer(d.name): d for d in Distribution.objects.all()}
    bijgewerkt = verouderd = fouten = overgeslagen = 0

    for koppeling in Repo.objects.filter(enabled=True):
        dist = rijen.get(_normaliseer(koppeling.package_name))
        if dist is None:
            overgeslagen += 1
            koppeling.last_error = "pakket staat niet in Package Monitor"
            koppeling.last_checked = timezone.now()
            koppeling.save(update_fields=["last_error", "last_checked"])
            continue

        # NOOIT OVERSCHRIJVEN WAT VAN PYPI KOMT. PyPI-releases en GitHub-tags
        # zijn niet hetzelfde: tags lopen vooruit, bevatten releasekandidaten,
        # en Package Monitor filtert op Python-versie en vastgezette pakketten.
        # Zonder deze regel zou Django ineens "verouderd" heten omdat er een
        # nieuwere tag in django/django staat.
        #
        # Onze eigen eerdere invulling mogen we wél bijwerken — die herkennen we
        # doordat de waarde gelijk is aan wat wij de vorige keer schreven.
        # (Zonder die uitzondering kon een tweede ronde niets meer verversen.)
        van_onszelf = bool(koppeling.last_seen_version) and \
            dist.latest_version == koppeling.last_seen_version
        if dist.latest_version and not van_onszelf:
            overgeslagen += 1
            koppeling.last_error = "PyPI kent dit pakket al; niet overschreven"
            koppeling.last_checked = timezone.now()
            koppeling.save(update_fields=["last_error", "last_checked"])
            continue

        try:
            versie, fout = github.latest_version(koppeling.repo)
        except github.RateLimit as e:
            # Verder gaan is zinloos — de rest krijgt dezelfde deur dicht. We
            # laten staan wat er al is en melden het één keer.
            logger.warning("pmgithub: gestopt na %s pakketten — %s", bijgewerkt, e)
            return {"bijgewerkt": bijgewerkt, "verouderd": verouderd,
                    "fouten": fouten, "overgeslagen": overgeslagen,
                    "limiet": str(e)}
        koppeling.last_checked = timezone.now()
        koppeling.last_error = fout
        if versie:
            koppeling.last_seen_version = versie
        koppeling.save(update_fields=["last_checked", "last_error", "last_seen_version"])

        if not versie:
            fouten += 1
            logger.warning("%s: %s", koppeling, fout)
            continue

        ouder = _is_ouder(dist.installed_version, versie)
        dist.latest_version = versie
        dist.is_outdated = ouder
        if not dist.website_url:
            dist.website_url = koppeling.url
        dist.save(update_fields=["latest_version", "is_outdated", "website_url"])

        bijgewerkt += 1
        if ouder:
            verouderd += 1
            logger.info("%s: update beschikbaar %s → %s",
                        dist.name, dist.installed_version, versie)

    return {"bijgewerkt": bijgewerkt, "verouderd": verouderd,
            "fouten": fouten, "overgeslagen": overgeslagen, "limiet": ""}


def onbekende_pakketten() -> set:
    """Genormaliseerde namen die Package Monitor niet op PyPI kon vinden.

    Dat is precies de lijst waar deze plugin over gaat: alles met een lege
    `latest_version` staat op de pagina onder "Unknown packages".
    """
    try:
        from package_monitor.models import Distribution
    except Exception:  # noqa: BLE001
        return set()
    return {
        _normaliseer(naam) for naam in
        Distribution.objects.filter(latest_version="").values_list("name", flat=True)
    }


def ontdek(account: str = "", alleen_onbekend: bool = True) -> int:
    """Maak ontbrekende koppelingen aan.

    Twee bronnen, in deze volgorde:

    1. de **repolijst van je eigen GitHub-account** (setting ``PMGITHUB_ACCOUNT``),
       gematcht op de pakketnaam;
    2. de **metadata** van het pakket zelf (`Project-URL`/`Home-page` die naar
       github.com wijst).

    Het account gaat vóór de metadata omdat een plugin die uit een scaffold komt
    vaak nog de links van de oorspronkelijke auteur draagt.

    Standaard kijken we alleen naar pakketten die Package Monitor niet op PyPI
    kon vinden — de rest heeft dit niet nodig.

    Een bestaande koppeling wordt nooit overschreven: die kan met de hand
    gecorrigeerd zijn.
    """
    import re

    import requests

    bestaand = {_normaliseer(r.package_name) for r in Repo.objects.all()}
    # Standaard alleen de pakketten waar Package Monitor niets van weet. Anders
    # krijg je een rij voor élke dependency met een GitHub-link (Django, celery,
    # requests …) en die staan gewoon op PyPI.
    interessant = onbekende_pakketten() if alleen_onbekend else None

    geinstalleerd = {}
    for dist in distributions():
        naam = dist.metadata["Name"]
        if not naam:
            continue
        sleutel = _normaliseer(naam)
        if interessant is not None and sleutel not in interessant:
            continue
        urls = list(dist.metadata.get_all("Project-URL") or [])
        home = dist.metadata.get("Home-page") or ""
        geinstalleerd[sleutel] = (naam, urls + ([home] if home else []))

    nieuw = 0
    patroon = re.compile(r"github\.com/([\w.-]+/[\w.-]+)", re.IGNORECASE)

    # 1. op naam matchen tegen het eigen GitHub-account — dit gaat vóór de
    #    metadata, want een plugin die uit een scaffold komt draagt vaak nog de
    #    links van de oorspronkelijke auteur (aa-characterscan wijst naar
    #    ppfeufer). Jouw eigen repo is dan de juiste.
    if account:
        try:
            r = requests.get(
                f"{github.API}/users/{account}/repos?per_page=100",
                headers=github._headers(), timeout=github.TIMEOUT,
            )
            if r.status_code == 200:
                repos = r.json()
            else:
                # Stil verdergaan is hier gemeen: zonder deze lijst valt alles
                # terug op de metadata, en die wijst bij een scaffold naar de
                # verkeerde eigenaar. Dan liever een duidelijke waarschuwing.
                repos = []
                logger.warning(
                    "pmgithub: repolijst van '%s' ophalen gaf HTTP %s — "
                    "koppelingen op naam overgeslagen%s",
                    account, r.status_code,
                    " (GitHub-limiet; zet PMGITHUB_TOKEN)" if r.status_code in (403, 429) else "",
                )
        except Exception as e:  # noqa: BLE001
            repos = []
            logger.warning("pmgithub: repolijst van '%s' ophalen mislukte: %s", account, e)

        op_naam = {_normaliseer(x["name"]): x["full_name"] for x in repos if isinstance(x, dict)}
        for sleutel, (naam, _urls) in geinstalleerd.items():
            if sleutel in bestaand:
                continue
            volledig = op_naam.get(sleutel)
            if volledig:
                Repo.objects.create(package_name=naam, repo=volledig)
                bestaand.add(sleutel)
                nieuw += 1

    # 2. wat er dan nog over is: de GitHub-link uit de metadata van het pakket.
    for sleutel, (naam, urls) in geinstalleerd.items():
        if sleutel in bestaand:
            continue
        for url in urls:
            match = patroon.search(url)
            if match:
                repo = match.group(1).rstrip("/").removesuffix(".git")
                Repo.objects.create(package_name=naam, repo=repo)
                bestaand.add(sleutel)
                nieuw += 1
                break

    return nieuw
