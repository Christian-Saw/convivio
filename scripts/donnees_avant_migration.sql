-- Données représentatives d'une base EN PRODUCTION, insérées AVANT de rejouer
-- les migrations récentes. C'est le seul test qui compte : une migration sur
-- base vide ne prouve presque rien (0001 fait un `create_all` depuis
-- models.py, donc elle n'exécute aucun ALTER).
--
-- Toutes les colonnes NOT NULL sans défaut sont renseignées explicitement.
INSERT INTO comptes (id, email, mot_de_passe_hash, nom, type,
                     abonnement_actif, stripe_customer_id,
                     stripe_subscription_id, jeton_version, cree_le)
VALUES ('c1', 'avant@migration.test', 'x', 'Avant', 'particulier',
        false, '', '', 0, now());

INSERT INTO evenements (
    id, compte_id, type, titre, sous_titre, nom_marie, nom_mariee,
    date_ceremonie, heure_ceremonie, lieu_ceremonie, heure_reception,
    lieu_reception, theme_id, police, langue, couleur_primaire,
    couleur_secondaire, texte_intro, texte_familles, message_verso,
    photo_offset, photo_zoom, cle_hmac, pin_orga, plan, devise,
    questions_rsvp, galerie_active, cagnotte_active, cagnotte_titre,
    cagnotte_message, cagnotte_objectif, gabarit_config, statut_paiement,
    quota_invites, cree_le, conservation_etendue, stats_archive)
VALUES ('e1', 'c1', 'mariage', 'Fete existante', '', 'Ibrahim', 'Awa',
        '2026-06-01', '15:00', 'Ouagadougou', '19:00',
        'Salle des fetes', 'classique', 'serif', 'fr', '#C9A96E',
        '#23190F', '', '', '',
        0, 1, 'abc', '0000', 'gratuit', 'XOF',
        '[]', true, true, 'Lune de miel',
        '', 0, '', 'impaye',
        25, now(), false, '');

INSERT INTO invites (id, evenement_id, code, nom, prenom, cote, accompagnants,
                     accompagnants_max, telephone, statut, rsvp_reponse,
                     rsvp_nb, rsvp_message, rsvp_extra)
VALUES ('i1', 'e1', 'CODE1', 'Traore', 'Awa', 'mariee', '[]',
        0, '+22670000000', 'confirme', 'present', 0, 'Bravo', '{}'),
       ('i2', 'e1', 'CODE2', 'Kabore', 'Moussa', 'marie', '[]',
        0, '+22670000001', 'en_attente', '', 0, '', '{}');

INSERT INTO arrivees (id, evenement_id, invite_id, heure_arrivee,
                      nb_presents, horodatage)
VALUES ('a1', 'e1', 'i1', '19:30', 1, now());

-- Une contribution d'AVANT le changement de politique : la plateforme
-- absorbait alors les frais et reversait le brut. Après migration, `frais`
-- doit valoir 0 — et c'est exact, pas un défaut de remplissage.
INSERT INTO contributions (id, evenement_id, donateur, message, montant,
                           devise, ref_externe, statut, cree_le)
VALUES ('k1', 'e1', 'Tonton', 'Felicitations', 5000, 'XOF', 'REF1',
        'reussi', now());
