-- Ramène le schéma à l'état d'AVANT nos ajouts (révision 0021), pour que la
-- remontée exécute réellement les ALTER TABLE de 0022 à 0029.
--
-- Pourquoi c'est nécessaire
-- -------------------------
-- `0001_initial` fait `Base.metadata.create_all()` : il construit le schéma
-- d'AUJOURD'HUI depuis models.py. Une migration « à partir de zéro » crée donc
-- directement toutes les colonnes récentes et n'exécute JAMAIS les ALTER de
-- 0022 à 0029. Autrement dit : « les 29 migrations passent sur une base vide »
-- ne prouve presque rien sur ce qui arrivera en production.
--
-- Ce script retire ce que nos migrations sont censées ajouter, remet le
-- compteur à 0021, et laisse les données en place. La remontée qui suit est
-- alors le vrai test.

-- 0022 — la parole des absents
ALTER TABLE invites DROP COLUMN IF EXISTS benediction;
ALTER TABLE invites DROP COLUMN IF EXISTS benediction_masquee;

-- 0023 — aux couleurs des tiens
ALTER TABLE evenements DROP COLUMN IF EXISTS cotes_config;
ALTER TABLE invites    DROP COLUMN IF EXISTS pagne_confirme;

-- 0024 — le trousseau
DROP TABLE IF EXISTS cles_porte;
ALTER TABLE arrivees DROP COLUMN IF EXISTS cle_id;

-- 0025 — fuseau horaire
ALTER TABLE evenements DROP COLUMN IF EXISTS fuseau;

-- 0026 — « À ton tour »
DROP TABLE IF EXISTS dons;
ALTER TABLE comptes DROP COLUMN IF EXISTS don_recu_id;

-- 0027 — le carton d'honneur
DROP TABLE IF EXISTS commandes_carton;

-- 0028 — livraison professionnelle
DROP TABLE IF EXISTS livraisons_pro;

-- 0029 — frais de cagnotte
ALTER TABLE evenements    DROP COLUMN IF EXISTS cagnotte_frais_donateur;
ALTER TABLE contributions DROP COLUMN IF EXISTS frais;
ALTER TABLE contributions DROP COLUMN IF EXISTS frais_donateur;

-- 0030 — adresse de livraison et expédition du livre photo (13 colonnes)
ALTER TABLE print_orders DROP COLUMN IF EXISTS dest_nom;
ALTER TABLE print_orders DROP COLUMN IF EXISTS dest_ligne1;
ALTER TABLE print_orders DROP COLUMN IF EXISTS dest_ligne2;
ALTER TABLE print_orders DROP COLUMN IF EXISTS dest_ville;
ALTER TABLE print_orders DROP COLUMN IF EXISTS dest_region;
ALTER TABLE print_orders DROP COLUMN IF EXISTS dest_code_postal;
ALTER TABLE print_orders DROP COLUMN IF EXISTS dest_pays;
ALTER TABLE print_orders DROP COLUMN IF EXISTS dest_email;
ALTER TABLE print_orders DROP COLUMN IF EXISTS dest_telephone;
ALTER TABLE print_orders DROP COLUMN IF EXISTS expedition_uid;
ALTER TABLE print_orders DROP COLUMN IF EXISTS expedition_nom;
ALTER TABLE print_orders DROP COLUMN IF EXISTS expedition_cout;
ALTER TABLE print_orders DROP COLUMN IF EXISTS echec_partenaire;

-- 0031 — signalement d'une photo par les invités
DROP TABLE IF EXISTS signalements;

-- 0032 — mode d'admission à la porte (SCAN-01)
ALTER TABLE arrivees DROP COLUMN IF EXISTS mode_admission;

-- 0033 — le document de carte du studio (ADR-004)
ALTER TABLE evenements DROP COLUMN IF EXISTS carte_doc;
ALTER TABLE evenements DROP COLUMN IF EXISTS carte_maj_le;

-- 0034 — d'où la carte est partie (structure et habillage)
ALTER TABLE evenements DROP COLUMN IF EXISTS carte_structure;
ALTER TABLE evenements DROP COLUMN IF EXISTS carte_habillage;

UPDATE alembic_version SET version_num = '0021_consentement_impression';
