-- Schema PostgreSQL de reference (multi-tenant).
-- Genere normalement par SQLAlchemy (db.init_db()) ; fourni ici pour
-- documentation, revue et creation manuelle eventuelle.

CREATE TABLE IF NOT EXISTS comptes (
    id                 VARCHAR(32) PRIMARY KEY,
    email              VARCHAR(255) UNIQUE NOT NULL,
    mot_de_passe_hash  VARCHAR(255) NOT NULL,
    nom                VARCHAR(255) DEFAULT '',
    type               VARCHAR(20)  DEFAULT 'particulier',
    cree_le            TIMESTAMPTZ  DEFAULT now()
);

CREATE TABLE IF NOT EXISTS evenements (
    id               VARCHAR(32) PRIMARY KEY,
    compte_id        VARCHAR(32) NOT NULL REFERENCES comptes(id) ON DELETE CASCADE,
    nom_marie        VARCHAR(120) DEFAULT '',
    nom_mariee       VARCHAR(120) DEFAULT '',
    date_ceremonie   VARCHAR(20)  DEFAULT '',
    heure_ceremonie  VARCHAR(10)  DEFAULT '',
    lieu_ceremonie   VARCHAR(255) DEFAULT '',
    lieu_reception   VARCHAR(255) DEFAULT '',
    theme_id         VARCHAR(50)  DEFAULT 'classique',
    cle_hmac         VARCHAR(64)  NOT NULL,        -- cle UNIQUE par evenement
    pin_orga         VARCHAR(10)  DEFAULT '0000',
    plan             VARCHAR(20)  DEFAULT 'gratuit',
    statut_paiement  VARCHAR(20)  DEFAULT 'impaye',
    quota_invites    INTEGER      DEFAULT 25,
    cree_le          TIMESTAMPTZ  DEFAULT now()
);
CREATE INDEX IF NOT EXISTS ix_evenements_compte ON evenements(compte_id);

CREATE TABLE IF NOT EXISTS invites (
    id            VARCHAR(32) PRIMARY KEY,
    evenement_id  VARCHAR(32) NOT NULL REFERENCES evenements(id) ON DELETE CASCADE,
    code          VARCHAR(40) NOT NULL,
    nom           VARCHAR(120) NOT NULL,
    prenom        VARCHAR(120) DEFAULT '',
    cote          VARCHAR(20)  DEFAULT '',
    accompagnants TEXT         DEFAULT '[]',
    telephone     VARCHAR(40)  DEFAULT '',
    statut        VARCHAR(20)  DEFAULT 'en_attente',
    CONSTRAINT uq_invite_event_code UNIQUE (evenement_id, code)
);
CREATE INDEX IF NOT EXISTS ix_invites_evenement ON invites(evenement_id);

CREATE TABLE IF NOT EXISTS arrivees (
    id             VARCHAR(32) PRIMARY KEY,
    evenement_id   VARCHAR(32) NOT NULL REFERENCES evenements(id) ON DELETE CASCADE,
    invite_id      VARCHAR(32) NOT NULL REFERENCES invites(id) ON DELETE CASCADE,
    heure_arrivee  VARCHAR(10) DEFAULT '',
    horodatage     TIMESTAMPTZ DEFAULT now()
);
CREATE INDEX IF NOT EXISTS ix_arrivees_evenement ON arrivees(evenement_id);

CREATE TABLE IF NOT EXISTS paiements (
    id            VARCHAR(32) PRIMARY KEY,
    evenement_id  VARCHAR(32) NOT NULL REFERENCES evenements(id) ON DELETE CASCADE,
    montant       NUMERIC(12,2) DEFAULT 0,
    devise        VARCHAR(10)  DEFAULT 'XOF',
    moyen         VARCHAR(20)  DEFAULT 'mobile_money',
    ref_externe   VARCHAR(120) DEFAULT '',
    statut        VARCHAR(20)  DEFAULT 'en_attente',
    cree_le       TIMESTAMPTZ  DEFAULT now()
);
CREATE INDEX IF NOT EXISTS ix_paiements_evenement ON paiements(evenement_id);
CREATE INDEX IF NOT EXISTS ix_paiements_ref ON paiements(ref_externe);
