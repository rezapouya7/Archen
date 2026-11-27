# PATH: /Archen/passenger_wsgi.py
"""
Passenger entry point for the cPanel/CloudLinux deployment.

Passenger loads *this* module by name, so it must not duplicate the WSGI
bootstrap. It used to call ``get_wsgi_application()`` itself, which meant that
``Archen/wsgi.py`` was dead code in production: any change made to wsgi.py
(configuration, middleware hooks, instrumentation) silently did not apply to
the live site.

Delegate to the single canonical entry point instead.
"""

import os

os.environ.setdefault('DJANGO_SETTINGS_MODULE', 'Archen.settings')

from Archen.wsgi import application  # noqa: E402,F401
