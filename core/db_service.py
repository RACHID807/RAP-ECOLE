"""
Service complet de synchronisation avec la base de données SQLite/PostgreSQL.
Assure que chaque inscription, profil, vote Wave, duel et transaction
soit persisté de manière permanente et visible sur le site et dans l'admin.
"""

import base64
from io import BytesIO
from django.utils import timezone
from django.contrib.auth.hashers import make_password, check_password
from django.db.models import Sum
from .models import Categorie, Etablissement, Candidat, Vote, Duel, Transaction, Annonce, MediaStocke, ConfigurationSite
from .data import CATEGORIES as DATA_CATEGORIES, ETABLISSEMENTS as DATA_ETABLISSEMENTS, PHASES


def initialiser_base_si_vide():
    """Remplit les catégories et établissements par défaut si la base est neuve."""
    if Categorie.objects.count() == 0:
        for cat in DATA_CATEGORIES:
            Categorie.objects.get_or_create(
                id=cat['id'],
                defaults={
                    'nom': cat['nom'],
                    'slug': cat['slug'],
                    'description': cat.get('description', ''),
                }
            )

    if Etablissement.objects.count() == 0:
        for etab in DATA_ETABLISSEMENTS:
            cat_obj = Categorie.objects.filter(id=etab.get('categorie_id')).first()
            Etablissement.objects.get_or_create(
                id=etab['id'],
                defaults={
                    'nom': etab['nom'],
                    'commune': etab['commune'],
                    'ville': etab['ville'],
                    'categorie': cat_obj,
                }
            )


def _calculer_totaux_ponderation():
    """Calcule les totaux globaux de voix gratuites (60%) et payantes (40%) + votes en attente."""
    tous = list(Candidat.objects.all())
    total_g = 0
    total_p = 0
    for c in tous:
        vg = c.votes_gratuits
        vp = c.votes_payants if (c.votes_payants > 0 or c.votes_gratuits > 0) else c.votes
        total_g += vg
        total_p += vp

    en_attente_map = {}
    for v in Vote.objects.filter(statut='en_attente').values('candidat_id'):
        cid = v['candidat_id']
        if cid:
            en_attente_map[cid] = en_attente_map.get(cid, 0) + 1
    return total_g, total_p, en_attente_map


def _format_candidat(c, rang=1, totaux=None, en_attente_map=None):
    """Transforme un objet ORM Candidat en dictionnaire avec pourcentage 60% gratuit / 40% payant."""
    if not c:
        return None
    if totaux is None:
        total_g, total_p, default_map = _calculer_totaux_ponderation()
        if en_attente_map is None:
            en_attente_map = default_map
    else:
        total_g, total_p = totaux

    photo = ''
    if c.photo_url:
        photo = c.photo_url
    elif c.photo_fichier:
        try:
            photo = c.photo_fichier.url
        except Exception:
            photo = ''

    vg = c.votes_gratuits
    vp = c.votes_payants if (c.votes_payants > 0 or c.votes_gratuits > 0) else c.votes
    pct_g = round((vg / total_g) * 60.0, 1) if total_g > 0 else 0.0
    pct_p = round((vp / total_p) * 40.0, 1) if total_p > 0 else 0.0
    pourcentage = round(pct_g + pct_p, 1)

    etab_nom = c.etablissement.nom if c.etablissement else 'Établissement'
    etab_commune = c.etablissement.commune if c.etablissement else 'Abidjan'
    etab_ville = c.etablissement.ville if c.etablissement else "Côte d'Ivoire"
    cat_nom = c.categorie.nom if c.categorie else 'Compétition'
    cat_slug = c.categorie.slug if c.categorie else 'lycee'

    return {
        'id': c.id,
        'nom_artistique': c.nom_artistique,
        'prenom': c.prenom,
        'nom': c.nom,
        'email': c.email,
        'telephone': c.telephone,
        'age': c.age or '',
        'style': c.style or 'Freestyle',
        'bio': c.bio,
        'votes': c.votes,
        'votes_gratuits_bruts': c.votes_gratuits_bruts,
        'votes_gratuits': vg,
        'votes_payants': vp,
        'reste_gratuit': c.votes_gratuits_bruts % 3,
        'pct_gratuit': f"{pct_g:.1f}",
        'pct_payant': f"{pct_p:.1f}",
        'pourcentage': pourcentage,
        'pourcentage_aff': f"{pourcentage:.1f}",
        'pourcentage_css': f"{pourcentage:.1f}",
        'votes_en_attente': (en_attente_map or {}).get(c.id, 0),
        'rang': rang or c.rang or 1,
        'statut': c.statut,
        'date_inscription': c.date_inscription.strftime("%d/%m/%Y à %H:%M") if c.date_inscription else '',
        'photo_url': photo,
        'video_url': c.video_url or '',
        'video_titre': c.video_titre or '',
        'video_poster': photo,
        'audio_url': c.audio_url or '',
        'audio_titre': c.audio_titre or '',
        'etablissement_id': c.etablissement_id,
        'etablissement_nom': etab_nom,
        'commune': etab_commune,
        'ville': etab_ville,
        'etablissement': {
            'id': c.etablissement_id,
            'nom': etab_nom,
            'commune': etab_commune,
            'ville': etab_ville,
        },
        'categorie_id': c.categorie_id,
        'categorie_nom': cat_nom,
        'categorie': {
            'id': c.categorie_id,
            'nom': cat_nom,
            'slug': cat_slug,
        },
        'stats': {
            'duels_gagnes': 0,
            'duels_perdus': 0,
            'taux_victoire': 0,
        },
    }


