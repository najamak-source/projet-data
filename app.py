import re
import sqlite3
import time
from pathlib import Path
from urllib.parse import urljoin

import pandas as pd
import plotly.express as px
import streamlit as st
from selenium import webdriver
from selenium.webdriver.chrome.options import Options
from selenium.webdriver.common.by import By
from selenium.common.exceptions import WebDriverException

# ------------------------------------------------------------
# Configuration générale
# ------------------------------------------------------------
st.set_page_config(
    page_title="Data Collection — Dashboard",
    page_icon="📊",
    layout="wide"
)

DOSSIER_DATA = Path("data")
DOSSIER_DATA.mkdir(exist_ok=True)
BASE_SQL = Path("data/collecte.db")

URL_BOOKS = "https://books.toscrape.com/catalogue/page-{}.html"
URL_GAARAAS = "https://www.gaaraas.com/fr/users/dakar-auto?page={}"

st.title("📊 Application Data Collection")
st.caption("Web scraping • Nettoyage • Analyse • Évaluation")

# ------------------------------------------------------------
# Fonctions communes
# ------------------------------------------------------------
def creer_driver():
    """Démarre Chrome en mode headless pour le serveur Streamlit."""
    options = Options()
    options.add_argument("--headless=new")
    options.add_argument("--no-sandbox")
    options.add_argument("--disable-dev-shm-usage")
    options.add_argument("--disable-gpu")
    options.add_argument("--window-size=1920,1080")
    options.add_argument("--disable-blink-features=AutomationControlled")

    # Chemin Chromium installé par packages.txt sur Streamlit Cloud.
    for chemin in ["/usr/bin/chromium", "/usr/bin/chromium-browser"]:
        if Path(chemin).exists():
            options.binary_location = chemin
            break

    return webdriver.Chrome(options=options)


def texte_element(parent, selecteur, defaut=""):
    """Récupère le texte d'un élément sans interrompre le scraping."""
    try:
        return parent.find_element(By.CSS_SELECTOR, selecteur).text.strip()
    except Exception:
        return defaut


def nettoyer_livres(df):
    """Nettoyage des données Books to Scrape."""
    if df.empty:
        return df

    df = df.copy()
    for col in ["title", "availability", "rating", "description", "category",
                "product_link", "tax"]:
        if col in df.columns:
            df[col] = df[col].astype("string").str.strip()

    for col in ["price", "tax", "number_reviews", "products_per_page"]:
        if col in df.columns:
            df[col] = pd.to_numeric(
                df[col].astype("string").str.replace(r"[^0-9.,]", "", regex=True)
                .str.replace(",", ".", regex=False),
                errors="coerce"
            )

    if "product_link" in df.columns:
        df = df.drop_duplicates(subset=["product_link"], keep="first")
    else:
        df = df.drop_duplicates()

    return df.reset_index(drop=True)


def nettoyer_gaaraas(df):
    """Nettoyage des données automobiles Gaaraas."""
    if df.empty:
        return df

    df = df.copy()
    for col in ["marque", "modele", "boite_vitesses", "region", "url_annonce"]:
        if col in df.columns:
            df[col] = df[col].astype("string").str.strip()

    for col in ["annee", "prix", "kilometrage"]:
        if col in df.columns:
            df[col] = pd.to_numeric(
                df[col].astype("string").str.replace(r"[^0-9]", "", regex=True),
                errors="coerce"
            )

    if "url_annonce" in df.columns:
        df = df.drop_duplicates(subset=["url_annonce"], keep="first")
    else:
        df = df.drop_duplicates()

    return df.reset_index(drop=True)


def enregistrer_sql(df, table):
    """Enregistre un DataFrame dans une table SQLite."""
    if df.empty:
        return
    with sqlite3.connect(BASE_SQL) as connexion:
        df.to_sql(table, connexion, if_exists="replace", index=False)


def lire_csv_charge(fichier):
    """Lit un CSV avec quelques encodages et séparateurs courants."""
    if fichier is None:
        return pd.DataFrame()
    contenu = fichier.getvalue()
    from io import BytesIO
    try:
        return pd.read_csv(BytesIO(contenu), sep=None, engine="python", encoding="utf-8-sig")
    except UnicodeDecodeError:
        return pd.read_csv(BytesIO(contenu), sep=None, engine="python", encoding="latin-1")


