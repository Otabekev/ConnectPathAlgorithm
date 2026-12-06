CREATE TABLE IF NOT EXISTS profiles (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    name TEXT NOT NULL,
    company TEXT,
    position TEXT,
    profile_url TEXT UNIQUE
);
CREATE TABLE IF NOT EXISTS identities (
    dataset TEXT NOT NULL,
    external_id TEXT NOT NULL,
    person_id INTEGER NOT NULL REFERENCES profiles(id) ON DELETE CASCADE,
    PRIMARY KEY (dataset, external_id)
);
CREATE TABLE IF NOT EXISTS relationships (
    source INTEGER NOT NULL REFERENCES profiles(id) ON DELETE CASCADE,
    target INTEGER NOT NULL REFERENCES profiles(id) ON DELETE CASCADE,
    strength INTEGER NOT NULL CHECK (strength BETWEEN 1 AND 10),
    estimated INTEGER NOT NULL CHECK (estimated IN (0, 1)),
    PRIMARY KEY (source, target),
    CHECK (source < target)
);
CREATE INDEX IF NOT EXISTS personal_relationship_target ON relationships(target);
CREATE TABLE IF NOT EXISTS evidence (
    source INTEGER NOT NULL,
    target INTEGER NOT NULL,
    origin TEXT NOT NULL,
    connected_on TEXT,
    PRIMARY KEY (source, target, origin),
    FOREIGN KEY (source, target) REFERENCES relationships(source, target) ON DELETE CASCADE
);
CREATE TABLE IF NOT EXISTS evidence_contributors (
    source INTEGER NOT NULL,
    target INTEGER NOT NULL,
    origin TEXT NOT NULL,
    owner_id INTEGER NOT NULL REFERENCES profiles(id) ON DELETE CASCADE,
    PRIMARY KEY (source, target, origin, owner_id),
    FOREIGN KEY (source, target, origin) REFERENCES evidence(source, target, origin) ON DELETE CASCADE,
    CHECK (owner_id = source OR owner_id = target)
);
CREATE TABLE IF NOT EXISTS settings (
    singleton INTEGER PRIMARY KEY CHECK (singleton = 1),
    owner_id INTEGER REFERENCES profiles(id) ON DELETE SET NULL,
    revision INTEGER NOT NULL DEFAULT 0
);
INSERT OR IGNORE INTO settings(singleton) VALUES (1);
CREATE TABLE IF NOT EXISTS shareable_connections (
    url TEXT PRIMARY KEY,
    name TEXT NOT NULL,
    company TEXT,
    position TEXT
);
CREATE TABLE IF NOT EXISTS share_version (
    singleton INTEGER PRIMARY KEY CHECK (singleton = 1),
    version INTEGER NOT NULL
);
INSERT OR IGNORE INTO share_version VALUES (1, 0);
CREATE TABLE IF NOT EXISTS fork_sync (
    request_id INTEGER PRIMARY KEY,
    version INTEGER NOT NULL,
    hub_id INTEGER REFERENCES profiles(id) ON DELETE SET NULL,
    connection_count INTEGER NOT NULL,
    synced_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
);
CREATE TABLE IF NOT EXISTS fork_only_profiles (
    person_id INTEGER PRIMARY KEY REFERENCES profiles(id) ON DELETE CASCADE
);
CREATE TABLE IF NOT EXISTS fork_profile_details (
    request_id INTEGER NOT NULL,
    person_id INTEGER NOT NULL REFERENCES profiles(id) ON DELETE CASCADE,
    name TEXT NOT NULL,
    company TEXT,
    position TEXT,
    PRIMARY KEY (request_id, person_id)
);
CREATE INDEX IF NOT EXISTS fork_profile_person ON fork_profile_details(person_id);
CREATE TABLE IF NOT EXISTS fork_provenance_initialized (
    id INTEGER PRIMARY KEY CHECK (id = 1)
);
CREATE TABLE IF NOT EXISTS linkedin_import_rows (
    owner_id INTEGER NOT NULL REFERENCES profiles(id) ON DELETE CASCADE,
    file_digest TEXT NOT NULL,
    row_key TEXT NOT NULL,
    person_id INTEGER NOT NULL REFERENCES profiles(id) ON DELETE CASCADE,
    PRIMARY KEY (owner_id, file_digest, row_key)
);
CREATE TABLE IF NOT EXISTS linkedin_import_only_profiles (
    person_id INTEGER PRIMARY KEY REFERENCES profiles(id) ON DELETE CASCADE
);
CREATE TABLE IF NOT EXISTS linkedin_import_provenance_initialized (
    id INTEGER PRIMARY KEY CHECK (id = 1)
);
