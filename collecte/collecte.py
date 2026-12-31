"""Récupère calendriers, résultats et classements des équipes des clubs
listés dans clubs.json et écrit docs/data.json (lu par l'appli).

Usage :
    pip install -r collecte/requirements.txt
    python collecte/collecte.py
"""
from __future__ import annotations

import json
import re
import sys
import time
import unicodedata
from datetime import datetime, timedelta, timezone
from zoneinfo import ZoneInfo
from pathlib import Path

import httpx
from ffbb_data_client import FFBBDataClient

RACINE = Path(__file__).resolve().parent.parent
CONFIG = RACINE / "clubs.json"
SORTIE = RACINE / "docs" / "data.json"
LOGOS = RACINE / "docs" / "logos"
URL_ASSETS = "https://api.ffbb.com/assets/"
PAUSE = 0.6  # secondes entre deux appels, pour rester discret avec l'API


def norm(texte) -> str:
    """Majuscules sans accents ni ponctuation, pour comparer des noms."""
    s = unicodedata.normalize("NFD", str(texte or ""))
    s = "".join(c for c in s if unicodedata.category(c) != "Mn")
    return " ".join("".join(c if c.isalnum() else " " for c in s).upper().split())


def lire(obj, *noms, defaut=None):
    """Premier attribut (ou clé) non vide parmi `noms`."""
    for n in noms:
        v = obj.get(n) if isinstance(obj, dict) else getattr(obj, n, None)
        if v not in (None, "", "None"):
            return v
    return defaut


def entier(v):
    try:
        return int(str(v).strip())
    except (TypeError, ValueError):
        return None


def contient_mot_cle(nom, mots_cles) -> bool:
    n = norm(nom)
    return any(norm(m) in n for m in mots_cles)


def couleur_valide(v):
    """Accepte « #1a2b3c » ou « 1a2b3c », renvoie « #1a2b3c » (ou None)."""
    m = re.fullmatch(r"#?([0-9a-fA-F]{6})", str(v or "").strip())
    return "#" + m.group(1).lower() if m else None


def recuperer_embleme(client, club):
    """Télécharge l'emblème du club depuis la FFBB.
    Renvoie (chemin relatif pour l'appli, couleur dominante donnée par la FFBB), ou (None, None)."""
    try:
        organisme = client.get_organisme(int(club["id"]))
        logo = getattr(organisme, "logo", None)
        if not logo or not getattr(logo, "id", None):
            print("  (pas d'emblème enregistré à la FFBB pour ce club)")
            return None, None
        couleur = couleur_valide(getattr(logo, "gradient_color", None))
        rep = httpx.get(
            URL_ASSETS + str(logo.id),
            headers={
                "Referer": "https://competitions.ffbb.com/",
                "Origin": "https://competitions.ffbb.com",
                "User-Agent": "Mozilla/5.0",
            },
            timeout=20,
            follow_redirects=True,
        )
        rep.raise_for_status()
        type_mime = rep.headers.get("content-type", "").split(";")[0].strip().lower()
        ext = {"image/png": "png", "image/jpeg": "jpg", "image/webp": "webp", "image/svg+xml": "svg"}.get(type_mime)
        if not ext:
            print(f"  ! emblème ignoré (type d'image inattendu : {type_mime})", file=sys.stderr)
            return None, couleur
        LOGOS.mkdir(parents=True, exist_ok=True)
        nom_fichier = f"{club['id']}.{ext}"
        (LOGOS / nom_fichier).write_bytes(rep.content)
        print(f"  emblème enregistré : logos/{nom_fichier}")
        return f"logos/{nom_fichier}", couleur
    except Exception as exc:  # noqa: BLE001
        print(f"  ! emblème indisponible : {exc}", file=sys.stderr)
        return None, None


def saisons_actives(client) -> set[str]:
    try:
        return {str(s.id) for s in (client.get_saisons() or [])}
    except Exception as exc:  # noqa: BLE001
        print(f"  ! saisons actives indisponibles ({exc}), pas de filtre", file=sys.stderr)
        return set()


def equipes_du_club(client, club_id, actives):
    engagements = client.get_equipes(int(club_id)) or []
    gardes = []
    for e in engagements:
        comp = getattr(e, "idCompetition", None)
        nom_comp = getattr(comp, "nom", None) or "?"
        poule = getattr(e, "idPoule", None)
        if not poule or not getattr(poule, "id", None):
            print(f"  - ignorée (pas encore de poule à la FFBB) : {nom_comp}")
            continue
        saison = getattr(comp, "saison", None)
        saison_id = str(getattr(saison, "id", "")) if saison else ""
        if actives and saison_id and saison_id not in actives:
            print(f"  - ignorée (saison non active) : {nom_comp}")
            continue
        gardes.append(e)
    return gardes


def classement_json(poule, engagement_id, mots_cles):
    lignes, nom_equipe = [], None
    for r in sorted(poule.classements or [], key=lambda r: r.position or 999):
        eng = r.id_engagement
        eng_id = str(lire(eng, "id", defaut=eng if isinstance(eng, str) else ""))
        nom = lire(r, "organisme_nom", "organisme_nom_simple") or lire(eng, "nom", defaut="?")
        a_nous = eng_id == str(engagement_id)
        lignes.append(
            {
                "position": r.position,
                "equipe": nom,
                "points": r.points,
                "joues": r.match_joues,
                "gagnes": r.gagnes,
                "perdus": r.perdus,
                "pour": r.paniers_marques,
                "contre": r.paniers_encaisses,
                "diff": r.difference,
                "hors_classement": bool(r.hors_classement),
                "nous": a_nous,
            }
        )
        if a_nous:
            nom_equipe = nom
    if not any(l["nous"] for l in lignes):  # repli : reconnaissance par mots-clés
        for l in lignes:
            if contient_mot_cle(l["equipe"], mots_cles):
                l["nous"] = True
                nom_equipe = nom_equipe or l["equipe"]
    return lignes, nom_equipe