# ------------------------------------------------------------
# Scraping Books to Scrape avec Selenium uniquement
# ------------------------------------------------------------
def scraper_books(nombre_pages):
    driver = creer_driver()
    lignes = []

    try:
        for numero_page in range(1, nombre_pages + 1):
            driver.get(URL_BOOKS.format(numero_page))
            time.sleep(0.4)

            produits = driver.find_elements(By.CSS_SELECTOR, "article.product_pod")
            nombre_produits = len(produits)

            liens = []
            for produit in produits:
                try:
                    lien = produit.find_element(By.CSS_SELECTOR, "h3 a").get_attribute("href")
                    liens.append(lien)
                except Exception:
                    continue

            # Ouvrir chaque fiche pour récupérer les champs détaillés.
            for lien in liens:
                driver.get(lien)
                time.sleep(0.15)

                titre = texte_element(driver, "div.product_main h1")
                prix_texte = texte_element(driver, "p.price_color")
                disponibilite = texte_element(driver, "p.instock")
                note = ""
                try:
                    classes = driver.find_element(
                        By.CSS_SELECTOR, "div.product_main p.star-rating"
                    ).get_attribute("class")
                    note = classes.replace("star-rating", "").strip()
                except Exception:
                    pass

                description = ""
                try:
                    description = driver.find_element(
                        By.CSS_SELECTOR, "#product_description + p"
                    ).text.strip()
                except Exception:
                    pass

                categorie = ""
                try:
                    categorie = driver.find_elements(
                        By.CSS_SELECTOR, "ul.breadcrumb li a"
                    )[-1].text.strip()
                except Exception:
                    pass

                tax = ""
                reviews = ""
                try:
                    lignes_table = driver.find_elements(
                        By.CSS_SELECTOR, "table.table-striped tr"
                    )
                    for ligne in lignes_table:
                        cellules = ligne.find_elements(By.TAG_NAME, "td")
                        entete = texte_element(ligne, "th").lower()
                        valeur = cellules[0].text.strip() if cellules else ""
                        if "tax" in entete:
                            tax = valeur
                        elif "number of reviews" in entete:
                            reviews = valeur
                except Exception:
                    pass

                lignes.append({
                    "title": titre,
                    "price": prix_texte,
                    "availability": disponibilite,
                    "products_per_page": nombre_produits,
                    "rating": note,
                    "number_reviews": reviews,
                    "description": description,
                    "category": categorie,
                    "tax": tax,
                    "product_link": lien,
                    "page": numero_page
                })

        return pd.DataFrame(lignes)
    finally:
        driver.quit()


# ------------------------------------------------------------
# Scraping Gaaraas avec Selenium
# ------------------------------------------------------------
def extraire_valeur_libelle(driver, libelles):
    """Recherche une valeur associée à un libellé visible sur la fiche."""
    elements = driver.find_elements(By.XPATH, "//*[self::li or self::div or self::span or self::p]")
    for element in elements:
        try:
            texte = re.sub(r"\s+", " ", element.text).strip()
            if not texte or len(texte) > 180:
                continue
            for libelle in libelles:
                if texte.lower().startswith(libelle.lower()):
                    valeur = texte[len(libelle):].strip(" :\t-")
                    if valeur:
                        return valeur
        except Exception:
            continue
    return ""


