"""
App Models

Package Monitor kan alleen PyPI: het haalt per pakket `pypi.org/pypi/<naam>/json`
op en laat `latest_version` leeg als daar niets staat — precies wat er gebeurt
bij een plugin die je met `pip install git+https://github.com/...` installeert.
Die belanden op de pagina onder "Unknown packages".

Deze tabel legt de ontbrekende schakel: welk pip-pakket hoort bij welke
GitHub-repo. Meer is er niet nodig, want de laatste versie staat daar gewoon
als release.
"""

from django.db import models
from django.utils.translation import gettext_lazy as _


class General(models.Model):
    """Meta model voor de app-permissie."""

    class Meta:
        managed = False
        default_permissions = ()
        permissions = (("manage_repos", _("Can manage the package/repo mapping")),)


class Repo(models.Model):
    """Koppeling tussen een geïnstalleerd pip-pakket en z'n GitHub-repo."""

    package_name = models.CharField(
        max_length=255, unique=True, verbose_name=_("pakketnaam"),
        help_text=_("Zoals pip het kent, bijv. aa-linkcheck. Hoofdletters maken niet uit."),
    )
    repo = models.CharField(
        max_length=255, verbose_name=_("GitHub-repo"),
        help_text=_("In de vorm eigenaar/repo, bijv. jweijdert-eng/aa-linkcheck."),
    )
    enabled = models.BooleanField(
        default=True, verbose_name=_("actief"),
        help_text=_("Uit: deze repo niet meer opvragen."),
    )
    last_seen_version = models.CharField(
        max_length=64, blank=True, default="", verbose_name=_("laatst gevonden versie"),
    )
    last_checked = models.DateTimeField(null=True, blank=True, verbose_name=_("laatst gecontroleerd"))
    last_error = models.CharField(max_length=255, blank=True, default="", verbose_name=_("laatste fout"))

    class Meta:
        default_permissions = ()
        ordering = ["package_name"]
        verbose_name = _("repo-koppeling")
        verbose_name_plural = _("repo-koppelingen")

    def __str__(self) -> str:
        return f"{self.package_name} → {self.repo}"

    @property
    def url(self) -> str:
        return f"https://github.com/{self.repo}"
