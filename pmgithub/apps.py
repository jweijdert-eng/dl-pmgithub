from django.apps import AppConfig

from . import __version__


class PmGithubConfig(AppConfig):
    name = "pmgithub"
    label = "pmgithub"
    verbose_name = f"Package Monitor GitHub v{__version__}"
    default_auto_field = "django.db.models.AutoField"
