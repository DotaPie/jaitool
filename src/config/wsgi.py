# ---------------------------------------------------------------------------
# The WSGI entry point gunicorn serves, which also starts the scheduler in each worker.
# ---------------------------------------------------------------------------
import os

from django.core.wsgi import get_wsgi_application

os.environ.setdefault("DJANGO_SETTINGS_MODULE", "config.settings")

application = get_wsgi_application()

# Here and not in AppConfig.ready, because only a process serving pages imports this module.
from core import scheduler  # noqa: E402

scheduler.start()
