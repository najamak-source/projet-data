import os
import pandas as pd
import plotly.express as px
import streamlit as st
import streamlit.components.v1 as components

from database import init_db, load_table, save_scraped_data, get_table_stats, DB_PATH
from scraper import (
    scrape_books,
    scrape_gaaraas,
    scrape_dakar_auto_motos,
    extract_bulletins_from_uploaded_pdfs,
)

st.set_page_config(
    page_title="Data Collection & Analytics Platform",
    page_icon="📊",
    layout="wide",
    initial_sidebar_state="expanded",
)

init_db()

DATA_DIR = os.path.join(os.path.dirname(__file__), "data")
GOOGLE_FORM_URL = "https://forms.gle/37tFFpK4wLKA2dL97"
KOBO_FORM_URL = "https://ee.kobotoolbox.org/x/xTBlVpLA"

st.markdown("""
    <style>
    .main-header {
        font-size: 2rem;
        font-weight: 700;
        color: #1E293B;
        margin-bottom: 0.2rem;
    }
    .sub-header {
        font-size: 1rem;
        color: #64748B;
        margin-bottom: 1.5rem;
    }
    div[data-testid="stMetricValue"] {
        font-size: 1.5rem;
        font-weight: 700;
    }
    </style>
""", unsafe_allow_html=True)

# ==============================================================================
# SIDEBAR : NAVIGATION & ÉTAT DE LA BASE SQL
# ==============================================================================
with st.sidebar:
    st.title("🧭 Navigation")
    module = st.radio(
        "Choisir un module :",
        [
            "1. Scraping & Extraction Multi-Sources",
            "2. Données Brutes (Web Scraper)",
            "3. Dashboard Données Nettoyées",
            "4. Évaluation (Kobo & Google Forms)",
        ],
    )

    st.divider()
    st.subheader("🗄️ Base de données SQLite")
    stats = get_table_stats()
    st.metric("Table `livres` (Books)", f"{stats.get('livres', 0):,} lignes")
    st.metric("Table `voitures_gaaraas`", f"{stats.get('voitures_gaaraas', 0):,} lignes")
    st.metric("Table `motos_dakar_auto`", f"{stats.get('motos_dakar_auto', 0):,} lignes")
    st.metric("Table `bulletins_climat` (Données 3)", f"{stats.get('bulletins_climat', 0):,} lignes")

    if os.path.exists(DB_PATH):
        with open(DB_PATH, "rb") as db_file:
            st.download_button(
                label="⬇️ Télécharger Data_Collection.db",
                data=db_file,
                file_name="Data_Collection.db",
                mime="application/x-sqlite3",
                use_container_width=True,
            )

