# Basket Grésivaudan : résultats et classements sur téléphone

Appli web installable (PWA) qui affiche les résultats, prochains matchs et classements des équipes de
Basket Goncelin Grésivaudan et de l'Entente Belledonne Grésivaudan, à partir des données de la FFBB.

```
collecte/collecte.py  →  docs/data.json  →  docs/index.html (l'appli)
   (GitHub Actions)                           (GitHub Pages)
```

## Mise en route

1. **Trouver les identifiants des clubs**
   ```
   pip install -r collecte/requirements.txt
   python collecte/trouver_clubs.py goncelin
   python collecte/trouver_clubs.py belledonne
   ```
   Recopie les `id` voulus dans `clubs.json` (remplace les `0`). Si l'entente a plusieurs identifiants
   ou si ses équipes sont rattachées à un autre club, ajoute une entrée par identifiant.
2. **Tester la collecte**
   ```
   python collecte/collecte.py
   ```
   Le fichier `docs/data.json` est créé. Ouvre-le : les équipes des deux clubs doivent y figurer.
3. **Publier**
   - Crée un dépôt GitHub et envoie-y ce dossier.
   - Settings → Pages → Source : « Deploy from a branch », branche `main`, dossier `/docs`.
   - Onglet Actions → « Mise à jour des résultats » → Run workflow, pour la première collecte.
4. **Installer sur le téléphone** : ouvre l'adresse GitHub Pages, puis « Ajouter à l'écran d'accueil ».

## Mises à jour automatiques
Le workflow `.github/workflows/maj-donnees.yml` relance la collecte toutes les 2 h du vendredi au dimanche
et une fois par jour en semaine. Modifie les lignes `cron` pour changer le rythme.

## Si la collecte échoue sur GitHub
La FFBB peut bloquer certaines adresses de serveurs. Dans ce cas, lance `collecte.py` depuis ton ordinateur
(ou un mini-serveur chez toi) et envoie `docs/data.json` sur GitHub. L'appli, elle, n'a besoin de rien d'autre.

## Limites à connaître
- La collecte s'appuie sur une API FFBB **non officielle** et la bibliothèque `ffbb-data-client`.
  Elle peut cesser de fonctionner si la FFBB modifie son système ; `pip install -U ffbb-data-client` règle
  souvent le problème.
- Les équipes d'une entente sont repérées par leur identifiant d'engagement, puis par les mots-clés de `clubs.json`.
