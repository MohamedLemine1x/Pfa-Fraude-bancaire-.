"""Captures d'ecran du dashboard pour le rapport.

Prerequis : l'API (port 8010) et Streamlit (port 8501) demarres, avec des
donnees (reelles, ou de demonstration via `python src/seed_demo.py`), et :

    pip install playwright        # utilise le Chrome installe sur la machine

Usage :

    python scripts/captures_rapport.py                      # toutes les pages
    python scripts/captures_rapport.py fig-alertes --sortie figures

Chaque page est ouverte dans une session neuve, authentifiee par un jeton de
remise de session : le meme mecanisme que la connexion React -> Streamlit. Les
images font 2880 px de large (fenetre de 1440 px, densite 2), comme celles du
rapport LaTeX, et portent le nom attendu par celui-ci.
"""
from __future__ import annotations

import argparse
import sys
import time
from pathlib import Path

import requests

RACINE = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(RACINE))
from src.db.user_store import mot_de_passe_amorce  # noqa: E402

API, ST = "http://localhost:8010", "http://localhost:8501"

# nom du fichier -> (utilisateur, chemin Streamlit, hauteur de fenetre)
PAGES = {
    "fig-dashboard":     ("analyst", "/",             1384),
    "fig-transactions":  ("analyst", "/Transactions", 1180),
    "fig-alertes":       ("analyst", "/Alertes",      1180),
    "fig-graphe":        ("analyst", "/Graphe",       1160),
    "fig-assistant":     ("analyst", "/Assistant",    1000),
    "fig-espace-client": ("client",  "/Mes_Alertes",  1100),
    "fig-pilotage":      ("responsable", "/Pilotage", 1180),
    "fig-accueil-admin": ("mohamed", "/",             1100),
    "fig-ia-metrics":    ("analyst", "/IA_Metrics",   1100),
}


def jeton_remise(user: str) -> str:
    """Connexion a l'API puis jeton de remise de session pour Streamlit."""
    s = requests.Session()
    csrf = s.get(f"{API}/api/csrf-token").json()["csrf_token"]
    r = s.post(f"{API}/api/auth/login", headers={"X-CSRF-Token": csrf},
               json={"username": user, "password": mot_de_passe_amorce(user)})
    r.raise_for_status()
    acces = r.json()["access_token"]
    csrf = s.get(f"{API}/api/csrf-token").json()["csrf_token"]  # renouvele a la connexion
    r = s.post(f"{API}/api/auth/handoff",
               headers={"X-CSRF-Token": csrf, "Authorization": f"Bearer {acces}"})
    r.raise_for_status()
    return r.json()["handoff_token"]


def attendre_rendu(page) -> None:
    """Streamlit rend en plusieurs passes : barre laterale, calculs, polices."""
    page.wait_for_function("document.body.innerText.includes('FraudScore')", timeout=90000)
    for _ in range(120):
        if page.locator("[data-testid='stStatusWidget']").count() == 0:
            break
        time.sleep(0.5)
    page.evaluate("document.fonts.ready")
    time.sleep(6)


def main() -> None:
    p = argparse.ArgumentParser(description="Captures d'ecran du dashboard pour le rapport")
    p.add_argument("pages", nargs="*", help=f"pages a capturer parmi {', '.join(PAGES)} (defaut : toutes)")
    p.add_argument("--sortie", default="captures", help="dossier des images (defaut : captures)")
    args = p.parse_args()
    inconnues = [n for n in args.pages if n not in PAGES]
    if inconnues:
        p.error(f"page(s) inconnue(s) : {', '.join(inconnues)}")

    from playwright.sync_api import sync_playwright

    sortie = Path(args.sortie)
    sortie.mkdir(parents=True, exist_ok=True)
    with sync_playwright() as pw:
        nav = pw.chromium.launch(channel="chrome")
        for nom in args.pages or list(PAGES):
            user, chemin, hauteur = PAGES[nom]
            ctx = nav.new_context(viewport={"width": 1440, "height": hauteur},
                                  device_scale_factor=2, locale="fr-FR")
            page = ctx.new_page()
            page.goto(f"{ST}{chemin}?t={jeton_remise(user)}", wait_until="networkidle")
            attendre_rendu(page)
            if nom == "fig-assistant":
                # Explication d'une alerte : contexte Alerte, puis question rapide.
                page.get_by_text("Alerte", exact=True).first.click()
                time.sleep(4)
                page.get_by_role("button", name="Facteurs de risque de cette alerte").first.click()
                time.sleep(7)
            page.screenshot(path=str(sortie / f"{nom}.png"))
            print(nom, "->", sortie / f"{nom}.png")
            ctx.close()
        nav.close()


if __name__ == "__main__":
    main()