# ==============================================================================
# MODULE 1 : SCRAPING MULTI-PAGES & EXTRACTION PDF
# ==============================================================================
if module == "1. Scraping & Extraction Multi-Sources":
    st.markdown("<div class='main-header'>🕷️ Collecte de données multi-pages & PDF</div>", unsafe_allow_html=True)
    st.markdown(
        "<div class='sub-header'>Scraping web multi-pages ou extraction de bulletins climatologiques PDF, nettoyage et sauvegarde dans SQLite.</div>",
        unsafe_allow_html=True,
    )

    source_choice = st.selectbox(
        "Source cible",
        [
            "Books to Scrape (books.toscrape.com)",
            "Gaaraas — Dakar Auto (gaaraas.com)",
            "Dakar-Auto.com — Motos & Scooters (dakar-auto.com)",
            "Bulletins Climatologiques PDF (Données 3 — ANACIM)",
        ],
    )

    db_mode = st.radio(
        "Mode d'enregistrement SQLite :",
        ["Ajouter aux données existantes (append)", "Remplacer la table existante (replace)"],
        horizontal=True,
    )
    sql_mode = "append" if "append" in db_mode else "replace"

    if "Bulletins Climatologiques" in source_choice:
        st.info("Chargez un ou plusieurs fichiers PDF de bulletins climatologiques (ex. `climato_janvier_2020.pdf`) pour extraire automatiquement le tableau de la page 8.")
        uploaded_pdfs = st.file_uploader("Fichiers PDF des bulletins", type=["pdf"], accept_multiple_files=True)
        if st.button("📄 Extraire et nettoyer les bulletins PDF", type="primary"):
            if not uploaded_pdfs:
                st.warning("Veuillez sélectionner au moins un fichier PDF.")
            else:
                try:
                    df_b, df_n = extract_bulletins_from_uploaded_pdfs(uploaded_pdfs)
                    if df_n.empty:
                        st.warning("Aucun tableau climatologique valide détecté à la page 8.")
                    else:
                        save_scraped_data("bulletins_climat", df_n, mode=sql_mode)
                        st.success(f"{len(df_n)} relevés climatologiques nettoyés et enregistrés dans `bulletins_climat`.")
                        st.session_state["last_raw"] = df_b
                        st.session_state["last_clean"] = df_n
                        st.session_state["last_source"] = "bulletins_climat"
                except Exception as e:
                    st.error(f"Erreur lors de l'extraction PDF : {e}")
    else:
        col_cfg1, col_cfg2, col_cfg3 = st.columns([1, 1, 2])
        with col_cfg1:
            page_debut = st.number_input("Page début", min_value=1, max_value=100, value=1, step=1)
        with col_cfg2:
            page_fin = st.number_input("Page fin", min_value=1, max_value=100, value=2, step=1)
        with col_cfg3:
            moteur = st.selectbox("Moteur de collecte", ["Rapide (HTTP / BS4)", "Selenium Headless"])

        if page_fin < page_debut:
            st.error("La page de fin doit être supérieure ou égale à la page de début.")
        else:
            if st.button("🚀 Lancer le scraping", type="primary"):
                progress_bar = st.progress(0.0)
                status_text = st.empty()

                def update_progress(pct, msg):
                    progress_bar.progress(min(max(pct, 0.0), 1.0))
                    status_text.info(msg)

                use_sel = moteur == "Selenium Headless"
                try:
                    if "Books to Scrape" in source_choice:
                        df_b, df_n = scrape_books(page_debut, page_fin, use_sel, update_progress)
                        target_table = "livres"
                    elif "Gaaraas" in source_choice:
                        df_b, df_n = scrape_gaaraas(page_debut, page_fin, use_sel, update_progress)
                        target_table = "voitures_gaaraas"
                    else:
                        df_b, df_n = scrape_dakar_auto_motos(page_debut, page_fin, use_sel, update_progress)
                        target_table = "motos_dakar_auto"

                    progress_bar.progress(1.0)
                    if df_b.empty:
                        status_text.warning("Aucune donnée collectée sur cette plage de pages.")
                    else:
                        save_scraped_data(target_table, df_n, mode=sql_mode)
                        status_text.success(
                            f"Collecte terminée : {len(df_b)} lignes extraites, {len(df_n)} lignes nettoyées enregistrées dans `{target_table}`."
                        )
                        st.session_state["last_raw"] = df_b
                        st.session_state["last_clean"] = df_n
                        st.session_state["last_source"] = target_table
                except Exception as e:
                    status_text.error(f"Erreur lors du scraping : {e}")

    if "last_clean" in st.session_state and not st.session_state["last_clean"].empty:
        st.subheader("Résultats de la dernière collecte")
        tab_net, tab_brut = st.tabs(["Données nettoyées (SQLite)", "Données brutes extraites"])
        with tab_net:
            st.dataframe(st.session_state["last_clean"], use_container_width=True)
            st.download_button(
                "📥 Télécharger les données nettoyées (CSV)",
                data=st.session_state["last_clean"].to_csv(index=False).encode("utf-8-sig"),
                file_name=f"{st.session_state['last_source']}_nettoye.csv",
                mime="text/csv",
            )
        with tab_brut:
            st.dataframe(st.session_state["last_raw"], use_container_width=True)
            st.download_button(
                "📥 Télécharger les données brutes (CSV)",
                data=st.session_state["last_raw"].to_csv(index=False).encode("utf-8-sig"),
                file_name=f"{st.session_state['last_source']}_brut.csv",
                mime="text/csv",
            )

