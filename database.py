import os
import sqlite3
import pandas as pd

DB_PATH = os.path.join(os.path.dirname(__file__), "Data_Collection.db")
DATA_DIR = os.path.join(os.path.dirname(__file__), "data")


def get_connection():
    return sqlite3.connect(DB_PATH, check_same_thread=False)


def init_db():
    """Initialise la base de données SQLite et importe les 4 jeux de données nettoyés si les tables sont vides."""
    conn = get_connection()
    cur = conn.cursor()

    cur.execute("""
        CREATE TABLE IF NOT EXISTS livres (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            "Titre du livre" TEXT,
            "prix" REAL,
            "Disponibilité" TEXT,
            "Nombre de produits" INTEGER,
            "Note du produit" INTEGER,
            "Nombre de reviews" INTEGER,
            "Description" TEXT,
            "Type de produit" TEXT,
            "Taxe" REAL
        )
    """)

    cur.execute("""
        CREATE TABLE IF NOT EXISTS voitures_gaaraas (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            "Marque" TEXT,
            "Modèle" TEXT,
            "Année" INTEGER,
            "Kilométrage" INTEGER,
            "Prix" INTEGER,
            "Boîte de vitesse" TEXT,
            "Région" TEXT,
            "Km_manquant" INTEGER,
            "Année_manquante" INTEGER
        )
    """)

    cur.execute("""
        CREATE TABLE IF NOT EXISTS motos_dakar_auto (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            "marque" TEXT,
            "modele" TEXT,
            "annee" INTEGER,
            "prix" INTEGER,
            "kilometrage" INTEGER,
            "categorie" TEXT,
            "etat" TEXT,
            "region" TEXT
        )
    """)

    cur.execute("""
        CREATE TABLE IF NOT EXISTS bulletins_climat (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            "annee" INTEGER,
            "mois" TEXT,
            "station" TEXT,
            "tmax_maxmax" REAL,
            "tmax_minmax" REAL,
            "tmin_maxmin" REAL,
            "tmin_minmin" REAL
        )
    """)

    conn.commit()

    seed_files = {
        "livres": "books_nettoye.csv",
        "voitures_gaaraas": "gaaraas_nettoye.csv",
        "motos_dakar_auto": "dakar_auto_nettoye.csv",
        "bulletins_climat": "bulletins_nettoye.csv",
    }

    for table_name, csv_file in seed_files.items():
        count = cur.execute(f"SELECT COUNT(*) FROM {table_name}").fetchone()[0]
        csv_path = os.path.join(DATA_DIR, csv_file)
        if count == 0 and os.path.exists(csv_path):
            df = pd.read_csv(csv_path)
            df.to_sql(table_name, conn, if_exists="append", index=False)

    conn.close()


def load_table(table_name: str) -> pd.DataFrame:
    """Charge une table SQL complète sous forme de DataFrame pandas."""
    conn = get_connection()
    try:
        df = pd.read_sql_query(f"SELECT * FROM {table_name}", conn)
        if "id" in df.columns:
            df = df.drop(columns=["id"])
        return df
    finally:
        conn.close()


def save_scraped_data(table_name: str, df: pd.DataFrame, mode: str = "append"):
    """Enregistre ou ajoute un DataFrame nettoyé dans la table SQLite correspondante."""
    if df is None or df.empty:
        return
    conn = get_connection()
    try:
        df.to_sql(table_name, conn, if_exists=mode, index=False)
    finally:
        conn.close()


def get_table_stats() -> dict:
    """Retourne le nombre d'enregistrements par table dans la base SQLite."""
    conn = get_connection()
    stats = {}
    try:
        for table in ["livres", "voitures_gaaraas", "motos_dakar_auto", "bulletins_climat"]:
            try:
                stats[table] = conn.execute(f"SELECT COUNT(*) FROM {table}").fetchone()[0]
            except Exception:
                stats[table] = 0
        return stats
    finally:
        conn.close()