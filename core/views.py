"""
Vues de l'application 'core'.
Toutes les données (candidats, votes, duels, transactions, établissements)
sont lues et persistées en base de données Django via db_service.
"""

from functools import wraps
from django.shortcuts import render, redirect
from django.urls import reverse
from django.http import Http404, HttpResponse
from .models import MediaStocke
from .data import VOTES_PACKAGES, PHASES, WAVE_PAY_URL
from .db_service import (
    get_all_candidats_db, get_candidat_db, inscrire_candidat_db,
    authentifier_candidat_db, mettre_a_jour_profil_db, mettre_a_jour_medias_db,
    supprimer_candidat_db, toggle_statut_candidat_db,
    get_all_duels_db, get_duel_db, creer_duel_db, changer_statut_duel_db, supprimer_duel_db,
    sauvegarder_vote_db, enregistrer_vote_gratuit_db, get_all_votes_db, get_vote_db, valider_vote_db,
    marquer_email_envoye_db, get_all_transactions_db, get_stats_db,
    get_categories_db, get_etablissements_db,
    get_all_annonces_db, creer_annonce_db, supprimer_annonce_db,
    get_config_site_db, sauvegarder_config_site_db,
)
from .brevo_service import envoyer_confirmation_vote_brevo

# ---------------------------------------------------------------------------
# 1. PAGES PUBLIQUES
# ---------------------------------------------------------------------------

def home(request):
    """Page d'accueil : affiche les participants et les duels actifs depuis la base."""
    all_candidats = get_all_candidats_db(seulement_valides=True)
    candidats_top = all_candidats[:4]
    duels_actifs = [d for d in get_all_duels_db() if d and d.get('statut') == 'en_cours']
    stats = get_stats_db()

    contexte = {
        'candidats_top': candidats_top,
        'duels_actifs': duels_actifs,
        'stats': stats,
        'phases': PHASES,
        'categories': get_categories_db(),
        'annonces': get_all_annonces_db(),
    }
    return render(request, 'home.html', contexte)


def candidats_list(request):
    """Liste de tous les candidats inscrits."""
    contexte = {
        'candidats': get_all_candidats_db(seulement_valides=True),
        'categories': get_categories_db(),
    }
    return render(request, 'candidats/liste.html', contexte)


def candidat_detail(request, pk):
    """Fiche individuelle d'un candidat avec sa photo, sa vidéo et son extrait audio."""
    candidat = get_candidat_db(pk)
    if not candidat:
        raise Http404("Le profil de ce candidat est introuvable.")

    duels_associes = [
        d for d in get_all_duels_db()
        if d and (d.get('candidat1_id') == pk or d.get('candidat2_id') == pk)
    ]

    contexte = {
        'candidat': candidat,
        'duels': duels_associes,
        'vote_packages': VOTES_PACKAGES,
    }
    return render(request, 'candidats/detail.html', contexte)


def duels_list(request):
    """Liste des duels de clash."""
    contexte = {
        'duels': get_all_duels_db(),
    }
    return render(request, 'duels/liste.html', contexte)


def duel_detail(request, pk):
    """Page face-à-face d'un duel."""
    duel = get_duel_db(pk)
    if not duel:
        raise Http404("Cette confrontation est introuvable.")

    contexte = {
        'duel': duel,
        'vote_packages': VOTES_PACKAGES,
    }
    return render(request, 'duels/detail.html', contexte)


