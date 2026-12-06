from django.contrib import admin
from .models import Categorie, Etablissement, Candidat, Vote, Duel, Transaction, Annonce, MediaStocke, ConfigurationSite


@admin.register(Categorie)
class CategorieAdmin(admin.ModelAdmin):
    list_display = ('id', 'nom', 'slug')
    prepopulated_fields = {'slug': ('nom',)}


@admin.register(Etablissement)
class EtablissementAdmin(admin.ModelAdmin):
    list_display = ('id', 'nom', 'commune', 'ville', 'categorie')
    list_filter = ('categorie', 'ville')
    search_fields = ('nom', 'commune')


@admin.register(Candidat)
class CandidatAdmin(admin.ModelAdmin):
    list_display = ('id', 'nom_artistique', 'prenom', 'nom', 'email', 'telephone', 'etablissement', 'categorie', 'votes', 'statut', 'date_inscription')
    list_filter = ('statut', 'categorie')
    search_fields = ('nom_artistique', 'prenom', 'nom', 'email', 'telephone')


@admin.register(Vote)
class VoteAdmin(admin.ModelAdmin):
    list_display = ('id', 'votant_nom', 'votant_telephone', 'votant_email', 'candidat_nom', 'montant', 'voix', 'statut', 'date_creation')
    list_filter = ('statut', 'methode')
    search_fields = ('votant_nom', 'votant_telephone', 'votant_email', 'candidat_nom')


@admin.register(Duel)
class DuelAdmin(admin.ModelAdmin):
    list_display = ('id', 'titre', 'candidat1', 'candidat2', 'phase', 'votes1', 'votes2', 'statut')
    list_filter = ('statut', 'phase')


@admin.register(Transaction)
class TransactionAdmin(admin.ModelAdmin):
    list_display = ('reference', 'candidat_nom', 'operateur', 'telephone', 'montant', 'date')
    list_filter = ('operateur',)


@admin.register(Annonce)
class AnnonceAdmin(admin.ModelAdmin):
    list_display = ('id', 'titre', 'type_annonce', 'date')


@admin.register(MediaStocke)
class MediaStockeAdmin(admin.ModelAdmin):
    list_display = ('id', 'candidat', 'type_media', 'nom_fichier', 'content_type', 'date_ajout')
    list_filter = ('type_media',)


@admin.register(ConfigurationSite)
class ConfigurationSiteAdmin(admin.ModelAdmin):
    list_display = ('id', 'intitule_competition', 'message_defilant', 'date_maj')