# ==============================================================================
# MODULE 2 : DONNÉES BRUTES WEB SCRAPER (NO-CODE)
# ==============================================================================
elif module == "2. Données Brutes (Web Scraper)":
    st.markdown("<div class='main-header'>📂 Données brutes issues de Web Scraper (No-Code)</div>", unsafe_allow_html=True)
    st.markdown(
        "<div class='sub-header'>Consultation et téléchargement des exports bruts non nettoyés (avec métadonnées web_scraper_order).</div>",
        unsafe_allow_html=True,
    )

    raw_sources = {
        "Books to Scrape (books_brut.csv)": "books_brut.csv",
        "Gaaraas — Dakar Auto (gaaraas_brut.csv)": "gaaraas_brut.csv",
        "Dakar-Auto.com — Motos & Scooters (dakar_auto_brut.csv)": "dakar_auto_brut.csv",
    }

    selected_raw_label = st.selectbox("Sélectionner un jeu de données brut :", list(raw_sources.keys()))
    raw_file = raw_sources[selected_raw_label]
    raw_path = os.path.join(DATA_DIR, raw_file)

    if os.path.exists(raw_path):
        df_raw = pd.read_csv(raw_path)

        c1, c2, c3 = st.columns(3)
        c1.metric("Nombre de lignes brutes", f"{len(df_raw):,}")
        c2.metric("Nombre de colonnes", f"{df_raw.shape[1]}")
        c3.metric("Valeurs manquantes totales", f"{int(df_raw.isna().sum().sum()):,}")

        search_q = st.text_input("Filtrer par mot-clé dans le tableau brut :", "")
        if search_q:
            mask = df_raw.astype(str).apply(lambda col: col.str.contains(search_q, case=False, na=False)).any(axis=1)
            df_display = df_raw[mask]
        else:
            df_display = df_raw

        st.dataframe(df_display, use_container_width=True, height=450)

        st.download_button(
            label=f"⬇️ Télécharger {raw_file} (CSV brut non nettoyé)",
            data=df_raw.to_csv(index=False).encode("utf-8-sig"),
            file_name=raw_file,
            mime="text/csv",
            type="primary",
        )
    else:
        st.error(f"Fichier introuvable : {raw_path}")

