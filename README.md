# Horaire 1COS3 — abonnement iCal

Abonnement personnel à l'horaire Celcat du groupe **1COS3** (HE Léonard de Vinci), pour le Calendrier de l'iPhone.

- Trois fois par jour, une tâche GitHub Actions lit l'horaire public du groupe sur horaire.vinci.be et met à jour `1cos3.ics`.
- Chaque cours a une alerte 10 minutes avant. Les cours annulés sont marqués « Annulé » et n'ont pas d'alerte.
- Aucun identifiant n'est utilisé. Les noms d'enseignants ne sont pas recopiés.
- Gratuit : dépôt public, minutes GitHub Actions gratuites pour les dépôts publics, aucun moyen de paiement.
- Non officiel : si l'école change son site ou ajoute une connexion, la mise à jour s'arrête (le dernier fichier reste en place).

## S'abonner sur iPhone

Toucher ce lien depuis l'iPhone, puis « S'abonner » :

`webcal://raw.githubusercontent.com/ardedi-pixel/horaire-1cos3/main/1cos3.ics`

Dans les détails de l'abonnement, désactiver « Supprimer les alertes » pour garder les alertes avant les cours.
Mise à jour : Réglages › Apps › Calendrier › Comptes › Nouvelles données › « Toutes les heures ».

## État

`status.json` indique la dernière exécution, le nombre de cours et l'éventuelle erreur.

## Arrêter

Onglet Actions › « Mise à jour de l'horaire » › Disable workflow, ou supprimer le dépôt. Côté iPhone : supprimer l'abonnement dans Calendrier.
