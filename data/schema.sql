-- ConnectPath database schema (SQLite now, written to stay PostgreSQL-ready).
--
-- Portability notes:
--   * We assign explicit integer ids in the seed data, so no AUTOINCREMENT /
--     SERIAL is needed and these CREATE statements work on SQLite and Postgres.
--   * Connections are stored UNDIRECTED, once per pair, with person_a_id <
--     person_b_id enforced by a CHECK. The graph engine expands each row into
--     both directions when it builds the adjacency list.
--   * Edge "cost" (11 - strength) is NOT stored; it is computed in the engine so
--     the cost rule can change without touching the data.

CREATE TABLE IF NOT EXISTS companies (
    id   INTEGER PRIMARY KEY,
    name TEXT NOT NULL UNIQUE
);

CREATE TABLE IF NOT EXISTS people (
    id         INTEGER PRIMARY KEY,
    name       TEXT NOT NULL,
    title      TEXT,                         -- job title, e.g. 'AI Engineer' (NULL = the searching user)
    company_id INTEGER REFERENCES companies(id)
);

CREATE TABLE IF NOT EXISTS connections (
    id          INTEGER PRIMARY KEY,
    person_a_id INTEGER NOT NULL REFERENCES people(id),
    person_b_id INTEGER NOT NULL REFERENCES people(id),
    strength    INTEGER NOT NULL CHECK (strength BETWEEN 1 AND 10),
    UNIQUE (person_a_id, person_b_id),
    CHECK (person_a_id < person_b_id)        -- undirected: store each pair once
);

CREATE INDEX IF NOT EXISTS idx_people_company ON people (company_id);
CREATE INDEX IF NOT EXISTS idx_conn_a         ON connections (person_a_id);
CREATE INDEX IF NOT EXISTS idx_conn_b         ON connections (person_b_id);