def get_all_candidats_db(seulement_valides=False):
    """Retourne tous les candidats depuis la base de données, triés par pourcentage puis votes."""
    initialiser_base_si_vide()
    total_g, total_p, en_attente_map = _calculer_totaux_ponderation()
    qs = Candidat.objects.select_related('etablissement', 'categorie').all()
    if seulement_valides:
        qs = qs.filter(statut='valide')
    items = [
        _format_candidat(c, rang=1, totaux=(total_g, total_p), en_attente_map=en_attente_map)
        for c in qs
    ]
    items.sort(key=lambda x: (-x['pourcentage'], -x['votes'], -x['votes_gratuits_bruts'], -x['id']))
    for idx, item in enumerate(items):
        item['rang'] = idx + 1
    return items


def get_candidat_db(candidat_id):
    """Retourne un candidat précis avec son rang et son pourcentage réel."""
    initialiser_base_si_vide()
    for item in get_all_candidats_db(seulement_valides=False):
        if item['id'] == int(candidat_id):
            return item
    return None


def inscrire_candidat_db(
    prenom, nom, nom_artistique, email, telephone, mot_de_passe='',
    categorie_id=None, etablissement_id=None, style='Freestyle',
    titre_morceau='', bio='', statut='valide'
):
    """Enregistre un nouveau candidat de façon permanente en base de données."""
    initialiser_base_si_vide()
    cat_obj = Categorie.objects.filter(id=categorie_id).first() if categorie_id else Categorie.objects.first()
    etab_obj = Etablissement.objects.filter(id=etablissement_id).first() if etablissement_id else None

    mdp_hash = make_password(mot_de_passe) if mot_de_passe else ''

    candidat = Candidat.objects.create(
        nom_artistique=nom_artistique.strip(),
        prenom=prenom.strip(),
        nom=nom.strip(),
        email=email.strip().lower(),
        telephone=telephone.strip(),
        mot_de_passe=mdp_hash,
        categorie=cat_obj,
        etablissement=etab_obj,
        style=(style or 'Freestyle').strip(),
        audio_titre=(titre_morceau or '').strip(),
        bio=(bio or '').strip(),
        statut=statut,
    )
    return _format_candidat(candidat)


def authentifier_candidat_db(identifiant, mot_de_passe):
    """Vérifie les identifiants (email ou téléphone) et mot de passe d'un candidat."""
    ident = (identifiant or '').strip().lower()
    if not ident:
        return None
    c = Candidat.objects.filter(email__iexact=ident).first() or Candidat.objects.filter(telephone=identifiant.strip()).first()
    if not c:
        return None
    # Si un mot de passe est enregistré, on le vérifie
    if c.mot_de_passe:
        if not mot_de_passe or not check_password(mot_de_passe, c.mot_de_passe):
            return None
    return _format_candidat(c)


