# ---------------------------------------------------------------------------
# The ASGI entry point, which also starts the scheduler in the serving process.
# ---------------------------------------------------------------------------
import os

from django.core.asgi import get_asgi_application

os.environ.setdefault("DJANGO_SETTINGS_MODULE", "config.settings")

application = get_asgi_application()

# Here and not in AppConfig.ready, because only a process serving pages imports this module.
from core import scheduler  # noqa: E402

scheduler.start()
