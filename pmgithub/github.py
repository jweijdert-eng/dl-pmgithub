"""
De laatste versie van een repo ophalen.

We kijken eerst naar de **laatste release** en vallen terug op de **tags**: niet
elke repo maakt releases, maar een tag `v1.2.3` is er meestal wel.

Een versienummer als `v1.2.3` wordt `1.2.3` — Package Monitor vergelijkt met
`packaging.version`, en die struikelt over de `v`.

Zonder token doet GitHub **60 verzoeken per uur per IP**. Dat is ruim genoeg
voor een handvol plugins op een uurlijkse taak, maar met veel repo's of een
gedeeld IP loop je ertegenaan; zet dan `PMGITHUB_TOKEN` in local.py (een
fine-grained token zonder rechten volstaat, het gaat alleen om de hogere limiet).
"""

import re

import requests
from django.conf import settings

from . import __version__

API = "https://api.github.com"
TIMEOUT = 15

VERSIE = re.compile(r"^v?(?P<versie>\d+(?:\.\d+)*(?:[-.]?[a-zA-Z0-9]+)*)$")


def _headers():
    kop = {
        "User-Agent": f"aa-pmgithub/{__version__}",
        "Accept": "application/vnd.github+json",
    }
    token = getattr(settings, "PMGITHUB_TOKEN", "")
    if token:
        kop["Authorization"] = f"Bearer {token}"
    return kop


def _schoon(tag: str) -> str:
    """'v1.2.3' → '1.2.3'; geeft "" terug als het geen versie is."""
    match = VERSIE.match((tag or "").strip())
    return match.group("versie") if match else ""


class RateLimit(Exception):
    """GitHub laat even niets meer toe."""


def rate_limit():
    """(over, resettijd) — deze call telt zelf niet mee voor de limiet."""
    try:
        r = requests.get(f"{API}/rate_limit", headers=_headers(), timeout=TIMEOUT)
        if r.status_code == 200:
            core = r.json()["resources"]["core"]
            return core["remaining"], core["reset"]
    except Exception:  # noqa: BLE001
        pass
    return None, None


def latest_version(repo: str):
    """(versie, fout) voor een repo als 'eigenaar/naam'.

    versie is "" als er niets bruikbaars gevonden is; fout beschrijft dan waarom.
    """
    try:
        r = requests.get(f"{API}/repos/{repo}/releases/latest", headers=_headers(), timeout=TIMEOUT)
        if r.status_code == 200:
            versie = _schoon(r.json().get("tag_name", ""))
            if versie:
                return versie, ""
            return "", "release zonder bruikbaar versienummer"

        if r.status_code == 404:
            # Geen releases? Dan de tags proberen.
            t = requests.get(f"{API}/repos/{repo}/tags", headers=_headers(), timeout=TIMEOUT)
            if t.status_code == 200:
                versies = [v for v in (_schoon(tag.get("name", "")) for tag in t.json()) if v]
                if versies:
                    from packaging.version import InvalidVersion, Version

                    def sleutel(v):
                        try:
                            return Version(v)
                        except InvalidVersion:
                            return Version("0")

                    return max(versies, key=sleutel), ""
                return "", "geen releases en geen versietags"
            if t.status_code == 404:
                return "", "repo bestaat niet (of is privé)"
            return "", f"tags: HTTP {t.status_code}"

        if r.status_code in (403, 429):
            # Doorgaan heeft geen zin: elke volgende repo krijgt hetzelfde.
            raise RateLimit("GitHub-limiet bereikt (zet PMGITHUB_TOKEN in local.py)")
        return "", f"HTTP {r.status_code}"

    except RateLimit:
        raise

    except Exception as e:  # noqa: BLE001 — netwerkfout mag de taak niet slopen
        return "", f"{type(e).__name__}: {e}"[:200]