def _encoder_photo_base64(photo_fichier):
    """Compresse et encode la photo en Data URI JPEG pour stockage permanent en base."""
    try:
        from PIL import Image, ImageOps
        photo_fichier.seek(0)
        img = Image.open(photo_fichier)
        img = ImageOps.exif_transpose(img)
        if img.mode != 'RGB':
            img = img.convert('RGB')
        img.thumbnail((600, 600))
        buf = BytesIO()
        img.save(buf, format='JPEG', quality=82, optimize=True)
        b64 = base64.b64encode(buf.getvalue()).decode('ascii')
        return f"data:image/jpeg;base64,{b64}", None
    except Exception as exc:
        photo_fichier.seek(0)
        raw = photo_fichier.read(3 * 1024 * 1024 + 1)
        if len(raw) > 3 * 1024 * 1024:
            return None, "Photo trop lourde (max 3 Mo) ou format non reconnu. Utilisez JPG ou PNG."
        mime = getattr(photo_fichier, 'content_type', None) or 'image/jpeg'
        if not mime.startswith('image/') or 'heic' in mime.lower() or 'heif' in mime.lower():
            return None, f"Format d'image non supporté ({exc}). Choisissez une photo JPG ou PNG."
        b64 = base64.b64encode(raw).decode('ascii')
        return f"data:{mime};base64,{b64}", None


def mettre_a_jour_profil_db(candidat_id, nom_artistique=None, prenom=None, nom=None, style=None, age=None, bio=None, photo_fichier=None):
    """Met à jour le profil et/ou la photo du candidat en base."""
    c = Candidat.objects.filter(id=candidat_id).first()
    if not c:
        return None, "Candidat introuvable."
    erreur = None
    if nom_artistique is not None and nom_artistique.strip():
        c.nom_artistique = nom_artistique.strip()
    if prenom is not None:
        c.prenom = prenom.strip()
    if nom is not None:
        c.nom = nom.strip()
    if style is not None:
        c.style = style.strip()
    if age not in (None, ''):
        try:
            c.age = int(age)
        except ValueError:
            pass
    if bio is not None:
        c.bio = bio.strip()
    if photo_fichier:
        data_uri, erreur = _encoder_photo_base64(photo_fichier)
        if data_uri:
            c.photo_url = data_uri
            c.photo_fichier = None
    c.save()
    return get_candidat_db(c.id), erreur


MAX_MEDIA_BYTES = 15 * 1024 * 1024  # 15 Mo


def mettre_a_jour_medias_db(
    candidat_id, video_titre=None, video_url=None, video_fichier=None,
    audio_titre=None, audio_url=None, audio_fichier=None
):
    """Met à jour les médias vidéo/audio (fichier en base ou URL externe) du candidat."""
    c = Candidat.objects.filter(id=candidat_id).first()
    if not c:
        return None, "Candidat introuvable."

    if video_titre is not None and video_titre.strip():
        c.video_titre = video_titre.strip()
    if video_fichier:
        if video_fichier.size > MAX_MEDIA_BYTES:
            return get_candidat_db(c.id), "La vidéo dépasse la limite de 15 Mo. Compressez-la ou collez un lien vidéo."
        MediaStocke.objects.filter(candidat=c, type_media='video').delete()
        media = MediaStocke.objects.create(
            candidat=c,
            type_media='video',
            nom_fichier=getattr(video_fichier, 'name', 'video.mp4')[:250],
            content_type=getattr(video_fichier, 'content_type', None) or 'video/mp4',
            donnees=video_fichier.read(),
        )
        c.video_url = f"/media-db/{media.id}/"
    elif video_url is not None and video_url.strip():
        c.video_url = video_url.strip()

    if audio_titre is not None and audio_titre.strip():
        c.audio_titre = audio_titre.strip()
    if audio_fichier:
        if audio_fichier.size > MAX_MEDIA_BYTES:
            return get_candidat_db(c.id), "Le fichier audio dépasse la limite de 15 Mo."
        MediaStocke.objects.filter(candidat=c, type_media='audio').delete()
        media = MediaStocke.objects.create(
            candidat=c,
            type_media='audio',
            nom_fichier=getattr(audio_fichier, 'name', 'audio.mp3')[:250],
            content_type=getattr(audio_fichier, 'content_type', None) or 'audio/mpeg',
            donnees=audio_fichier.read(),
        )
        c.audio_url = f"/media-db/{media.id}/"
    elif audio_url is not None and audio_url.strip():
        c.audio_url = audio_url.strip()

    c.save()
    return get_candidat_db(c.id), None


