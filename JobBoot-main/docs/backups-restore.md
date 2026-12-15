# Sauvegardes PostgreSQL — chiffrement et restauration

## Ce que fait le service `db-backup`

Toutes les 24 h, `pg_dump -Fc` vers `./backups/jobboot_<date>.dump`.
Si `BACKUP_ENCRYPTION_KEY` est défini (et `openssl` présent dans l'image),
le dump est chiffré en **AES-256-CBC (OpenSSL, PBKDF2 + sel)** puis le clair
est supprimé : il reste `jobboot_<date>.dump.enc`. Rétention : 14 jours.

> En production, définissez toujours `BACKUP_ENCRYPTION_KEY` (longue phrase
> aléatoire, stockée dans un gestionnaire de secrets — **jamais** dans git).
> Perdre cette clé = perdre les sauvegardes chiffrées.

## Restaurer

```bash
# 1) Déchiffrer (si .enc)
openssl enc -d -aes-256-cbc -pbkdf2 -pass env:BACKUP_ENCRYPTION_KEY \
  -in backups/jobboot_2026-12-20_030000.dump.enc \
  -out /tmp/jobboot_restore.dump

# 2) Restaurer dans Postgres (compose arrêté ou base cible dédiée)
docker compose stop backend celery celery-scraper celery-beat
docker compose exec db psql -U jobboot -d jobboot -c "DROP DATABASE jobboot;" \
  2>/dev/null || true
# (alternative douce : pg_restore --clean sur la base existante)
docker compose exec -T db pg_restore -U jobboot -d jobboot --clean --if-exists \
  < /tmp/jobboot_restore.dump

# 3) Redémarrer
docker compose up -d
curl http://localhost:8000/api/health/ready
```

## Exercice de restauration (trimestriel)

1. Prendre le dernier dump, le déchiffrer, le restaurer dans une base
   jetable (`createdb restore_test` dans le conteneur db).
2. Vérifier : `SELECT count(*) FROM users;` + `GET /api/health/ready`.
3. Noter l'exercice (date + résultat) dans ce fichier ou le runbook d'équipe.
4. Supprimer la base jetable.

Un backup jamais restauré n'est pas un backup.
