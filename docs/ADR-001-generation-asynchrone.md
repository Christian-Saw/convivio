# ADR-001 — Génération asynchrone des invitations (ARCH-01)

**Statut : accepté, implémentation différée.**
**Déclencheur : un envoi groupé > ~200 invitations, ou premier client agence à fort volume.**

## Contexte
La génération des images (Pillow) est synchrone dans la requête HTTP.
Un envoi groupé volumineux monopolise un worker gunicorn (3 au total)
et peut dépasser le timeout (120 s).

## Décision
File de tâches **RQ (Redis Queue)** — Redis est déjà dans la stack prod,
RQ est plus simple que Celery et suffisant :
1. `POST .../invitations/generer` crée un job et répond `202 {job_id}`.
2. Un conteneur `worker` (même image que le backend, commande `rq worker`)
   génère les images et les pousse dans le stockage.
3. `GET .../invitations/statut/<job_id>` → progression (n/total), le front
   affiche une barre et se met à jour par polling (5 s).

## Conséquences
- Nouveau service dans docker-compose.prod.yml (worker), même code, même image.
- L'UI d'envoi groupé (EnvoiGroupe.jsx) passe en mode « suivi de progression ».
- Jusqu'au déclencheur, le mode synchrone reste acceptable (volumes actuels).