def get_all_duels_db():
    """Retourne tous les duels depuis la base de données."""
    duels = Duel.objects.select_related('candidat1', 'candidat2').order_by('-id')
    result = []
    for d in duels:
        total = d.votes1 + d.votes2
        result.append({
            'id': d.id,
            'titre': d.titre or f"{d.candidat1.nom_artistique} vs {d.candidat2.nom_artistique}",
            'phase': d.phase,
            'votes1': d.votes1,
            'votes2': d.votes2,
            'pct1': round((d.votes1 / total) * 100) if total > 0 else 50,
            'pct2': round((d.votes2 / total) * 100) if total > 0 else 50,
            'statut': d.statut,
            'temps_restant': d.temps_restant,
            'candidat1_id': d.candidat1_id,
            'candidat2_id': d.candidat2_id,
            'candidat1': _format_candidat(d.candidat1),
            'candidat2': _format_candidat(d.candidat2),
        })
    return result


def get_duel_db(duel_id):
    """Retourne un duel précis depuis la base de données."""
    for d in get_all_duels_db():
        if d['id'] == duel_id:
            return d
    return None


def _format_vote(v):
    local_dt = timezone.localtime(v.date_creation) if v.date_creation else timezone.localtime(timezone.now())
    return {
        'id': v.id,
        'votant_nom': v.votant_nom,
        'votant_email': v.votant_email,
        'votant_telephone': v.votant_telephone,
        'candidat_id': v.candidat_id,
        'candidat_nom': v.candidat_nom,
        'montant': v.montant,
        'voix': v.voix,
        'methode': v.methode,
        'statut': v.statut,
        'date_heure': local_dt.strftime("%d/%m/%Y à %H:%M:%S"),
        'heure_precise': local_dt.strftime("%H:%M:%S"),
        'date_validation': timezone.localtime(v.date_validation).strftime("%d/%m/%Y à %H:%M:%S") if v.date_validation else None,
        'email_envoye': v.email_envoye,
    }


def enregistrer_vote_gratuit_db(votant_nom, votant_email, votant_telephone, candidat_id):
    """
    Enregistre immédiatement un vote gratuit (0 FCFA).
    Règle : 3 votes gratuits = 1 voix officielle comptabilisée (compte pour 60%).
    """
    initialiser_base_si_vide()
    candidat_obj = Candidat.objects.filter(id=candidat_id).first()
    candidat_nom = candidat_obj.nom_artistique if candidat_obj else f"Candidat #{candidat_id}"

    voix_debloquee = 0
    if candidat_obj:
        # Préserve d'éventuels anciens votes payants avant migration
        if candidat_obj.votes_payants == 0 and candidat_obj.votes_gratuits == 0 and candidat_obj.votes > 0:
            candidat_obj.votes_payants = candidat_obj.votes
        candidat_obj.votes_gratuits_bruts += 1
        nouvelles_voix_g = candidat_obj.votes_gratuits_bruts // 3
        if nouvelles_voix_g > candidat_obj.votes_gratuits:
            voix_debloquee = nouvelles_voix_g - candidat_obj.votes_gratuits
            candidat_obj.votes_gratuits = nouvelles_voix_g
            candidat_obj.votes = candidat_obj.votes_gratuits + candidat_obj.votes_payants
            for d in Duel.objects.filter(statut='en_cours', candidat1=candidat_obj):
                d.votes1 += voix_debloquee
                d.save()
            for d in Duel.objects.filter(statut='en_cours', candidat2=candidat_obj):
                d.votes2 += voix_debloquee
                d.save()
        candidat_obj.save()

    vote = Vote.objects.create(
        candidat=candidat_obj,
        candidat_nom=candidat_nom,
        votant_nom=(votant_nom or '').strip() or "Supporter Gratuit",
        votant_email=(votant_email or '').strip(),
        votant_telephone=(votant_telephone or '').strip(),
        montant=0,
        voix=voix_debloquee,
        methode='Vote Gratuit (0 F)',
        statut='valide',
        date_validation=timezone.now(),
    )
    info = _format_vote(vote)
    if candidat_obj:
        info['votes_gratuits_bruts'] = candidat_obj.votes_gratuits_bruts
        info['reste_gratuit'] = candidat_obj.votes_gratuits_bruts % 3
        info['voix_debloquee'] = voix_debloquee
    return info


