"""
WSGI config for rap_ecole project.

It exposes the WSGI callable as a module-level variable named ``application``.
"""

import os
from django.core.wsgi import get_wsgi_application

os.environ.setdefault('DJANGO_SETTINGS_MODULE', 'rap_ecole.settings')

application = get_wsgi_application()

# Applique automatiquement les migrations en attente au démarrage en production
# (évite toute erreur 500 si Render n'a pas lancé migrate dans le Build Command).
try:
    from django.core.management import call_command
    call_command('migrate', interactive=False, verbosity=0)
except Exception as exc:
    print(f"[WSGI MIGRATE] {exc}")