# ==============================================================================
# MODULE 3 : DASHBOARD DES DONNÉES NETTOYÉES (4 SOURCES)
# ==============================================================================
elif module == "3. Dashboard Données Nettoyées":
    st.markdown("<div class='main-header'>📊 Dashboard Analytique — Données Nettoyées</div>", unsafe_allow_html=True)
    st.markdown(
        "<div class='sub-header'>Visualisation interactive alimentée directement depuis la base de données SQLite.</div>",
        unsafe_allow_html=True,
    )

    dash_source = st.selectbox(
        "Jeu de données nettoyé à analyser :",
        [
            "Données 1 : Books to Scrape (Table SQL : livres)",
            "Données 2a : Gaaraas — Voitures Dakar Auto (Table SQL : voitures_gaaraas)",
            "Données 2b : Dakar-Auto.com — Motos & Scooters (Table SQL : motos_dakar_auto)",
            "Données 3 : Bulletins Climatologiques 2020-2021 (Table SQL : bulletins_climat)",
        ],
    )

    if "Books to Scrape" in dash_source:
        df = load_table("livres")
        if df.empty:
            st.warning("La table `livres` est vide.")
        else:
            col_f1, col_f2, col_f3 = st.columns([2, 1, 1])
            categories = sorted(df["Type de produit"].dropna().unique().tolist())
            with col_f1:
                sel_cats = st.multiselect("Catégories de livres", categories, default=[])
            with col_f2:
                notes_range = st.slider("Note (étoiles)", 1, 5, (1, 5))
            with col_f3:
                max_p = float(df["prix"].max())
                prix_range = st.slider("Prix (£)", 0.0, max_p, (0.0, max_p))

            dff = df[
                (df["Note du produit"].between(notes_range[0], notes_range[1]))
                & (df["prix"].between(prix_range[0], prix_range[1]))
            ]
            if sel_cats:
                dff = dff[dff["Type de produit"].isin(sel_cats)]

            k1, k2, k3, k4 = st.columns(4)
            k1.metric("Livres analysés", f"{len(dff):,}")
            k2.metric("Prix moyen", f"£{dff['prix'].mean():.2f}")
            k3.metric("Prix médian", f"£{dff['prix'].median():.2f}")
            k4.metric("Note moyenne", f"{dff['Note du produit'].mean():.2f} / 5")

            g1, g2 = st.columns(2)
            with g1:
                top_cats = dff["Type de produit"].value_counts().head(12).reset_index()
                top_cats.columns = ["Catégorie", "Nombre"]
                fig1 = px.bar(
                    top_cats, x="Nombre", y="Catégorie", orientation="h",
                    title="Top 12 des catégories par volume", color="Nombre",
                    color_continuous_scale="Blues"
                )
                fig1.update_layout(yaxis={"categoryorder": "total ascending"}, showlegend=False)
                st.plotly_chart(fig1, use_container_width=True)

            with g2:
                fig2 = px.histogram(
                    dff, x="prix", nbins=25, title="Distribution des prix des livres (£)",
                    color_discrete_sequence=["#2563EB"]
                )
                fig2.update_layout(xaxis_title="Prix (£)", yaxis_title="Effectif")
                st.plotly_chart(fig2, use_container_width=True)

            g3, g4 = st.columns(2)
            with g3:
                note_counts = dff["Note du produit"].value_counts().sort_index().reset_index()
                note_counts.columns = ["Note", "Effectif"]
                fig3 = px.pie(
                    note_counts, names="Note", values="Effectif", hole=0.45,
                    title="Répartition des notes (1 à 5 étoiles)"
                )
                st.plotly_chart(fig3, use_container_width=True)

            with g4:
                avg_cat = (
                    dff.groupby("Type de produit", as_index=False)["prix"].mean()
                    .sort_values("prix", ascending=False).head(12)
                )
                fig4 = px.bar(
                    avg_cat, x="Type de produit", y="prix",
                    title="Top 12 des catégories les plus chères (Prix moyen £)",
                    color="prix", color_continuous_scale="Teal"
                )
                fig4.update_layout(xaxis_tickangle=-35)
                st.plotly_chart(fig4, use_container_width=True)

            with st.expander("Aperçu de la table SQL `livres` filtrée"):
                st.dataframe(dff, use_container_width=True)

    elif "Gaaraas" in dash_source:
        df = load_table("voitures_gaaraas")
        if df.empty:
            st.warning("La table `voitures_gaaraas` est vide.")
        else:
            col_f1, col_f2, col_f3 = st.columns([2, 1, 1])
            marques = sorted(df["Marque"].dropna().unique().tolist())
            boites = sorted(df["Boîte de vitesse"].dropna().unique().tolist())
            with col_f1:
                sel_marques = st.multiselect("Marques", marques, default=[])
            with col_f2:
                sel_boite = st.multiselect("Boîte de vitesse", boites, default=boites)
            with col_f3:
                min_y, max_y = int(df["Année"].min()), int(df["Année"].max())
                year_range = st.slider("Année", min_y, max_y, (min_y, max_y))

            dff = df[
                (df["Année"].between(year_range[0], year_range[1]))
                & (df["Boîte de vitesse"].isin(sel_boite))
            ]
            if sel_marques:
                dff = dff[dff["Marque"].isin(sel_marques)]

            k1, k2, k3, k4 = st.columns(4)
            k1.metric("Annonces véhicules", f"{len(dff):,}")
            k2.metric("Prix moyen", f"{dff['Prix'].mean():,.0f} FCFA")
            k3.metric("Prix médian", f"{dff['Prix'].median():,.0f} FCFA")
            k4.metric("Kilométrage moyen", f"{dff['Kilométrage'].mean():,.0f} km")

            g1, g2 = st.columns(2)
            with g1:
                top_m = dff["Marque"].value_counts().head(10).reset_index()
                top_m.columns = ["Marque", "Annonces"]
                fig1 = px.bar(
                    top_m, x="Annonces", y="Marque", orientation="h",
                    title="Top 10 des marques les plus représentées",
                    color="Annonces", color_continuous_scale="Blues"
                )
                fig1.update_layout(yaxis={"categoryorder": "total ascending"})
                st.plotly_chart(fig1, use_container_width=True)

            with g2:
                fig2 = px.scatter(
                    dff, x="Année", y="Prix", color="Boîte de vitesse",
                    hover_data=["Marque", "Modèle", "Kilométrage"],
                    title="Prix (FCFA) selon l'année et la boîte de vitesses"
                )
                st.plotly_chart(fig2, use_container_width=True)

            g3, g4 = st.columns(2)
            with g3:
                fig3 = px.box(
                    dff, x="Boîte de vitesse", y="Prix", color="Boîte de vitesse",
                    title="Distribution des prix par type de boîte de vitesses"
                )
                st.plotly_chart(fig3, use_container_width=True)

            with g4:
                reg_df = dff["Région"].value_counts().reset_index()
                reg_df.columns = ["Région", "Nombre"]
                fig4 = px.pie(reg_df, names="Région", values="Nombre", hole=0.45, title="Répartition par région")
                st.plotly_chart(fig4, use_container_width=True)

            with st.expander("Aperçu de la table SQL `voitures_gaaraas` filtrée"):
                st.dataframe(dff, use_container_width=True)

    elif "Motos & Scooters" in dash_source:
        df = load_table("motos_dakar_auto")
        if df.empty:
            st.warning("La table `motos_dakar_auto` est vide.")
        else:
            col_f1, col_f2, col_f3 = st.columns([2, 1, 1])
            marques = sorted(df["marque"].dropna().unique().tolist())
            cats = sorted(df["categorie"].dropna().unique().tolist())
            etats = sorted(df["etat"].dropna().unique().tolist())

            with col_f1:
                sel_marques = st.multiselect("Marques", marques, default=[])
            with col_f2:
                sel_cats = st.multiselect("Catégorie", cats, default=cats)
            with col_f3:
                sel_etats = st.multiselect("État", etats, default=etats)

            dff = df[(df["categorie"].isin(sel_cats)) & (df["etat"].isin(sel_etats))]
            if sel_marques:
                dff = dff[dff["marque"].isin(sel_marques)]

            k1, k2, k3, k4 = st.columns(4)
            k1.metric("Annonces Motos/Scooters", f"{len(dff):,}")
            k2.metric("Prix moyen", f"{dff['prix'].mean():,.0f} FCFA")
            k3.metric("Prix médian", f"{dff['prix'].median():,.0f} FCFA")
            k4.metric("Année moyenne", f"{int(dff['annee'].mean())}")

            g1, g2 = st.columns(2)
            with g1:
                top_m = dff["marque"].value_counts().head(10).reset_index()
                top_m.columns = ["Marque", "Nombre"]
                fig1 = px.bar(
                    top_m, x="Nombre", y="Marque", orientation="h",
                    title="Top 10 des marques (Motos & Scooters)",
                    color="Nombre", color_continuous_scale="Emrld"
                )
                fig1.update_layout(yaxis={"categoryorder": "total ascending"})
                st.plotly_chart(fig1, use_container_width=True)

            with g2:
                cat_df = dff["categorie"].value_counts().reset_index()
                cat_df.columns = ["Catégorie", "Effectif"]
                fig2 = px.pie(
                    cat_df, names="Catégorie", values="Effectif", hole=0.45,
                    title="Répartition Motos vs Scooters"
                )
                st.plotly_chart(fig2, use_container_width=True)

            g3, g4 = st.columns(2)
            with g3:
                prix_marque = (
                    dff.groupby("marque", as_index=False)["prix"].median()
                    .sort_values("prix", ascending=False).head(10)
                )
                fig3 = px.bar(
                    prix_marque, x="marque", y="prix",
                    title="Prix médian par marque (Top 10)",
                    color="prix", color_continuous_scale="Teal"
                )
                st.plotly_chart(fig3, use_container_width=True)

            with g4:
                reg_df = dff["region"].value_counts().head(8).reset_index()
                reg_df.columns = ["Région", "Annonces"]
                fig4 = px.bar(
                    reg_df, x="Région", y="Annonces",
                    title="Répartition géographique des annonces",
                    color_discrete_sequence=["#0D9488"]
                )
                st.plotly_chart(fig4, use_container_width=True)

            with st.expander("Aperçu de la table SQL `motos_dakar_auto` filtrée"):
                st.dataframe(dff, use_container_width=True)

    else:
        df = load_table("bulletins_climat")
        if df.empty:
            st.warning("La table `bulletins_climat` est vide.")
        else:
            col_f1, col_f2, col_f3 = st.columns([2, 1, 1])
            stations = sorted(df["station"].dropna().unique().tolist())
            annees = sorted(df["annee"].dropna().unique().tolist())
            ordre_mois = ["janvier", "février", "mars", "avril", "mai", "juin", "juillet", "août", "septembre", "octobre", "novembre", "décembre"]
            mois_liste = [m for m in ordre_mois if m in df["mois"].unique()]

            with col_f1:
                sel_stations = st.multiselect("Stations météorologiques", stations, default=[])
            with col_f2:
                sel_annees = st.multiselect("Années", annees, default=annees)
            with col_f3:
                sel_mois = st.multiselect("Mois", mois_liste, default=[])

            dff = df[df["annee"].isin(sel_annees)]
            if sel_stations:
                dff = dff[dff["station"].isin(sel_stations)]
            if sel_mois:
                dff = dff[dff["mois"].isin(sel_mois)]

            k1, k2, k3, k4 = st.columns(4)
            k1.metric("Relevés stations", f"{len(dff):,}")
            k2.metric("Tmax absolue moyenne", f"{dff['tmax_maxmax'].mean():.2f} °C")
            k3.metric("Record Tmax (Maxmax)", f"{dff['tmax_maxmax'].max():.2f} °C")
            k4.metric("Record Tmin (Minmin)", f"{dff['tmin_minmin'].min():.2f} °C")

            g1, g2 = st.columns(2)
            with g1:
                top_hot = (
                    dff.groupby("station", as_index=False)["tmax_maxmax"].mean()
                    .sort_values("tmax_maxmax", ascending=False).head(12)
                )
                fig1 = px.bar(
                    top_hot, x="tmax_maxmax", y="station", orientation="h",
                    title="Top 12 des stations les plus chaudes (Tmax absolue moyenne °C)",
                    color="tmax_maxmax", color_continuous_scale="OrRd"
                )
                fig1.update_layout(yaxis={"categoryorder": "total ascending"})
                st.plotly_chart(fig1, use_container_width=True)

            with g2:
                mois_df = (
                    dff.groupby(["annee", "mois"], as_index=False)[["tmax_maxmax", "tmin_minmin"]].mean()
                )
                mois_df["mois"] = pd.Categorical(mois_df["mois"], categories=ordre_mois, ordered=True)
                mois_df = mois_df.sort_values(["annee", "mois"])
                fig2 = px.line(
                    mois_df, x="mois", y="tmax_maxmax", color=mois_df["annee"].astype(str),
                    markers=True, title="Évolution mensuelle de la Tmax absolue moyenne (°C)",
                    labels={"color": "Année", "tmax_maxmax": "Tmax (°C)", "mois": "Mois"}
                )
                st.plotly_chart(fig2, use_container_width=True)

            g3, g4 = st.columns(2)
            with g3:
                dff_box = dff.copy()
                dff_box["mois"] = pd.Categorical(dff_box["mois"], categories=ordre_mois, ordered=True)
                dff_box = dff_box.sort_values("mois")
                fig3 = px.box(
                    dff_box, x="mois", y="tmin_minmin", color=dff_box["annee"].astype(str),
                    title="Distribution mensuelle des températures minimales absolues (tmin_minmin °C)",
                    labels={"color": "Année", "tmin_minmin": "Tmin (°C)", "mois": "Mois"}
                )
                st.plotly_chart(fig3, use_container_width=True)

            with g4:
                fig4 = px.scatter(
                    dff, x="tmin_minmin", y="tmax_maxmax", color=dff["annee"].astype(str),
                    hover_data=["station", "mois", "tmax_minmax", "tmin_maxmin"],
                    title="Amplitude thermique : Tmin absolue vs Tmax absolue (°C)",
                    labels={"color": "Année", "tmin_minmin": "Tmin minmin (°C)", "tmax_maxmax": "Tmax maxmax (°C)"}
                )
                st.plotly_chart(fig4, use_container_width=True)

            with st.expander("Aperçu de la table SQL `bulletins_climat` filtrée"):
                st.dataframe(dff, use_container_width=True)

