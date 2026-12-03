# Image de sauvegarde (profil compose `backup`, docs/ARCHITECTURE.md § 13.4).
# Base = image pgvector du profil postgres : pg_dump de la même version majeure (17) que le serveur.
# restic est copié depuis son image officielle (binaire statique), version exacte.
FROM restic/restic:0.18.1 AS restic

FROM pgvector/pgvector:0.8.7-pg17
RUN apt-get update \
    && apt-get install -y --no-install-recommends sqlite3 \
    && rm -rf /var/lib/apt/lists/*
COPY --from=restic /usr/bin/restic /usr/local/bin/restic
COPY sauvegarde.sh test-restauration.sh /backup/
RUN chmod +x /backup/*.sh
ENTRYPOINT ["/backup/sauvegarde.sh"]
