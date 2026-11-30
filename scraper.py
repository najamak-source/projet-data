import re
import time
from urllib.parse import urljoin
import requests
from bs4 import BeautifulSoup
import pandas as pd

HEADERS = {
    "User-Agent": (
        "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
        "AppleWebKit/537.36 (KHTML, like Gecko) Chrome/126.0.0.0 Safari/537.36"
    )
}

NOTES_MAP = {"One": 1, "Two": 2, "Three": 3, "Four": 4, "Five": 5}
MARQUES_COMPOSEES = [
    "Land Rover", "Alfa Romeo", "Aston Martin", "Rolls Royce",
    "Great Wall", "Mercedes Benz", "Mercedes-Benz"
]
STATIONS_MAP = {
    "Kedougou": "Kédougou",
    "Linguere": "Linguère",
    "Ranerou": "Ranérou",
    "Thies": "Thiès",
    "Stlouis": "Saint Louis",
    "Tamba": "Tambacounda",
}
MOIS_MAP = {
    "fevrier": "février",
    "decembre": "décembre",
    "aout": "août",
}
COLONNES_BULLETINS = ["station", "tmax_maxmax", "tmax_minmax", "tmin_maxmin", "tmin_minmin"]


def _get_selenium_driver():
    """Tente d'initialiser un navigateur Chrome headless via Selenium."""
    try:
        from selenium import webdriver
        from selenium.webdriver.chrome.options import Options
        from selenium.webdriver.chrome.service import Service
        from webdriver_manager.chrome import ChromeDriverManager

        options = Options()
        options.add_argument("--headless=new")
        options.add_argument("--no-sandbox")
        options.add_argument("--disable-dev-shm-usage")
        options.add_argument("--disable-gpu")
        options.add_argument(f"user-agent={HEADERS['User-Agent']}")
        driver = webdriver.Chrome(
            service=Service(ChromeDriverManager().install()),
            options=options
        )
        driver.set_page_load_timeout(20)
        return driver
    except Exception:
        return None


def _fetch_html(url: str, driver=None) -> str:
    """Récupère le HTML via Selenium si disponible, sinon bascule proprement sur requests."""
    if driver is not None:
        driver.get(url)
        time.sleep(1.2)
        return driver.page_source
    resp = requests.get(url, headers=HEADERS, timeout=15)
    resp.raise_for_status()
    resp.encoding = "utf-8"
    return resp.text


# ==============================================================================
# SOURCE 1 : BOOKS TO SCRAPE (Aligné avec le notebook IPYNB)
# ==============================================================================
def scrape_books(start_page: int, end_page: int, use_selenium: bool = False, progress_callback=None):
    driver = _get_selenium_driver() if use_selenium else None
    raw_rows = []
    total_pages = max(1, end_page - start_page + 1)

    try:
        for idx, page in enumerate(range(start_page, end_page + 1), start=1):
            url = f"https://books.toscrape.com/catalogue/page-{page}.html"
            if progress_callback:
                progress_callback(idx / total_pages, f"Books to Scrape : extraction de la page {page}/{end_page}...")

            html = _fetch_html(url, driver)
            soup = BeautifulSoup(html, "html.parser")
            containers = soup.select("article.product_pod")
            nb_produits = len(containers)

            for pod in containers:
                a_tag = pod.select_one("h3 a")
                title = a_tag.get("title", "").strip() if a_tag else ""
                rel_link = a_tag.get("href", "") if a_tag else ""
                product_url = urljoin(url, rel_link)

                price_el = pod.select_one("p.price_color")
                price = price_el.get_text(strip=True) if price_el else ""

                avail_el = pod.select_one("p.availability")
                availability = avail_el.get_text(strip=True) if avail_el else ""

                rating_el = pod.select_one("p.star-rating")
                rating_classes = rating_el.get("class", []) if rating_el else []
                rating = next((c for c in rating_classes if c != "star-rating"), "")

                description, category, number_reviews, tax = None, None, "0", "£0.00"
                try:
                    detail_html = _fetch_html(product_url, driver)
                    detail_soup = BeautifulSoup(detail_html, "html.parser")

                    desc_el = detail_soup.select_one("#product_description + p")
                    description = desc_el.get_text(strip=True) if desc_el else None

                    crumbs = detail_soup.select("ul.breadcrumb li a")
                    category = crumbs[-1].get_text(strip=True) if len(crumbs) >= 3 else None

                    for tr in detail_soup.select("table.table-striped tr"):
                        th = tr.find("th")
                        td = tr.find("td")
                        if th and td:
                            key = th.get_text(strip=True)
                            val = td.get_text(strip=True)
                            if key == "Number of reviews":
                                number_reviews = val
                            elif key == "Tax":
                                tax = val
                except Exception:
                    pass

                raw_rows.append({
                    "Titre du livre": title,
                    "prix": price,
                    "Disponibilité": availability,
                    "Nombre de produits": nb_produits,
                    "Note du produit": rating,
                    "Nombre de reviews": number_reviews,
                    "Description": description,
                    "Type de produit": category,
                    "Taxe": tax,
                })
                time.sleep(0.05)
    finally:
        if driver is not None:
            driver.quit()

    df_brut = pd.DataFrame(raw_rows)
    df_net = clean_books(df_brut)
    return df_brut, df_net


