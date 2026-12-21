#!/usr/bin/env python3
"""Contrôle hebdomadaire automatique du site hypnosejoffrey.fr.

Vérifie, sur le site EN LIGNE :
  1. que chaque page du sitemap répond (HTTP 200) ;
  2. que les liens internes des pages ne sont ni morts (href="#")
     ni cassés (page cible en erreur) ;
  3. que les images du dépôt ne dépassent pas 300 Ko.

Écrit un rapport Markdown dans rapport-controle.md et termine
avec un code de sortie 1 si au moins un problème est détecté.
Bibliothèque standard uniquement.
"""
import os
import re
import sys
import urllib.request
import urllib.error
import xml.etree.ElementTree as ET

BASE = "https://www.hypnosejoffrey.fr"
POIDS_MAX = 300_000  # octets
UA = {"User-Agent": "ControleSiteHypnoseJoffrey/1.0"}


def fetch(url, method="GET"):
    req = urllib.request.Request(url, headers=UA, method=method)
    try:
        with urllib.request.urlopen(req, timeout=20) as r:
            return r.status, r.read().decode("utf-8", "ignore")
    except urllib.error.HTTPError as e:
        return e.code, ""
    except Exception:
        return None, ""


def urls_du_sitemap():
    try:
        tree = ET.parse("sitemap.xml")
        ns = {"sm": "http://www.sitemaps.org/schemas/sitemap/0.9"}
        return [e.text.strip() for e in tree.getroot().findall(".//sm:loc", ns)]
    except Exception:
        return [BASE + "/"]


def liens_internes(html, page_url):
    """Retourne (liens à vérifier, liens morts '#')."""
    a_verifier, morts = set(), []
    for tag in re.findall(r"<a\b[^>]*>", html, flags=re.I):
        m = re.search(r'href\s*=\s*"([^"]*)"', tag, flags=re.I)
        if not m:
            continue
        href = m.group(1).strip()
        if (href == "#" or href == "") and "onclick" not in tag:
            morts.append(href or "(vide)")
            continue
        if href == "":
            continue  # bouton d'action (panneau de paiement), pas un lien
        if href.startswith(("mailto:", "tel:", "javascript:", "#")):
            continue
        # Résolution en URL absolue
        if href.startswith("http"):
            url = href
        elif href.startswith("/"):
            url = BASE + href
        else:
            base_dir = page_url.rsplit("/", 1)[0] + "/"
            url = base_dir + href
            # Normalisation des ../
            while "/../" in url:
                avant, apres = url.split("/../", 1)
                url = avant.rsplit("/", 1)[0] + "/" + apres
        url = url.split("#")[0]
        if url.startswith(BASE):
            a_verifier.add(url)
    return a_verifier, morts


def main():
    problemes = []
    pages = urls_du_sitemap()
    print(f"{len(pages)} pages à contrôler.")

    # 1. Pages qui répondent + collecte des liens
    tous_liens = {}
    for url in pages:
        status, html = fetch(url)
        if status != 200:
            problemes.append(f"Page en erreur (HTTP {status}) : {url}")
            continue
        liens, morts = liens_internes(html, url)
        for href in morts:
            problemes.append(f"Lien mort (href=\"{href}\") dans {url}")
        for lien in liens:
            tous_liens.setdefault(lien, []).append(url)

    # 2. Liens internes cassés
    for lien in sorted(tous_liens):
        if lien in pages:
            continue  # déjà vérifiée à l'étape 1
        status, _ = fetch(lien, method="HEAD")
        if status is None or status >= 400:
            status, _ = fetch(lien)
        if status is None or status >= 400:
            sources = ", ".join(sorted(set(tous_liens[lien]))[:3])
            problemes.append(f"Lien cassé (HTTP {status}) : {lien} — présent dans : {sources}")

    # 3. Poids des images du dépôt
    for racine, _dirs, fichiers in os.walk("images"):
        for nom in fichiers:
            chemin = os.path.join(racine, nom)
            poids = os.path.getsize(chemin)
            if poids > POIDS_MAX:
                problemes.append(f"Image trop lourde : {chemin} ({poids // 1024} Ko)")

    # Rapport
    lignes = ["# Contrôle hebdomadaire du site", ""]
    if problemes:
        lignes.append(f"**{len(problemes)} problème(s) détecté(s) :**")
        lignes += [f"- {p}" for p in problemes]
    else:
        lignes.append("Aucun problème détecté : toutes les pages répondent, "
                      "aucun lien mort ou cassé, aucune image trop lourde.")
    rapport = "\n".join(lignes) + "\n"
    with open("rapport-controle.md", "w", encoding="utf-8") as f:
        f.write(rapport)
    print(rapport)
    return 1 if problemes else 0


if __name__ == "__main__":
    sys.exit(main())
