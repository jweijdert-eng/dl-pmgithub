"""
Taken.

`update_distributions` vervangt de gelijknamige taak van Package Monitor in je
CELERYBEAT_SCHEDULE: hij doet eerst precies wat die deed en vult daarna de
GitHub-versies aan, zodat de melding die erachteraan komt de complete lijst ziet.
"""

import logging

from celery import shared_task

from .core import vul_aan

logger = logging.getLogger(__name__)


@shared_task
def fill_github_versions():
    """Alleen de aanvulling (handig om los te draaien)."""
    resultaat = vul_aan()
    logger.info("pmgithub: %s", resultaat)
    return resultaat


@shared_task(time_limit=3600)
def update_distributions(disable_jitter: bool = False):
    """Package Monitor bijwerken én aanvullen, in die volgorde.

    Zet dit in plaats van `package_monitor.tasks.update_distributions` in je
    schema. Draaien ze los van elkaar, dan wist Package Monitor's ronde de
    aangevulde versies weer tot onze taak opnieuw langskomt.
    """
    from package_monitor.models import Distribution
    from package_monitor.tasks import (
        _should_send_notifications,
        send_update_notification,
    )

    Distribution.objects.update_all()
    resultaat = vul_aan()
    logger.info("pmgithub: %s", resultaat)

    if _should_send_notifications():
        send_update_notification.delay()

    return resultaat
