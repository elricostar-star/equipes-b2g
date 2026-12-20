"""Décide si une collecte FFBB est utile maintenant.

Lancé en première étape du workflow GitHub. Il lit les données déjà publiées sur le site
(data.json) et répond « go=true » seulement dans ces cas :

  - lancement manuel ou modification du site : toujours ;
  - passage du matin (7 h, heure de Paris) : pour repérer les changements de programme ;
  - un match a fini depuis 1 à 4 h et n'a pas encore de score ;
  - un match de moins de 3 jours n'a toujours pas de score : rattrapage à 9 h, 13 h et 20 h ;
  - les données publiées ont plus de 24 h, ou sont illisibles.

Sinon « go=false » : on ne contacte pas la FFBB et le site reste tel quel.
Pour tester : python collecte/doit_collecter.py --fichier docs/data.json --maintenant 2026-12-12T15:05
"""
import argparse
import json
import os
import urllib.request
from datetime import datetime, timedelta, timezone
from zoneinfo import ZoneInfo

PARIS = ZoneInfo("Europe/Paris")
HEURE_MATIN = 7
HEURES_RATTRAPAGE = {9, 13, 20}
FIN_MATCH_MIN = timedelta(hours=1)     # un match dure environ 1 h 30 : le score arrive après
FIN_MATCH_MAX = timedelta(hours=4)
RATTRAPAGE_MAX = timedelta(days=3)
AGE_MAX = timedelta(hours=24)


def charger_donnees(fichier):
    if fichier:
        with open(fichier, encoding="utf-8") as f:
            return json.load(f)
    depot = os.environ["GITHUB_REPOSITORY"]
    proprietaire, nom = depot.split("/", 1)
    url = f"https://{proprietaire}.github.io/{nom}/data.json?t={int(datetime.now().timestamp())}"
    requete = urllib.request.Request(url, headers={"Cache-Control": "no-cache"})
    with urllib.request.urlopen(requete, timeout=20) as rep:
        return json.load(rep)


def decider(donnees, maintenant):
    """Renvoie (faut_collecter, raison). `maintenant` : heure de Paris, sans fuseau."""
    if maintenant.hour == HEURE_MATIN:
        return True, "passage du matin (changements de programme)"

    genere = datetime.fromisoformat(donnees["genere_le"])
    age = datetime.now(timezone.utc) - genere if genere.tzinfo else None
    if age is not None and age > AGE_MAX:
        return True, f"données publiées depuis plus de 24 h ({int(age.total_seconds() // 3600)} h)"

    sans_score_recent, sans_score_ancien = 0, 0
    for equipe in donnees.get("equipes", []):
        for m in equipe.get("matchs", []):
            if m.get("joue") or not m.get("date"):
                continue
            ecoule = maintenant - datetime.fromisoformat(m["date"])
            if FIN_MATCH_MIN <= ecoule <= FIN_MATCH_MAX:
                sans_score_recent += 1
            elif FIN_MATCH_MAX < ecoule <= RATTRAPAGE_MAX:
                sans_score_ancien += 1
    if sans_score_recent:
        return True, f"{sans_score_recent} match(s) terminé(s) depuis 1 à 4 h sans score"
    if sans_score_ancien and maintenant.hour in HEURES_RATTRAPAGE:
        return True, f"rattrapage : {sans_score_ancien} match(s) récent(s) toujours sans score"
    return False, "aucun match à surveiller pour l'instant"


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--fichier")
    parser.add_argument("--maintenant")
    args = parser.parse_args()

    maintenant = (
        datetime.fromisoformat(args.maintenant)
        if args.maintenant
        else datetime.now(PARIS).replace(tzinfo=None)
    )
    if os.environ.get("EVENT_NAME", "schedule") != "schedule":
        go, raison = True, "lancement manuel ou modification du site"
    else:
        try:
            go, raison = decider(charger_donnees(args.fichier), maintenant)
        except Exception as exc:  # noqa: BLE001 - en cas de doute, on collecte
            go, raison = True, f"données publiées illisibles ({exc})"

    print(f"[{maintenant:%d/%m %H:%M} Paris] collecte {'OUI' if go else 'non'} : {raison}")
    sortie = os.environ.get("GITHUB_OUTPUT")
    if sortie:
        with open(sortie, "a", encoding="utf-8") as f:
            f.write(f"go={'true' if go else 'false'}\n")


if __name__ == "__main__":
    main()