# ==============================================================================
# MODULE 4 : ÉVALUATION DE L'APPLICATION (KOBO & GOOGLE FORMS)
# ==============================================================================
elif module == "4. Évaluation (Kobo & Google Forms)":
    st.markdown("<div class='main-header'>📝 Évaluation de l'application</div>", unsafe_allow_html=True)
    st.markdown(
        "<div class='sub-header'>Accédez directement aux deux formulaires d'évaluation (KoboToolbox et Google Forms).</div>",
        unsafe_allow_html=True,
    )

    col_f1, col_f2 = st.columns(2)
    with col_f1:
        st.info("**Version 1 : Formulaire KoboToolbox (Enketo)**")
        st.link_button("🔗 Ouvrir le formulaire KoboToolbox", KOBO_FORM_URL, use_container_width=True, type="primary")
    with col_f2:
        st.success("**Version 2 : Formulaire Google Forms**")
        st.link_button("🔗 Ouvrir le formulaire Google Forms", GOOGLE_FORM_URL, use_container_width=True, type="primary")

    st.divider()
    st.subheader("Remplir directement depuis l'application")
    tab_kobo, tab_google = st.tabs(["📋 Formulaire KoboToolbox", "📋 Formulaire Google Forms"])

    with tab_kobo:
        components.iframe(KOBO_FORM_URL, height=780, scrolling=True)

    with tab_google:
        components.iframe(GOOGLE_FORM_URL, height=780, scrolling=True)