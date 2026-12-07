#!/usr/bin/env python3
"""Cherche les clubs sur la FFBB et affiche leurs identifiants.

Usage :
    python collecte/trouver_clubs.py goncelin
    python collecte/trouver_clubs.py belledonne

Recopie ensuite les identifiants voulus dans clubs.json.
"""
import sys

from ffbb_data_client import FFBBDataClient


def main() -> None:
    termes = sys.argv[1:] or ["goncelin", "belledonne"]
    client = FFBBDataClient.create()
    for terme in termes:
        print(f"\n=== Recherche : {terme} ===")
        res = client.search_organismes(terme, limit=15)
        hits = getattr(res, "hits", None) or []
        if not hits:
            print("  (aucun résultat)")
        for h in hits:
            nom = getattr(h, "nom", "?")
            ville = getattr(h, "commune", None) or getattr(h, "ville", None) or ""
            code = getattr(h, "code", "") or ""
            print(f"  id={getattr(h, 'id', '?'):<8} {nom}  {ville}  {code}")


if __name__ == "__main__":
    main()
