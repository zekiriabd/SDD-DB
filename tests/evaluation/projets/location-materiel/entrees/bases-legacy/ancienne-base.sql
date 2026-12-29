-- Ancienne base du loueur (exemple fictif), structure seule
CREATE TABLE client (
    id serial PRIMARY KEY,
    code character varying(10) NOT NULL UNIQUE,
    raison_sociale character varying(100) NOT NULL,
    telephone character varying(20) NOT NULL,
    remarque text
);

CREATE TABLE location (
    numero character varying(12) PRIMARY KEY,
    client_id integer NOT NULL REFERENCES client (id),
    depart date NOT NULL,
    retour_prevu date NOT NULL,
    CONSTRAINT ck_dates CHECK (retour_prevu >= depart)
);

CREATE TABLE parametre (
    cle character varying(30),
    valeur character varying(200)
);
