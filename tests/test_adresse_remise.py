"""Adresse de remise du code : stockage, migration, amorcage (section 36).

Le registre est ouvert sur une base temporaire : la suite ne touche jamais
`data/security.db`, donc jamais un compte du depot.
"""

from __future__ import annotations

import sqlite3

import pytest

from src.db import user_store as U
from src.db.user_store import UserStore


def _hacher(mot_de_passe: str) -> str:
    """Empreinte factice : ces tests portent sur le stockage, pas sur bcrypt."""
    return f"hache:{mot_de_passe}"


@pytest.fixture
def base(tmp_path, monkeypatch):
    """Une base neuve, et un `.env` temporaire pour l'amorcage."""
    env = tmp_path / ".env"
    env.write_text("")
    monkeypatch.setattr(U, "_ENV", env)
    for profil in U.PROFILS_INITIAUX:
        monkeypatch.delenv(U._variable(profil["username"]), raising=False)
        monkeypatch.delenv(U._variable_email(profil["username"]), raising=False)
    return tmp_path / "security.db"


# ── Schema ──────────────────────────────────────────────────

def test_une_base_neuve_porte_la_colonne(base):
    store = UserStore(base, hacher=_hacher)
    assert "email" in store.get("client")


def test_la_migration_ajoute_la_colonne_a_une_base_existante(base, monkeypatch):
    """Le cas reel : la base de developpement precede la fonctionnalite."""
    # Une base telle qu'elle etait avant : table `users` sans `email`, et
    # `user_version` a 1, posee par la migration de SecurityStore.
    with sqlite3.connect(base) as conn:
        conn.executescript("""
            CREATE TABLE users (
                username      TEXT PRIMARY KEY,
                password_hash TEXT NOT NULL,
                role          TEXT NOT NULL,
                account       TEXT DEFAULT '',
                analyst_name  TEXT DEFAULT '',
                active        INTEGER DEFAULT 1,
                created_at    REAL,
                updated_at    REAL
            );
            INSERT INTO users VALUES ('ancien', 'empreinte', 'client', 'C1', '', 1, 0, 0);
            PRAGMA user_version = 1;
        """)

    store = UserStore(base, hacher=_hacher)

    compte = store.get("ancien")
    assert compte["email"] == "", "la colonne doit exister et valoir vide"
    assert compte["password_hash"] == "empreinte", "le compte doit survivre"
    with sqlite3.connect(base) as conn:
        assert conn.execute("PRAGMA user_version").fetchone()[0] == 2


def test_la_migration_ne_se_rejoue_pas(base):
    """Deux ouvertures de suite : `ADD COLUMN` echouerait a la seconde."""
    UserStore(base, hacher=_hacher)
    store = UserStore(base, hacher=_hacher)
    assert "email" in store.get("client")


# ── Amorcage ────────────────────────────────────────────────

def test_l_adresse_est_amorcee_depuis_l_environnement(base, monkeypatch):
    monkeypatch.setenv("FRAUDSCORE_EMAIL_CLIENT", "client@example.com")
    store = UserStore(base, hacher=_hacher)
    assert store.get("client")["email"] == "client@example.com"


def test_une_adresse_absente_n_est_pas_inventee(base):
    """On ne peut pas generer une boite aux lettres, contrairement a un mot
    de passe : le compte reste sans adresse."""
    store = UserStore(base, hacher=_hacher)
    assert store.get("client")["email"] == ""
    assert "FRAUDSCORE_EMAIL" not in U._ENV.read_text()


def test_l_amorcage_lit_aussi_le_fichier_env(base):
    U._ENV.write_text("FRAUDSCORE_EMAIL_CLIENT=depuis.env@example.com\n")
    store = UserStore(base, hacher=_hacher)
    assert store.get("client")["email"] == "depuis.env@example.com"


def test_l_amorcage_n_ecrase_jamais_une_adresse_enregistree(base, monkeypatch):
    """Meme invariant que pour le mot de passe : `.env` cree un compte absent,
    il ne redefinit pas un compte existant au redemarrage suivant."""
    monkeypatch.setenv("FRAUDSCORE_EMAIL_CLIENT", "initiale@example.com")
    UserStore(base, hacher=_hacher).set_email("client", "choisie@example.com")

    store = UserStore(base, hacher=_hacher)
    assert store.get("client")["email"] == "choisie@example.com"