def scraper_gaaraas(nombre_pages):
    driver = creer_driver()
    annonces = []
    try:
        for numero_page in range(1, nombre_pages + 1):
            driver.get(URL_GAARAAS.format(numero_page))
            time.sleep(1.2)

            elements = driver.find_elements(
                By.XPATH, "//a[contains(@href, '/fr/vehicle_listings/annonce-')]"
            )
            urls = []
            for element in elements:
                href = element.get_attribute("href")
                if href and href not in urls:
                    urls.append(href)

            # Arrêt si la page ne contient aucune annonce.
            if not urls:
                if numero_page == 1:
                    st.warning("Aucun lien d'annonce détecté sur la première page Gaaraas. "
                               "La structure du site ou ses sélecteurs doivent être vérifiés.")
                break

            for url in urls:
                driver.get(url)
                time.sleep(0.6)

                texte_page = driver.find_element(By.TAG_NAME, "body").text
                titre = texte_page.splitlines()[0].strip() if texte_page.splitlines() else ""

                marque = extraire_valeur_libelle(driver, ["Marque", "Brand"])
                modele = extraire_valeur_libelle(driver, ["Modèle", "Modele", "Model"])
                annee = extraire_valeur_libelle(driver, ["Année", "Annee", "Year"])
                prix = extraire_valeur_libelle(driver, ["Prix", "Price"])
                kilometrage = extraire_valeur_libelle(driver, ["Kilométrage", "Kilometrage", "Mileage"])
                boite = extraire_valeur_libelle(driver, ["Boîte de vitesses", "Boite de vitesse", "Transmission"])
                region = extraire_valeur_libelle(driver, ["Région", "Region", "Location"])

                # Certains champs peuvent être absents ou présentés différemment.
                annonces.append({
                    "marque": marque,
                    "modele": modele or titre,
                    "annee": annee,
                    "prix": prix,
                    "kilometrage": kilometrage,
                    "boite_vitesses": boite,
                    "region": region,
                    "url_annonce": url,
                    "page": numero_page
                })

        return pd.DataFrame(annonces)
    finally:
        driver.quit()


# ------------------------------------------------------------
# Navigation
# ------------------------------------------------------------
with st.sidebar:
    st.header("Navigation")
    page = st.radio(
        "Choisir une rubrique",
        ["Accueil", "Scraping Selenium", "Données brutes Web Scraper",
         "Dashboard nettoyé", "Base de données", "Évaluation"]
    )

    st.divider()
    st.caption("Projet d'examen — Data Collection")


if "books_nettoye" not in st.session_state:
    st.session_state.books_nettoye = pd.DataFrame()
if "gaaraas_nettoye" not in st.session_state:
    st.session_state.gaaraas_nettoye = pd.DataFrame()
if "books_brut" not in st.session_state:
    st.session_state.books_brut = pd.DataFrame()
if "gaaraas_brut" not in st.session_state:
    st.session_state.gaaraas_brut = pd.DataFrame()


# ------------------------------------------------------------
# Accueil
# ------------------------------------------------------------
if page == "Accueil":
    st.subheader("Bienvenue")
    st.write(
        "Cette application permet de lancer une collecte Selenium sur plusieurs pages, "
        "de télécharger les exports bruts issus de Web Scraper, d'explorer les données "
        "nettoyées et d'accéder aux formulaires d'évaluation."
    )
    c1, c2 = st.columns(2)
    with c1:
        st.metric("Sources de données", "2")
        st.write("**Books to Scrape** — catalogue de livres")
    with c2:
        st.metric("Source automobile", "Gaaraas")
        st.write("**Gaaraas Dakar Auto** — annonces de véhicules")
    st.info("Pour le dashboard, charge les CSV nettoyés produits par tes notebooks Selenium. "
            "Pour la partie no-code, charge les exports CSV non nettoyés de l'extension Web Scraper.")


# ------------------------------------------------------------
# Scraping
# ------------------------------------------------------------
elif page == "Scraping Selenium":
    st.subheader("Scraper plusieurs pages avec Selenium")
    source = st.selectbox("Source à scraper", ["Books to Scrape", "Gaaraas"])
    maximum = 50 if source == "Books to Scrape" else 100
    nombre_pages = st.number_input(
        "Nombre de pages à parcourir",
        min_value=1,
        max_value=maximum,
        value=2 if source == "Books to Scrape" else 1,
        step=1
    )
    st.caption(
        "Books to Scrape comporte 50 pages dans le catalogue. "
        "Le sujet demande jusqu'à 100 pages pour Gaaraas."
    )

    if st.button("Lancer le scraping", type="primary"):
        try:
            with st.spinner("Collecte en cours avec Selenium…"):
                if source == "Books to Scrape":
                    brut = scraper_books(int(nombre_pages))
                    propre = nettoyer_livres(brut)
                    st.session_state.books_brut = brut
                    st.session_state.books_nettoye = propre
                    enregistrer_sql(propre, "books_to_scrape")
                else:
                    brut = scraper_gaaraas(int(nombre_pages))
                    propre = nettoyer_gaaraas(brut)
                    st.session_state.gaaraas_brut = brut
                    st.session_state.gaaraas_nettoye = propre
                    enregistrer_sql(propre, "gaaraas")
            st.success(f"Collecte terminée : {len(brut)} lignes récupérées.")
            st.dataframe(propre.head(20), use_container_width=True)
            if not propre.empty:
                st.download_button(
                    "Télécharger les données nettoyées (CSV)",
                    propre.to_csv(index=False).encode("utf-8-sig"),
                    file_name="donnees_nettoyees.csv",
                    mime="text/csv"
                )
        except Exception as erreur:
            st.error(f"Le scraping a échoué : {erreur}")
            st.warning("Vérifie que le site est accessible et que sa structure HTML n'a pas changé.")


