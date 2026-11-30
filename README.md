# Application Streamlit — Projet Data Collection

## Fichiers
- `app.py` : application Streamlit.
- `requirements.txt` : dépendances Python.
- `packages.txt` : paquets système nécessaires à Chromium pour Selenium sur Streamlit Community Cloud.
- `data/` : dossier de stockage local SQLite (créé automatiquement).

## Lancer localement
1. Installer Python.
2. Dans le terminal du dossier :
   ```bash
   pip install -r requirements.txt
   streamlit run app.py
   ```

## Déployer sur Streamlit Community Cloud
1. Déposer tous les fichiers de ce dossier dans un dépôt GitHub.
2. Ouvrir https://share.streamlit.io/
3. Connecter GitHub et choisir le dépôt.
4. Indiquer `app.py` comme fichier principal.
5. Cliquer sur Deploy.

## Données requises pour les parties no-code et dashboard
- Dans « Données brutes Web Scraper », importer le CSV exporté par l'extension Web Scraper, sans le nettoyer.
- Dans « Dashboard nettoyé », importer le CSV nettoyé produit par le scraping Selenium.
- Dans « Évaluation », saisir les URL réelles des formulaires KoboToolbox et Google Forms.

## Limites à vérifier avant la remise
- Les sélecteurs et champs extraits sur Gaaraas doivent être vérifiés sur le site réel : la structure HTML peut changer et certains champs peuvent ne pas être présents.
- Le CSV brut Web Scraper et les CSV nettoyés ne sont pas inclus, car ils doivent être tes propres exports issus des travaux demandés.
- Les fichiers SQLite locaux sur Streamlit Community Cloud ne constituent pas un stockage persistant garanti lors des redémarrages/redéploiements. Pour une persistance durable, il faudra connecter une base distante.
- Le lien de déploiement n'est créé qu'après publication du dépôt sur Streamlit Community Cloud.