def matchs_json(poule, nom_equipe, mots_cles):
    tous = []
    for m in poule.rencontres or []:
        d = m.date_rencontre
        date_connue = d and d.year > 1971
        s1, s2 = entier(m.resultatEquipe1), entier(m.resultatEquipe2)
        tous.append(
            {
                "id": str(m.id),
                "journee": entier(m.numeroJournee),
                "date": d.strftime("%Y-%m-%dT%H:%M") if date_connue else None,
                "heure_connue": bool(date_connue and (d.hour or d.minute)),
                "domicile": m.nomEquipe1,
                "exterieur": m.nomEquipe2,
                "score_dom": s1,
                "score_ext": s2,
                "joue": bool(m.joue) and s1 is not None and s2 is not None,
            }
        )
    exacts = [m for m in tous if nom_equipe and nom_equipe in (m["domicile"], m["exterieur"])]
    if exacts:
        return exacts
    return [m for m in tous if contient_mot_cle(m["domicile"], mots_cles)
            or contient_mot_cle(m["exterieur"], mots_cles)]


def completer_resultats(client, matchs):
    """Pour les matchs passés encore sans score dans la poule, consulte la fiche du match :
    elle est parfois à jour avant la liste de la poule."""
    maintenant = datetime.now(ZoneInfo("Europe/Paris")).replace(tzinfo=None)
    recuperes = 0
    for m in matchs:
        if m["joue"] or not m["date"] or not m.get("id"):
            continue
        if datetime.fromisoformat(m["date"]) > maintenant - timedelta(hours=1):
            continue
        time.sleep(PAUSE)
        try:
            fiche = client.get_rencontre(m["id"])
        except Exception as exc:  # noqa: BLE001
            print(f"  ! fiche du match {m['id']} indisponible : {exc}", file=sys.stderr)
            continue
        if not fiche:
            continue
        s1, s2 = entier(fiche.resultatEquipe1), entier(fiche.resultatEquipe2)
        if s1 is None or s2 is None:
            continue
        if fiche.joue or fiche.validee or (s1 + s2) > 0:
            m["score_dom"], m["score_ext"], m["joue"] = s1, s2, True
            recuperes += 1
            print(f"    score récupéré via la fiche du match : {m['domicile']} {s1}-{s2} {m['exterieur']}")
    return recuperes


def main() -> int:
    config = json.loads(CONFIG.read_text(encoding="utf-8"))
    client = FFBBDataClient.create()
    actives = saisons_actives(client)
    equipes, erreurs, clubs_info = [], [], []

    for club in config["clubs"]:
        mots = club.get("mots_cles") or [club["nom"]]
        print(f"Club {club['nom']} (id {club['id']})")
        embleme, couleur_auto = recuperer_embleme(client, club)
        couleur = couleur_valide(club.get("couleur")) or couleur_auto
        clubs_info.append({"nom": club["nom"], "couleur": couleur, "logo": embleme})
        try:
            engagements = equipes_du_club(client, club["id"], actives)
        except Exception as exc:  # noqa: BLE001
            erreurs.append(f"{club['nom']} : {exc}")
            print(f"  ! équipes introuvables : {exc}", file=sys.stderr)
            continue

        for e in engagements:
            comp = getattr(e, "idCompetition", None)
            poule_id = e.idPoule.id
            time.sleep(PAUSE)
            try:
                poule = client.get_poule(int(poule_id))
            except Exception as exc:  # noqa: BLE001
                erreurs.append(f"poule {poule_id} : {exc}")
                continue
            if not poule:
                erreurs.append(f"poule {poule_id} : vide")
                continue
            classement, nom_equipe = classement_json(poule, e.id, mots)
            matchs = matchs_json(poule, nom_equipe, mots)
            completer_resultats(client, matchs)
            equipes.append(
                {
                    "id": str(e.id),
                    "club": club["nom"],
                    "couleur": couleur,
                    "logo": embleme,
                    "competition": getattr(comp, "nom", None) or "Compétition",
                    "sexe": getattr(comp, "sexe", None),
                    "numero_equipe": getattr(e, "numeroEquipe", None),
                    "poule": poule.nom,
                    "nom_equipe": nom_equipe,
                    "classement": classement,
                    "matchs": sorted(matchs, key=lambda m: (m["date"] or "9999", m["journee"] or 0)),
                }
            )
            print(f"  + {getattr(comp, 'nom', '?')} / {poule.nom} : {len(matchs)} matchs, {len(classement)} équipes au classement")

    equipes.sort(key=lambda t: (t["club"], t["competition"], str(t["numero_equipe"] or "")))
    sortie = {
        "genere_le": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "clubs": clubs_info,
        "equipes": equipes,
        "erreurs": erreurs,
    }

    if not equipes:
        print("Aucune équipe récupérée : data.json n'est pas modifié.", file=sys.stderr)
        return 1
    SORTIE.parent.mkdir(parents=True, exist_ok=True)
    SORTIE.write_text(json.dumps(sortie, ensure_ascii=False, indent=1), encoding="utf-8")
    print(f"OK : {len(equipes)} équipes écrites dans {SORTIE}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