# ------------------------------------------------------------
# Données brutes Web Scraper
# ------------------------------------------------------------
elif page == "Données brutes Web Scraper":
    st.subheader("Télécharger les données brutes — Web Scraper")
    st.write("Importe ici le fichier CSV exporté depuis l'extension Chrome Web Scraper. "
             "Ne le nettoie pas : cette rubrique doit conserver les données brutes.")
    source = st.selectbox("Source du fichier brut", ["Books to Scrape", "Gaaraas"], key="raw_source")
    fichier = st.file_uploader("Importer le CSV brut Web Scraper", type=["csv"], key="raw_csv")

    if fichier is not None:
        df_brut = lire_csv_charge(fichier)
        st.session_state.books_brut = df_brut if source == "Books to Scrape" else st.session_state.books_brut
        st.session_state.gaaraas_brut = df_brut if source == "Gaaraas" else st.session_state.gaaraas_brut
        st.write("Aperçu du fichier brut (aucun nettoyage appliqué)")
        st.caption(f"{df_brut.shape[0]} lignes • {df_brut.shape[1]} colonnes")
        st.dataframe(df_brut.head(30), use_container_width=True)
        st.download_button(
            "Télécharger le fichier brut",
            fichier.getvalue(),
            file_name=f"web_scraper_{'books' if source == 'Books to Scrape' else 'gaaraas'}_brut.csv",
            mime="text/csv"
        )
    else:
        st.info("Aucun export brut chargé pour le moment.")


# ------------------------------------------------------------
# Dashboard
# ------------------------------------------------------------
elif page == "Dashboard nettoyé":
    st.subheader("Dashboard des données nettoyées")
    source = st.selectbox("Choisir la source", ["Books to Scrape", "Gaaraas"], key="dash_source")
    fichier = st.file_uploader("Importer le CSV nettoyé produit par Selenium", type=["csv"], key="clean_csv")

    if fichier is not None:
        df = lire_csv_charge(fichier)
        if source == "Books to Scrape":
            st.session_state.books_nettoye = nettoyer_livres(df)
            enregistrer_sql(st.session_state.books_nettoye, "books_to_scrape")
            df = st.session_state.books_nettoye
        else:
            st.session_state.gaaraas_nettoye = nettoyer_gaaraas(df)
            enregistrer_sql(st.session_state.gaaraas_nettoye, "gaaraas")
            df = st.session_state.gaaraas_nettoye
    else:
        df = st.session_state.books_nettoye if source == "Books to Scrape" else st.session_state.gaaraas_nettoye

    if df.empty:
        st.info("Charge le fichier CSV nettoyé ou lance d'abord le scraping Selenium.")
    else:
        a, b, c = st.columns(3)
        a.metric("Nombre de lignes", f"{len(df):,}".replace(",", " "))
        b.metric("Nombre de colonnes", len(df.columns))
        c.metric("Doublons", int(df.duplicated().sum()))

        st.markdown("#### Aperçu des données")
        st.dataframe(df, use_container_width=True)

        st.markdown("#### Valeurs manquantes")
        manquants = df.isna().sum().rename("Valeurs manquantes").reset_index()
        manquants.columns = ["Variable", "Valeurs manquantes"]
        fig_na = px.bar(manquants, x="Variable", y="Valeurs manquantes",
                        title="Valeurs manquantes par variable")
        st.plotly_chart(fig_na, use_container_width=True)

        if source == "Books to Scrape" and "price" in df.columns:
            prix = pd.to_numeric(df["price"], errors="coerce")
            x, y, z = st.columns(3)
            x.metric("Prix moyen", f"{prix.mean():.2f}" if prix.notna().any() else "—")
            y.metric("Prix médian", f"{prix.median():.2f}" if prix.notna().any() else "—")
            z.metric("Prix maximum", f"{prix.max():.2f}" if prix.notna().any() else "—")
            if prix.notna().any():
                fig = px.histogram(df.assign(prix_num=prix), x="prix_num",
                                   title="Distribution des prix des livres")
                st.plotly_chart(fig, use_container_width=True)
            if "category" in df.columns:
                repartition = df["category"].value_counts().head(12).reset_index()
                repartition.columns = ["Catégorie", "Nombre de livres"]
                st.plotly_chart(px.bar(repartition, x="Catégorie", y="Nombre de livres",
                                       title="Livres par catégorie"), use_container_width=True)

        elif source == "Gaaraas" and "prix" in df.columns:
            prix = pd.to_numeric(df["prix"], errors="coerce")
            x, y, z = st.columns(3)
            x.metric("Prix moyen", f"{prix.mean():,.0f}" if prix.notna().any() else "—")
            y.metric("Prix médian", f"{prix.median():,.0f}" if prix.notna().any() else "—")
            z.metric("Prix maximum", f"{prix.max():,.0f}" if prix.notna().any() else "—")
            if prix.notna().any():
                fig = px.histogram(df.assign(prix_num=prix), x="prix_num",
                                   title="Distribution des prix des véhicules")
                st.plotly_chart(fig, use_container_width=True)
            if "marque" in df.columns:
                repartition = df["marque"].value_counts().head(15).reset_index()
                repartition.columns = ["Marque", "Nombre d'annonces"]
                st.plotly_chart(px.bar(repartition, x="Marque", y="Nombre d'annonces",
                                       title="Annonces par marque"), use_container_width=True)

        st.download_button(
            "Télécharger les données nettoyées",
            df.to_csv(index=False).encode("utf-8-sig"),
            file_name="donnees_nettoyees.csv",
            mime="text/csv"
        )


