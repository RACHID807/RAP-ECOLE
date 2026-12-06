"""
Processeurs de contexte pour rendre disponibles les informations globales
(Message défilant du bandeau, lien WhatsApp, lien Wave) sur l'ensemble des pages.
"""

from .data import MESSAGE_DEFILANT, WHATSAPP_URL, WAVE_PAY_URL


def site_global_context(request):
    """Injecte les variables globales de RAP CLASH SCHOOL dans tous les gabarits."""
    message = MESSAGE_DEFILANT
    try:
        from .db_service import get_config_site_db
        cfg = get_config_site_db()
        if cfg and cfg.get('message_defilant'):
            message = cfg['message_defilant']
    except Exception:
        pass
    return {
        'message_defilant': message,
        'whatsapp_url': WHATSAPP_URL,
        'wave_pay_url': WAVE_PAY_URL,
    }