def sauvegarder_vote_db(votant_nom, votant_email, votant_telephone, candidat_id, montant=500, nb_voix=1, methode='Wave CI'):
    """Enregistre un nouveau vote de façon permanente dans la table Vote."""
    initialiser_base_si_vide()
    candidat_obj = Candidat.objects.filter(id=candidat_id).first()
    candidat_nom = candidat_obj.nom_artistique if candidat_obj else f"Candidat #{candidat_id}"

    vote = Vote.objects.create(
        candidat=candidat_obj,
        candidat_nom=candidat_nom,
        votant_nom=votant_nom.strip() or "Supporter Anonyme",
        votant_email=votant_email.strip(),
        votant_telephone=votant_telephone.strip(),
        montant=montant,
        voix=nb_voix,
        methode=methode,
        statut='en_attente'
    )
    return _format_vote(vote)


def get_all_votes_db():
    """Retourne tous les votes de la base de données."""
    return [_format_vote(v) for v in Vote.objects.all().order_by('-id')]


def get_vote_db(vote_id):
    """Retourne un vote par son id."""
    v = Vote.objects.filter(id=vote_id).first()
    return _format_vote(v) if v else None


def valider_vote_db(vote_id):
    """Valide le vote dans la base de données et crée la transaction financière."""
    try:
        vote = Vote.objects.get(id=vote_id)
    except Vote.DoesNotExist:
        return False, "Vote introuvable en base de données."

    if vote.statut == 'valide':
        return False, "Ce vote a déjà été validé."

    vote.statut = 'valide'
    vote.date_validation = timezone.now()
    vote.save()

    # Crédit des voix payantes au candidat et à ses duels en cours
    if vote.candidat:
        if vote.candidat.votes_payants == 0 and vote.candidat.votes_gratuits == 0 and vote.candidat.votes > 0:
            vote.candidat.votes_payants = vote.candidat.votes
        vote.candidat.votes_payants += vote.voix
        vote.candidat.votes = vote.candidat.votes_gratuits + vote.candidat.votes_payants
        vote.candidat.save()
        for d in Duel.objects.filter(statut='en_cours', candidat1=vote.candidat):
            d.votes1 += vote.voix
            d.save()
        for d in Duel.objects.filter(statut='en_cours', candidat2=vote.candidat):
            d.votes2 += vote.voix
            d.save()

    # Enregistrement de la transaction
    ref = f"WAVE-{vote.id:04d}-{vote.votant_telephone[-4:] if len(vote.votant_telephone) >= 4 else '0000'}"
    Transaction.objects.get_or_create(
        reference=ref,
        defaults={
            'vote': vote,
            'candidat_nom': vote.candidat_nom,
            'operateur': 'Wave CI',
            'telephone': vote.votant_telephone,
            'montant': vote.montant,
        }
    )

    return True, "Vote validé avec succès en base de données."


def marquer_email_envoye_db(vote_id):
    Vote.objects.filter(id=vote_id).update(email_envoye=True)


def get_all_transactions_db():
    """Retourne toutes les transactions validées."""
    return [
        {
            'id': t.id,
            'reference': t.reference,
            'candidat': t.candidat_nom,
            'operateur': t.operateur,
            'telephone': t.telephone,
            'montant': t.montant,
            'date': timezone.localtime(t.date).strftime("%d/%m/%Y à %H:%M") if t.date else '',
            'vote_id': t.vote_id,
        }
        for t in Transaction.objects.all().order_by('-date')
    ]


def get_stats_db():
    """Calcule les statistiques réelles directement depuis la base de données."""
    initialiser_base_si_vide()
    total_candidats = Candidat.objects.count()
    total_votes = Candidat.objects.aggregate(s=Sum('votes'))['s'] or 0
    total_duels = Duel.objects.count()
    duels_en_cours = Duel.objects.filter(statut='en_cours').count()
    etablissements = Etablissement.objects.count()
    categories = Categorie.objects.count() or 3
    montant_transactions = Transaction.objects.aggregate(s=Sum('montant'))['s'] or 0
    return {
        'total_candidats': total_candidats,
        'total_votes': total_votes,
        'votes_premium': total_votes,
        'total_duels': total_duels,
        'duels_en_cours': duels_en_cours,
        'etablissements': etablissements,
        'categories': categories,
        'montant_transactions': montant_transactions,
    }