def clean_books(df_brut: pd.DataFrame) -> pd.DataFrame:
    if df_brut.empty:
        return df_brut.copy()
    df = df_brut.copy().drop_duplicates().reset_index(drop=True)

    for col in ["Titre du livre", "Description", "Type de produit"]:
        df[col] = (
            df[col].fillna("Non renseigné")
            .astype(str)
            .str.replace(r"\s+", " ", regex=True)
            .str.strip()
        )

    for col in ["prix", "Taxe"]:
        df[col] = pd.to_numeric(
            df[col].astype(str).str.replace(r"[^\d.]", "", regex=True),
            errors="coerce"
        ).fillna(0.0)

    df["Disponibilité"] = df["Disponibilité"].apply(
        lambda x: "en stock" if isinstance(x, str) and "in stock" in x.lower() else "rupture de stock"
    )

    df["Note du produit"] = df["Note du produit"].map(NOTES_MAP).fillna(0).astype(int)
    for col in ["Nombre de produits", "Nombre de reviews"]:
        df[col] = pd.to_numeric(df[col], errors="coerce").fillna(0).astype(int)

    return df


# ==============================================================================
# SOURCE 2 : GAARAAS — DAKAR AUTO (Aligné avec le notebook IPYNB)
# ==============================================================================
def _parse_marque_modele(titre: str):
    titre = re.sub(r"\s+", " ", titre).strip()
    if not titre:
        return "Inconnue", "Inconnu"
    for mc in MARQUES_COMPOSEES:
        if titre.lower().startswith(mc.lower() + " "):
            return titre[:len(mc)], titre[len(mc):].strip()
    parts = titre.split(" ")
    return parts[0], " ".join(parts[1:]) if len(parts) > 1 else "Standard"


def scrape_gaaraas(start_page: int, end_page: int, use_selenium: bool = False, progress_callback=None):
    driver = _get_selenium_driver() if use_selenium else None
    raw_rows = []
    seen_links = set()
    total_pages = max(1, end_page - start_page + 1)

    try:
        for idx, page in enumerate(range(start_page, end_page + 1), start=1):
            url = f"https://www.gaaraas.com/fr/users/dakar-auto?page={page}"
            if progress_callback:
                progress_callback(idx / total_pages, f"Gaaraas (Dakar Auto) : page {page}/{end_page}...")

            html = _fetch_html(url, driver)
            soup = BeautifulSoup(html, "html.parser")
            cards = soup.select("a.common-ad-card")

            if not cards:
                break

            for card in cards:
                href = card.get("href", "")
                full_link = urljoin("https://www.gaaraas.com", href)
                if not href or full_link in seen_links:
                    continue
                seen_links.add(full_link)

                try:
                    ad_html = _fetch_html(full_link, driver)
                    ad_soup = BeautifulSoup(ad_html, "html.parser")

                    h2 = ad_soup.find("h2")
                    titre = h2.get_text(strip=True) if h2 else ""
                    marque, modele = _parse_marque_modele(titre)

                    props = ad_soup.select("div.vehicle-properties div.prop")
                    boite = props[1].select("div span")[1].get_text(strip=True) if len(props) > 1 and len(props[1].select("div span")) > 1 else None
                    km = props[2].select("div span")[1].get_text(strip=True) if len(props) > 2 and len(props[2].select("div span")) > 1 else None
                    annee = props[3].select("div span")[1].get_text(strip=True) if len(props) > 3 and len(props[3].select("div span")) > 1 else None

                    price_el = ad_soup.select_one("span.price")
                    prix = price_el.get_text(strip=True) if price_el else None

                    reg_el = ad_soup.select_one("div.ad-title span")
                    region = reg_el.get_text(strip=True) if reg_el else "Dakar"

                    raw_rows.append({
                        "Marque": marque,
                        "Modèle": modele,
                        "Année": annee,
                        "Kilométrage": km,
                        "Prix": prix,
                        "Boîte de vitesse": boite,
                        "Région": region,
                    })
                except Exception:
                    continue
                time.sleep(0.1)
    finally:
        if driver is not None:
            driver.quit()

    df_brut = pd.DataFrame(raw_rows)
    df_net = clean_gaaraas(df_brut)
    return df_brut, df_net