def vote_page(request, candidat_id):
    """
    Espace de vote pour un candidat sélectionné.
    - Vote gratuit (0 FCFA) : 3 votes gratuits = 1 voix officielle (60% du score).
    - Vote payant Wave (à partir de 500 FCFA) : 1 voix par tranche de 500 F (40% du score).
    """
    candidat = get_candidat_db(candidat_id)
    if not candidat:
        candidat = {
            'id': candidat_id,
            'nom_artistique': f"Candidat #{candidat_id}",
            'prenom': '',
            'nom': '',
            'votes': 0,
            'votes_gratuits_bruts': 0,
            'votes_gratuits': 0,
            'votes_payants': 0,
            'reste_gratuit': 0,
            'pourcentage': 0.0,
            'pourcentage_aff': '0.0',
            'pourcentage_css': '0.0',
            'photo_url': '',
            'audio_titre': 'Extrait en cours de traitement',
            'audio_url': '',
            'etablissement': {'nom': 'Établissement scolaire / universitaire'},
            'commune': 'Abidjan',
            'ville': "Côte d'Ivoire",
        }

    vote_enregistre = None
    erreur_vote = None

    if request.method == 'POST':
        votant_nom = request.POST.get('votant_nom', '').strip()
        votant_email = request.POST.get('votant_email', '').strip()
        votant_telephone = request.POST.get('votant_telephone', '').strip()
        package_id = request.POST.get('package_id', 'pass_solo')
        montant_raw = request.POST.get('montant', '').strip()

        if package_id == 'pass_gratuit' or montant_raw == '0':
            vote_enregistre = enregistrer_vote_gratuit_db(
                votant_nom=votant_nom or "Supporter Gratuit",
                votant_email=votant_email,
                votant_telephone=votant_telephone,
                candidat_id=candidat_id,
            )
            # Recharge le candidat avec son nouveau pourcentage et compteur mis à jour
            candidat_maj = get_candidat_db(candidat_id)
            if candidat_maj:
                candidat = candidat_maj
        else:
            try:
                montant = int(montant_raw) if montant_raw else 500
            except ValueError:
                montant = 0

            if montant < 500:
                erreur_vote = "Le montant minimum pour un vote payant Wave est de 500 F."
            elif not votant_telephone:
                erreur_vote = "Veuillez indiquer le numéro de téléphone utilisé pour le paiement Wave."
            elif not votant_email:
                erreur_vote = "Veuillez renseigner votre adresse courriel pour recevoir la confirmation."
            else:
                voix = max(1, montant // 500)
                vote_enregistre = sauvegarder_vote_db(
                    votant_nom=votant_nom or "Supporter anonyme",
                    votant_email=votant_email,
                    votant_telephone=votant_telephone,
                    candidat_id=candidat_id,
                    montant=montant,
                    nb_voix=voix,
                    methode='Wave CI'
                )
                candidat_maj = get_candidat_db(candidat_id)
                if candidat_maj:
                    candidat = candidat_maj

    contexte = {
        'candidat': candidat,
        'vote_packages': VOTES_PACKAGES,
        'wave_pay_url': WAVE_PAY_URL,
        'vote_enregistre': vote_enregistre,
        'erreur_vote': erreur_vote,
    }
    return render(request, 'vote/index.html', contexte)


def classement(request):
    """Classement officiel (Leaderboard)."""
    candidats_tries = get_all_candidats_db(seulement_valides=True)

    contexte = {
        'candidats': candidats_tries,
        'categories': get_categories_db(),
    }
    return render(request, 'classement/index.html', contexte)


# ---------------------------------------------------------------------------
# 2. ESPACE CANDIDAT (SESSION RÉELLE)
# ---------------------------------------------------------------------------

def _get_candidat_connecte(request):
    """Récupère le candidat connecté en session."""
    cid = request.session.get('candidat_id')
    if not cid:
        return None
    return get_candidat_db(cid)


def espace_candidat(request):
    """Tableau de bord personnel du candidat connecté."""
    candidat = _get_candidat_connecte(request)
    if not candidat:
        return redirect('connexion')

    duels_candidat = [
        d for d in get_all_duels_db()
        if d.get('candidat1_id') == candidat['id'] or d.get('candidat2_id') == candidat['id']
    ]

    contexte = {
        'candidat': candidat,
        'notifications': get_all_annonces_db(),
        'stats': get_stats_db(),
        'duels': duels_candidat,
        'active_page': 'dashboard',
    }
    return render(request, 'espace_candidat/dashboard.html', contexte)


def candidat_profil(request):
    """Mise à jour du profil et photo de profil du candidat."""
    candidat = _get_candidat_connecte(request)
    if not candidat:
        return redirect('connexion')

    succes = False
    erreur_profil = None
    if request.method == 'POST':
        candidat, erreur_profil = mettre_a_jour_profil_db(
            candidat_id=candidat['id'],
            nom_artistique=request.POST.get('nom_artistique'),
            prenom=request.POST.get('prenom'),
            nom=request.POST.get('nom'),
            style=request.POST.get('style'),
            age=request.POST.get('age'),
            bio=request.POST.get('bio'),
            photo_fichier=request.FILES.get('photo_fichier'),
        )
        if not erreur_profil:
            succes = True

    contexte = {
        'candidat': candidat,
        'etablissements': get_etablissements_db(),
        'categories': get_categories_db(),
        'succes_profil': succes,
        'erreur_profil': erreur_profil,
        'active_page': 'profil',
    }
    return render(request, 'espace_candidat/profil.html', contexte)


def candidat_medias(request):
    """Dépôt de la vidéo et de l'extrait audio du candidat."""
    candidat = _get_candidat_connecte(request)
    if not candidat:
        return redirect('connexion')

    succes = False
    erreur_medias = None
    if request.method == 'POST':
        candidat, erreur_medias = mettre_a_jour_medias_db(
            candidat_id=candidat['id'],
            video_titre=request.POST.get('video_titre'),
            video_url=request.POST.get('video_url'),
            video_fichier=request.FILES.get('video_fichier'),
            audio_titre=request.POST.get('audio_titre'),
            audio_url=request.POST.get('audio_url'),
            audio_fichier=request.FILES.get('audio_fichier'),
        )
        if not erreur_medias:
            succes = True

    contexte = {
        'candidat': candidat,
        'succes_medias': succes,
        'erreur_medias': erreur_medias,
        'active_page': 'medias',
    }
    return render(request, 'espace_candidat/medias.html', contexte)


def servir_media_db(request, media_id):
    """Sert les fichiers vidéo et audio stockés en base avec support Range (mobile/Safari)."""
    media = MediaStocke.objects.filter(id=media_id).first()
    if not media:
        raise Http404("Média introuvable.")

    data = bytes(media.donnees)
    taille = len(data)
    range_header = request.META.get('HTTP_RANGE', '').strip()

    if range_header.startswith('bytes='):
        try:
            range_spec = range_header.replace('bytes=', '').split(',')[0]
            debut_str, fin_str = range_spec.split('-')
            debut = int(debut_str) if debut_str else 0
            fin = int(fin_str) if fin_str else taille - 1
            fin = min(fin, taille - 1)
            if debut > fin or debut >= taille:
                return HttpResponse(status=416)
            morceau = data[debut:fin + 1]
            resp = HttpResponse(morceau, status=206, content_type=media.content_type)
            resp['Content-Range'] = f'bytes {debut}-{fin}/{taille}'
            resp['Content-Length'] = str(len(morceau))
            resp['Accept-Ranges'] = 'bytes'
            return resp
        except (ValueError, IndexError):
            pass

    resp = HttpResponse(data, content_type=media.content_type)
    resp['Content-Length'] = str(taille)
    resp['Accept-Ranges'] = 'bytes'
    return resp


def candidat_duels_view(request):
    """Historique des confrontations du candidat."""
    candidat = _get_candidat_connecte(request)
    if not candidat:
        return redirect('connexion')

    duels_candidat = [
        d for d in get_all_duels_db()
        if d.get('candidat1_id') == candidat['id'] or d.get('candidat2_id') == candidat['id']
    ]
    contexte = {
        'candidat': candidat,
        'duels': duels_candidat,
        'active_page': 'duels',
    }
    return render(request, 'espace_candidat/duels.html', contexte)


def candidat_notifications(request):
    """Notifications officielles."""
    candidat = _get_candidat_connecte(request)
    if not candidat:
        return redirect('connexion')

    contexte = {
        'annonces': get_all_annonces_db(),
        'candidat': candidat,
        'active_page': 'notifications',
    }
    return render(request, 'espace_candidat/notifications.html', contexte)


# ---------------------------------------------------------------------------
# 3. PANNEAU ADMIN (ACCÈS SÉCURISÉ)
# ---------------------------------------------------------------------------

ADMIN_PASSWORD = 'adminrap_ec@le'


def admin_required(view_func):
    """Décorateur de sécurité pour l'espace administration."""
    @wraps(view_func)
    def _wrapped(request, *args, **kwargs):
        if not request.session.get('admin_logged_in'):
            return redirect(f"{reverse('admin_login')}?next={request.path}")
        return view_func(request, *args, **kwargs)
    return _wrapped


def admin_login(request):
    """Page d'authentification pour le comité d'organisation."""
    if request.session.get('admin_logged_in'):
        return redirect('admin_dashboard')

    erreur = None
    next_url = request.GET.get('next') or request.POST.get('next') or reverse('admin_dashboard')

    if request.method == 'POST':
        mot_de_passe = request.POST.get('mot_de_passe', '').strip()
        if mot_de_passe == ADMIN_PASSWORD:
            request.session['admin_logged_in'] = True
            return redirect(next_url)
        else:
            erreur = "Mot de passe administrateur incorrect. Veuillez vérifier votre saisie."

    contexte = {
        'erreur': erreur,
        'next_url': next_url,
    }
    return render(request, 'admin_panel/login.html', contexte)


def admin_logout(request):
    """Déconnexion sécurisée de la session administrateur."""
    if 'admin_logged_in' in request.session:
        del request.session['admin_logged_in']
    return redirect('admin_login')


@admin_required
def admin_dashboard(request):
    """Vue d'ensemble de l'administration."""
    contexte = {
        'stats': get_stats_db(),
        'candidats': get_all_candidats_db(),
        'duels': get_all_duels_db(),
        'phases': PHASES,
        'transactions': get_all_transactions_db(),
        'annonces': get_all_annonces_db(),
        'active_page': 'dashboard',
    }
    return render(request, 'admin_panel/dashboard.html', contexte)


@admin_required
def admin_candidats(request):
    """Gestion des candidats (lecture, ajout, validation/suspension, suppression)."""
    succes = None
    if request.method == 'POST':
        action = request.POST.get('action', 'ajouter')
        if action == 'supprimer':
            cid = request.POST.get('candidat_id')
            if cid:
                supprimer_candidat_db(cid)
                succes = "Candidat supprimé du registre."
        elif action == 'toggle_statut':
            cid = request.POST.get('candidat_id')
            if cid:
                toggle_statut_candidat_db(cid)
                succes = "Statut du candidat mis à jour."
        else:
            nom_artistique = request.POST.get('nom_artistique', '').strip()
            if nom_artistique:
                inscrire_candidat_db(
                    prenom=request.POST.get('prenom', ''),
                    nom=request.POST.get('nom', ''),
                    nom_artistique=nom_artistique,
                    email=request.POST.get('email', ''),
                    telephone=request.POST.get('telephone', ''),
                    categorie_id=request.POST.get('categorie') or None,
                    etablissement_id=request.POST.get('etablissement') or None,
                    style=request.POST.get('style', 'Freestyle'),
                    statut='valide',
                )
                succes = f"Le candidat « {nom_artistique} » a bien été enregistré."

    contexte = {
        'candidats': get_all_candidats_db(),
        'categories': get_categories_db(),
        'etablissements': get_etablissements_db(),
        'succes_ajout': succes,
        'active_page': 'candidats',
    }
    return render(request, 'admin_panel/candidats.html', contexte)


@admin_required
def admin_votes(request):
    """Journal de contrôle et de validation des votes par l'administration."""
    message_succes = request.GET.get('succes')
    contexte = {
        'votes': get_all_votes_db(),
        'stats': get_stats_db(),
        'message_succes': message_succes,
        'active_page': 'votes',
    }
    return render(request, 'admin_panel/votes.html', contexte)


@admin_required
def admin_valider_vote(request, vote_id):
    """Validation d'un vote après pointage du paiement Wave."""
    vote = get_vote_db(vote_id)
    if not vote:
        raise Http404("Vote introuvable.")

    succes, msg = valider_vote_db(vote_id)

    if succes:
        email_ok, email_msg = envoyer_confirmation_vote_brevo(
            votant_nom=vote.get('votant_nom'),
            votant_email=vote.get('votant_email'),
            candidat_nom=vote.get('candidat_nom'),
            nb_voix=vote.get('voix', 1),
            montant=vote.get('montant', 500),
            telephone=vote.get('votant_telephone'),
        )
        if email_ok:
            marquer_email_envoye_db(vote_id)
        texte_retour = f"Le vote #{vote_id} de {vote.get('votant_nom')} (+{vote.get('voix')} voix) a été validé ! {email_msg}"
    else:
        texte_retour = msg

    return redirect(f"{reverse('admin_votes')}?succes={texte_retour}")


@admin_required
def admin_duels(request):
    """Gestion et programmation réelle des duels."""
    succes = None
    erreur = None
    if request.method == 'POST':
        action = request.POST.get('action', 'creer')
        if action == 'supprimer':
            supprimer_duel_db(request.POST.get('duel_id'))
            succes = "Duel supprimé."
        elif action == 'statut':
            changer_statut_duel_db(request.POST.get('duel_id'), request.POST.get('statut'))
            succes = "Statut du duel mis à jour."
        else:
            duel, erreur = creer_duel_db(
                candidat1_id=request.POST.get('candidat1_id'),
                candidat2_id=request.POST.get('candidat2_id'),
                phase=request.POST.get('phase', 'Quarts de Finale'),
                titre=request.POST.get('titre', ''),
                temps_restant=request.POST.get('temps_restant', '02j 14h'),
                statut=request.POST.get('statut', 'en_cours'),
            )
            if duel:
                succes = f"Le duel « {duel['titre']} » a été programmé avec succès."

    contexte = {
        'duels': get_all_duels_db(),
        'phases': PHASES,
        'candidats': get_all_candidats_db(),
        'succes_duel': succes,
        'erreur_duel': erreur,
        'active_page': 'duels',
    }
    return render(request, 'admin_panel/duels.html', contexte)


@admin_required
def admin_transactions(request):
    """Suivi financier."""
    transactions = get_all_transactions_db()
    total_montant = sum(t.get('montant', 0) for t in transactions)
    contexte = {
        'transactions': transactions,
        'vote_packages': VOTES_PACKAGES,
        'total_montant': total_montant,
        'active_page': 'transactions',
    }
    return render(request, 'admin_panel/transactions.html', contexte)


@admin_required
def admin_annonces(request):
    """Gestion et publication réelle des annonces."""
    succes = None
    erreur = None
    if request.method == 'POST':
        action = request.POST.get('action', 'creer')
        if action == 'supprimer':
            supprimer_annonce_db(request.POST.get('annonce_id'))
            succes = "Annonce supprimée."
        else:
            annonce, erreur = creer_annonce_db(
                titre=request.POST.get('titre', ''),
                contenu=request.POST.get('contenu', ''),
                type_annonce=request.POST.get('type_annonce', 'info'),
            )
            if annonce:
                succes = f"L'annonce « {annonce.titre} » a été publiée."

    contexte = {
        'annonces': get_all_annonces_db(),
        'succes_annonce': succes,
        'erreur_annonce': erreur,
        'active_page': 'annonces',
    }
    return render(request, 'admin_panel/annonces.html', contexte)


@admin_required
def admin_parametres(request):
    """Paramètres généraux (bandeau défilant, intitulé de la compétition)."""
    succes = None
    if request.method == 'POST':
        sauvegarder_config_site_db(
            message_defilant=request.POST.get('message_defilant'),
            intitule_competition=request.POST.get('intitule_competition'),
        )
        succes = "Paramètres enregistrés et appliqués en direct sur tout le site."

    contexte = {
        'phases': PHASES,
        'stats': get_stats_db(),
        'config': get_config_site_db(),
        'succes_params': succes,
        'active_page': 'parametres',
    }
    return render(request, 'admin_panel/parametres.html', contexte)


# ---------------------------------------------------------------------------
# 4. AUTHENTIFICATION & INSCRIPTION CANDIDAT
# ---------------------------------------------------------------------------

def inscription(request):
    """Inscription réelle d'un candidat dans la base de données + ouverture de session."""
    erreur = None
    inscrit = None

    if request.method == 'POST':
        prenom = request.POST.get('prenom', '').strip()
        nom = request.POST.get('nom', '').strip()
        nom_artistique = request.POST.get('nom_artistique', '').strip()
        telephone = request.POST.get('telephone', '').strip()
        email = request.POST.get('email', '').strip()
        mot_de_passe = request.POST.get('mot_de_passe', '').strip()
        categorie_id = request.POST.get('categorie') or None
        etablissement_id = request.POST.get('etablissement') or None
        style = request.POST.get('style', 'Freestyle').strip()
        titre_morceau = request.POST.get('titre_morceau', '').strip()
        bio = request.POST.get('bio', '').strip()

        if not nom_artistique:
            erreur = "Veuillez renseigner votre nom d'artiste."
        elif not email and not telephone:
            erreur = "Veuillez renseigner votre adresse courriel ou numéro de téléphone."
        else:
            inscrit = inscrire_candidat_db(
                prenom=prenom,
                nom=nom,
                nom_artistique=nom_artistique,
                email=email,
                telephone=telephone,
                mot_de_passe=mot_de_passe,
                categorie_id=categorie_id,
                etablissement_id=etablissement_id,
                style=style,
                titre_morceau=titre_morceau,
                bio=bio,
                statut='valide',
            )
            # Connecte immédiatement le candidat dans sa session pour qu'il voie son profil
            request.session['candidat_id'] = inscrit['id']

    contexte = {
        'categories': get_categories_db(),
        'etablissements': get_etablissements_db(),
        'erreur': erreur,
        'inscrit': inscrit,
    }
    return render(request, 'auth/inscription.html', contexte)


def connexion(request):
    """Connexion réelle d'un candidat par e-mail ou téléphone + mot de passe."""
    erreur = None
    if request.method == 'POST':
        identifiant = request.POST.get('identifiant', '').strip()
        mot_de_passe = request.POST.get('mot_de_passe', '').strip()
        candidat = authentifier_candidat_db(identifiant, mot_de_passe)
        if candidat:
            request.session['candidat_id'] = candidat['id']
            return redirect('espace_candidat')
        erreur = "Identifiant ou mot de passe incorrect. Vérifiez votre e-mail / téléphone."

    contexte = {
        'erreur': erreur,
    }
    return render(request, 'auth/connexion.html', contexte)