def get_categories_db():
    initialiser_base_si_vide()
    return [{'id': c.id, 'nom': c.nom, 'slug': c.slug, 'description': c.description} for c in Categorie.objects.all().order_by('id')]


def get_etablissements_db():
    initialiser_base_si_vide()
    return [
        {'id': e.id, 'nom': e.nom, 'commune': e.commune, 'ville': e.ville, 'categorie_id': e.categorie_id}
        for e in Etablissement.objects.all().order_by('id')
    ]


# ---------------------------------------------------------------------------
# GESTION ADMIN : CANDIDATS, DUELS, ANNONCES & CONFIGURATION
# ---------------------------------------------------------------------------

def supprimer_candidat_db(candidat_id):
    Candidat.objects.filter(id=candidat_id).delete()


def toggle_statut_candidat_db(candidat_id):
    c = Candidat.objects.filter(id=candidat_id).first()
    if c:
        c.statut = 'en_attente' if c.statut == 'valide' else 'valide'
        c.save()


def creer_duel_db(candidat1_id, candidat2_id, phase='Quarts de Finale', titre='', temps_restant='02j 14h', statut='en_cours'):
    c1 = Candidat.objects.filter(id=candidat1_id).first()
    c2 = Candidat.objects.filter(id=candidat2_id).first()
    if not c1 or not c2 or c1.id == c2.id:
        return None, "Veuillez sélectionner deux candidats différents."
    titre_final = (titre or '').strip() or f"{c1.nom_artistique} vs {c2.nom_artistique}"
    duel = Duel.objects.create(
        candidat1=c1,
        candidat2=c2,
        titre=titre_final,
        phase=(phase or 'Quarts de Finale').strip(),
        temps_restant=(temps_restant or '02j 14h').strip(),
        statut=statut if statut in ('programme', 'en_cours', 'termine') else 'en_cours',
    )
    return get_duel_db(duel.id), None


def changer_statut_duel_db(duel_id, nouveau_statut):
    if nouveau_statut in ('programme', 'en_cours', 'termine'):
        Duel.objects.filter(id=duel_id).update(statut=nouveau_statut)


def supprimer_duel_db(duel_id):
    Duel.objects.filter(id=duel_id).delete()


def get_all_annonces_db():
    return [
        {
            'id': a.id,
            'titre': a.titre,
            'contenu': a.contenu,
            'type_annonce': a.type_annonce,
            'date': a.date.strftime("%d/%m/%Y") if a.date else '',
        }
        for a in Annonce.objects.all().order_by('-id')
    ]


def creer_annonce_db(titre, contenu, type_annonce='info'):
    if not (titre or '').strip() or not (contenu or '').strip():
        return None, "Veuillez renseigner le titre et le contenu de l'annonce."
    a = Annonce.objects.create(
        titre=titre.strip(),
        contenu=contenu.strip(),
        type_annonce=(type_annonce or 'info').strip(),
    )
    return a, None


def supprimer_annonce_db(annonce_id):
    Annonce.objects.filter(id=annonce_id).delete()


def get_config_site_db():
    cfg = ConfigurationSite.objects.first()
    if not cfg:
        return {
            'message_defilant': "information : bienvenue sur RAP CLASH SCHOOL , A Bientot pour les duels .",
            'intitule_competition': "RAP CLASH SCHOOL 2026 — Édition Côte d'Ivoire",
        }
    return {
        'message_defilant': cfg.message_defilant,
        'intitule_competition': cfg.intitule_competition,
    }


def sauvegarder_config_site_db(message_defilant, intitule_competition=None):
    cfg = ConfigurationSite.objects.first()
    if not cfg:
        cfg = ConfigurationSite()
    if message_defilant is not None and message_defilant.strip():
        cfg.message_defilant = message_defilant.strip()
    if intitule_competition is not None and intitule_competition.strip():
        cfg.intitule_competition = intitule_competition.strip()
    cfg.save()
    return get_config_site_db()
