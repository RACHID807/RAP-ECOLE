"""
Point d'entrée WSGI pour l'hébergement mutualisé cPanel (Phusion Passenger)
utilisé par les hébergeurs comme Safaricloud ou TPEcloud.
"""
import os
import sys

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
if BASE_DIR not in sys.path:
    sys.path.insert(0, BASE_DIR)

os.environ.setdefault('DJANGO_SETTINGS_MODULE', 'rap_ecole.settings')

from rap_ecole.wsgi import application  # noqa: E402