def clean_gaaraas(df_brut: pd.DataFrame) -> pd.DataFrame:
    if df_brut.empty:
        return df_brut.copy()
    df = df_brut.copy().drop_duplicates().reset_index(drop=True)

    for col in ["Marque", "Modèle", "Région", "Boîte de vitesse"]:
        df[col] = df[col].astype(str).str.replace(r"\s+", " ", regex=True).str.strip()

    df["Région"] = df["Région"].str.title()
    df["Boîte de vitesse"] = df["Boîte de vitesse"].str.capitalize()
    df.loc[~df["Boîte de vitesse"].isin(["Manuelle", "Automatique"]), "Boîte de vitesse"] = "Non précisée"

    df["Km_manquant"] = df["Kilométrage"].isna() | (df["Kilométrage"].astype(str).str.strip().isin(["", "None", "nan"]))
    df["Année_manquante"] = df["Année"].isna() | (df["Année"].astype(str).str.strip().isin(["", "None", "nan"]))

    for col in ["Année", "Prix", "Kilométrage"]:
        df[col] = pd.to_numeric(
            df[col].astype(str).str.replace(r"\D", "", regex=True),
            errors="coerce"
        )

    df = df.dropna(subset=["Marque", "Prix"])
    df = df[df["Prix"] > 0].copy()

    df["Année"] = df["Année"].fillna(df["Année"].median() if not df["Année"].dropna().empty else 2010).astype(int)
    df["Kilométrage"] = df["Kilométrage"].fillna(df["Kilométrage"].median() if not df["Kilométrage"].dropna().empty else 150000).astype(int)
    df["Prix"] = df["Prix"].astype(int)

    return df[["Marque", "Modèle", "Année", "Kilométrage", "Prix", "Boîte de vitesse", "Région", "Km_manquant", "Année_manquante"]].reset_index(drop=True)


# ==============================================================================
# SOURCE 3 : DAKAR-AUTO.COM — MOTOS & SCOOTERS
# ==============================================================================
def scrape_dakar_auto_motos(start_page: int, end_page: int, use_selenium: bool = False, progress_callback=None):
    driver = _get_selenium_driver() if use_selenium else None
    raw_rows = []
    total_pages = max(1, end_page - start_page + 1)

    try:
        for idx, page in enumerate(range(start_page, end_page + 1), start=1):
            url = f"https://dakar-auto.com/senegal/motos-and-scooters-3?&page={page}"
            if progress_callback:
                progress_callback(idx / total_pages, f"Dakar-Auto.com (Motos) : page {page}/{end_page}...")

            html = _fetch_html(url, driver)
            soup = BeautifulSoup(html, "html.parser")
            listings = soup.select("div.listings-cards__list-item")

            if not listings:
                break

            for item in listings:
                title_el = item.select_one("h2.listing-card__header__title a")
                titre = title_el.get_text(" ", strip=True) if title_el else ""

                price_el = item.select_one("h3.listing-card__header__price")
                prix = price_el.get_text(" ", strip=True) if price_el else ""

                loc_el = item.select_one("div.entry-zone-address")
                localisation = loc_el.get_text(" ", strip=True) if loc_el else "Dakar"

                params = [li.get_text(" ", strip=True) for li in item.select("ul.listing-card__attribute-list li")]
                ref = next((p for p in params if "Ref" in p), "")
                km = next((p for p in params if "km" in p.lower()), None)

                date_el = item.select_one("div.time-author")
                date_pub = date_el.get_text(" ", strip=True) if date_el else ""

                raw_rows.append({
                    "titre": titre,
                    "prix": prix,
                    "localisation": localisation,
                    "Ref": ref,
                    "kilometrage": km,
                    "Date de publication": date_pub,
                })
            time.sleep(0.15)
    finally:
        if driver is not None:
            driver.quit()

    df_brut = pd.DataFrame(raw_rows)
    df_net = clean_dakar_auto_motos(df_brut)
    return df_brut, df_net


