"""Admin — de koppeling pakket ↔ repo, plus twee knoppen."""

from django.contrib import admin, messages
from django.utils.html import format_html

from .core import ontdek, vul_aan
from .models import Repo


@admin.register(Repo)
class RepoAdmin(admin.ModelAdmin):
    list_display = ("package_name", "repo_link", "enabled", "last_seen_version",
                    "last_checked", "last_error")
    list_filter = ("enabled",)
    search_fields = ("package_name", "repo")
    list_editable = ("enabled",)
    actions = ["nu_ophalen"]

    @admin.display(description="GitHub")
    def repo_link(self, obj):
        return format_html('<a href="{}" target="_blank">{}</a>', obj.url, obj.repo)

    @admin.action(description="Versies nu ophalen en Package Monitor bijwerken")
    def nu_ophalen(self, request, queryset):
        resultaat = vul_aan()
        self.message_user(
            request,
            "Bijgewerkt: %(bijgewerkt)s · updates beschikbaar: %(verouderd)s · "
            "fouten: %(fouten)s · overgeslagen: %(overgeslagen)s" % resultaat,
            messages.SUCCESS if not resultaat["fouten"] else messages.WARNING,
        )

    def changelist_view(self, request, extra_context=None):
        # Eén keer per bezoek aan een lege lijst zelf proberen te vullen, zodat
        # je niet met een leeg scherm begint.
        if not Repo.objects.exists():
            nieuw = ontdek(self._account())
            if nieuw:
                self.message_user(request, f"{nieuw} koppeling(en) automatisch gevonden.")
        return super().changelist_view(request, extra_context)

    @staticmethod
    def _account():
        from django.conf import settings
        return getattr(settings, "PMGITHUB_ACCOUNT", "")