# ------------------------------------------------------------
# Base de données
# ------------------------------------------------------------
elif page == "Base de données":
    st.subheader("Base de données SQLite")
    st.write("Les données nettoyées issues de l'application sont enregistrées dans deux tables : "
             "`books_to_scrape` et `gaaraas`.")
    if BASE_SQL.exists():
        with sqlite3.connect(BASE_SQL) as connexion:
            tables = pd.read_sql_query(
                "SELECT name FROM sqlite_master WHERE type='table' ORDER BY name",
                connexion
            )
        st.dataframe(tables, use_container_width=True)
        for table in tables["name"].tolist():
            with sqlite3.connect(BASE_SQL) as connexion:
                compte = pd.read_sql_query(f'SELECT COUNT(*) AS total FROM "{table}"', connexion)
            st.metric(f"Lignes dans {table}", int(compte.iloc[0]["total"]))
        st.download_button(
            "Télécharger la base SQLite",
            BASE_SQL.read_bytes(),
            file_name="collecte.db",
            mime="application/octet-stream"
        )
    else:
        st.info("La base sera créée après le premier scraping ou l'importation d'un CSV nettoyé.")


# ------------------------------------------------------------
# Formulaires d'évaluation
# ------------------------------------------------------------
elif page == "Évaluation":
    st.subheader("Évaluer l'application")
    st.write("Ajoute les liens réels de tes deux formulaires. Ils seront ensuite accessibles depuis cette page.")
    with st.form("liens_formulaires"):
        lien_kobo = st.text_input("Lien du formulaire KoboToolbox",
                                  placeholder="https://ee.kobotoolbox.org/...")
        lien_google = st.text_input("Lien du formulaire Google Forms",
                                    placeholder="https://docs.google.com/forms/...")
        enregistrer = st.form_submit_button("Afficher les liens")
    if enregistrer:
        st.session_state.lien_kobo = lien_kobo.strip()
        st.session_state.lien_google = lien_google.strip()

    if st.session_state.get("lien_kobo"):
        st.link_button("Ouvrir le formulaire KoboToolbox", st.session_state.lien_kobo)
    else:
        st.info("Le lien KoboToolbox n'a pas encore été renseigné.")

    if st.session_state.get("lien_google"):
        st.link_button("Ouvrir le formulaire Google Forms", st.session_state.lien_google)
    else:
        st.info("Le lien Google Forms n'a pas encore été renseigné.")

st.divider()
st.caption("Application réalisée dans le cadre du projet d'examen Data Collection.")