def clean_dakar_auto_motos(df_brut: pd.DataFrame) -> pd.DataFrame:
    if df_brut.empty:
        return df_brut.copy()
    df = df_brut.copy().drop_duplicates().reset_index(drop=True)

    records = []
    for _, row in df.iterrows():
        titre = re.sub(r"\s+", " ", str(row.get("titre", ""))).strip()
        year_match = re.search(r" (19\d{2}|20\d{2}) ", titre)
        annee = int(year_match.group(1)) if year_match else 2020
        titre_sans_annee = re.sub(r" (19\d{2}|20\d{2}) ", "", titre).strip()
        marque, modele = _parse_marque_modele(titre_sans_annee)

        prix_str = re.sub(r"\D", "", str(row.get("prix", "")))
        prix = int(prix_str) if prix_str else 0

        km_str = re.sub(r"\D", "", str(row.get("kilometrage", "")))
        km = int(km_str) if km_str else 0

        loc = str(row.get("localisation", "Dakar"))
        region = loc.split(",")[-1].strip().title() if "," in loc else loc.strip().title()
        if not region or region == "Nan":
            region = "Dakar"

        categorie = "Scooters" if any(k in titre.lower() for k in ["scooter", "t-max", "tmax", "x-max", "xmax", "sh", "vespa", "x-adv", "piaggio"]) else "Motos"
        etat = "Neuf" if km == 0 and annee >= 2024 else "Occasion"

        if prix > 0:
            records.append({
                "marque": marque,
                "modele": modele,
                "annee": annee,
                "prix": prix,
                "kilometrage": km,
                "categorie": categorie,
                "etat": etat,
                "region": region,
            })

    return pd.DataFrame(records)


# ==============================================================================
# SOURCE 4 : BULLETINS CLIMATOLOGIQUES PDF (Données 3 - pdfplumber)
# ==============================================================================
def clean_bulletins_df(df_bulletins: pd.DataFrame) -> pd.DataFrame:
    if df_bulletins.empty:
        return df_bulletins.copy()

    df = df_bulletins.copy()
    for col in ["tmax_maxmax", "tmax_minmax", "tmin_maxmin", "tmin_minmin"]:
        df[col] = pd.to_numeric(df[col].astype(str).str.replace(",", "."), errors="coerce")

    df["station"] = df["station"].astype(str).str.strip().replace(STATIONS_MAP)
    df["mois"] = df["mois"].astype(str).str.strip().replace(MOIS_MAP)
    df["annee"] = pd.to_numeric(df["annee"], errors="coerce").astype("Int64")

    df = df.drop_duplicates(subset=["annee", "mois", "station"]).reset_index(drop=True)
    df.loc[df["tmax_minmax"] < 15, "tmax_minmax"] = pd.NA

    for col in ["tmax_maxmax", "tmax_minmax", "tmin_maxmin", "tmin_minmin"]:
        med_station = df.groupby("station")[col].transform("median")
        df[col] = df[col].fillna(med_station)
        df[col] = df[col].fillna(df[col].median())

    return df[["annee", "mois", "station", "tmax_maxmax", "tmax_minmax", "tmin_maxmin", "tmin_minmin"]]


def extract_bulletins_from_uploaded_pdfs(uploaded_files) -> tuple[pd.DataFrame, pd.DataFrame]:
    import pdfplumber

    raw_frames = []
    for f in uploaded_files:
        with pdfplumber.open(f) as pdf:
            page = pdf.pages[7]
            tables = page.extract_tables()
        if not tables or len(tables[0]) < 3:
            continue

        name = f.name.replace(".pdf", "")
        year_match = re.search(r"(20\d{2})", name)
        annee = int(year_match.group(1)) if year_match else 2020
        parts = name.split("_")
        mois = parts[-1] if len(parts) > 1 else "janvier"

        df_f = pd.DataFrame(tables[0][2:], columns=COLONNES_BULLETINS)
        df_f["annee"] = annee
        df_f["mois"] = mois
        raw_frames.append(df_f)

    if not raw_frames:
        empty = pd.DataFrame(columns=["annee", "mois"] + COLONNES_BULLETINS)
        return empty, empty

    df_brut = pd.concat(raw_frames, axis=0).reset_index(drop=True)
    df_brut = df_brut[["annee", "mois", "station", "tmax_maxmax", "tmax_minmax", "tmin_maxmin", "tmin_minmin"]]
    df_net = clean_bulletins_df(df_brut)
    return df_brut, df_net