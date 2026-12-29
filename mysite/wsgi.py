"""WSGI entrypoint — defaults to production settings for safe deployments."""

import os
from django.core.wsgi import get_wsgi_application

os.environ.setdefault("DJANGO_SETTINGS_MODULE", "mysite.setting.prod")
application = get_wsgi_application()
