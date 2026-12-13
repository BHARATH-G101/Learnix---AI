-- Learnix AI - PostgreSQL initialisation.
-- Run once on a new database (docker-compose mounts this automatically).
-- Tables are created by the application on start-up (SQLAlchemy metadata.create_all).

CREATE EXTENSION IF NOT EXISTS vector;

-- Manual setup example (outside Docker), as a superuser:
--   CREATE USER learnix WITH PASSWORD 'choose-a-strong-password';
--   CREATE DATABASE learnix OWNER learnix;
--   \c learnix
--   CREATE EXTENSION IF NOT EXISTS vector;
-- then set DATABASE_URL=postgresql+psycopg://learnix:<password>@localhost:5432/learnix