# ── Ecriture ────────────────────────────────────────────────

def test_set_email_pose_et_retire_l_adresse(base):
    store = UserStore(base, hacher=_hacher)

    assert store.set_email("client", "  client@example.com  ")
    assert store.get("client")["email"] == "client@example.com"

    assert store.set_email("client", "")
    assert store.get("client")["email"] == ""


def test_set_email_sur_un_compte_inconnu_ne_cree_rien(base):
    store = UserStore(base, hacher=_hacher)
    assert not store.set_email("fantome", "x@example.com")
    assert store.get("fantome") is None


def test_create_accepte_une_adresse(base):
    store = UserStore(base, hacher=_hacher)
    store.create("nouveau", "empreinte", "client", account="C9",
                 email="nouveau@example.com")
    assert store.get("nouveau")["email"] == "nouveau@example.com"


# ── Commande `python -m src.definir_email` ───────────────────
#
# `.env` n'amorce une adresse qu'a la creation d'un compte absent : les comptes
# de demonstration existent deja, et la variable resterait sans effet sur eux.
# Cette commande est donc le seul moyen de poser l'adresse d'un compte en place.
# Le registre est double : aucun compte du depot n'est modifie.

class RegistreFactice(dict):
    """Surface de `RegistreUtilisateurs` utilisee par la commande."""

    def get(self, username, defaut=None):
        return dict.get(self, username, defaut)


@pytest.fixture
def commande(monkeypatch):
    """La commande, branchee sur un registre en memoire."""
    from src.api import security
    from src import definir_email

    comptes = RegistreFactice({
        "client": {"role": "client", "active": True, "email": ""},
        "analyst": {"role": "analyst", "active": True, "email": ""},
    })
    monkeypatch.setattr(security, "_USERS", comptes)

    def set_user_email(username, email):
        if email and not security.adresse_plausible(email):
            return False
        if username not in comptes:
            return False
        comptes[username]["email"] = email
        return True

    monkeypatch.setattr(security, "set_user_email", set_user_email)
    return definir_email, comptes


def test_la_commande_pose_l_adresse(commande, capsys):
    definir_email, comptes = commande

    assert definir_email.main(["client", "client@example.com"]) == 0
    assert comptes["client"]["email"] == "client@example.com"
    assert "client@example.com" in capsys.readouterr().out


def test_la_commande_retire_l_adresse(commande):
    definir_email, comptes = commande
    comptes["client"]["email"] = "client@example.com"

    assert definir_email.main(["client", "--retirer"]) == 0
    assert comptes["client"]["email"] == ""


def test_la_commande_refuse_une_adresse_malformee(commande, capsys):
    definir_email, comptes = commande

    assert definir_email.main(["client", "pas-une-adresse"]) == 1
    assert comptes["client"]["email"] == ""
    assert "refusee" in capsys.readouterr().err


def test_la_commande_refuse_un_role_non_eligible(commande, capsys):
    """Enregistrer une adresse sur un compte qui ne peut pas recevoir de code
    laisserait croire que la reinitialisation en libre-service lui est ouverte."""
    definir_email, comptes = commande

    assert definir_email.main(["analyst", "analyst@example.com"]) == 1
    assert comptes["analyst"]["email"] == ""
    assert "ne recoit pas de code" in capsys.readouterr().err


def test_la_commande_refuse_un_compte_inconnu(commande, capsys):
    definir_email, _ = commande

    assert definir_email.main(["fantome", "x@example.com"]) == 1
    assert "inconnu" in capsys.readouterr().err


def test_sans_argument_la_commande_affiche_l_etat(commande, capsys):
    definir_email, comptes = commande
    comptes["client"]["email"] = "client@example.com"

    assert definir_email.main([]) == 0
    sortie = capsys.readouterr().out
    assert "client@example.com" in sortie
    # L'analyste n'est pas concerne : il passe par l'ecran Supervision.
    assert "Supervision" in sortie
