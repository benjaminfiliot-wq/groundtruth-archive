-- Exécuté une seule fois, à l'initialisation du volume, dans la base POSTGRES_DB.
-- Active pgvector pour la table gt_vectors (docs/ARCHITECTURE.md § 13.1).
CREATE EXTENSION IF NOT EXISTS vector;
