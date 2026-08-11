"""Koppelingen opsporen en meteen de versies ophalen."""

from django.conf import settings
from django.core.management.base import BaseCommand

from ...core import ontdek, vul_aan
from ...models import Repo


class Command(BaseCommand):
    help = ("Zoekt bij geïnstalleerde pakketten de bijbehorende GitHub-repo "
            "en werkt Package Monitor bij.")

    def add_arguments(self, parser):
        parser.add_argument(
            "--account", default=getattr(settings, "PMGITHUB_ACCOUNT", ""),
            help="GitHub-account waarvan de repo's op naam gematcht worden.",
        )
        parser.add_argument(
            "--no-fetch", action="store_true",
            help="Alleen koppelingen zoeken, geen versies ophalen.",
        )
        parser.add_argument(
            "--all", action="store_true",
            help=("Ook pakketten die Package Monitor via PyPI al kent. Zelden "
                  "nuttig: die versies worden toch niet overschreven."),
        )

    def handle(self, *args, **options):
        nieuw = ontdek(options["account"], alleen_onbekend=not options["all"])
        self.stdout.write(f"Nieuwe koppelingen: {nieuw}")
        for r in Repo.objects.all():
            self.stdout.write(f"  {r.package_name:32s} → {r.repo}")

        if options["no_fetch"]:
            return

        resultaat = vul_aan()
        regel = ("Bijgewerkt: {bijgewerkt} · updates beschikbaar: {verouderd} · "
                 "fouten: {fouten} · overgeslagen: {overgeslagen}").format(**resultaat)
        if resultaat.get("limiet"):
            self.stdout.write(self.style.WARNING(regel + " — " + resultaat["limiet"]))
        else:
            self.stdout.write(self.style.SUCCESS(regel))
