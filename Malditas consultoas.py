import re
import time
import unicodedata
import requests
import pandas as pd
from bs4 import BeautifulSoup

BASE = "https://malditasconsultoras.com"

DIR_ALL   = f"{BASE}/directorio-de-consultoras/"
DIR_REC   = f"{BASE}/directorio-de-consultoras-recomendadas/"
DIR_NUL   = f"{BASE}/directorio-de-consultoras-nulas/"
DIR_NOREC = f"{BASE}/directorio-de-consultoras-no-recomendadas/"
DIR_NOGO  = f"{BASE}/directorio-de-consultoras-no-go/"

UA = {
    "User-Agent": "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/605.1.15 (KHTML, like Gecko) Safari/605.1.15"
}

WHY = {
    "Recomendada": "Figura en el directorio de recomendadas (mejor retención/rotación según el sitio).",
    "Nula": "Figura como nula (resultado intermedio según el sitio).",
    "No recomendada": "Figura como no recomendada (suspende su criterio según el sitio).",
    "NO-GO": "Figura como NO-GO (el sitio recomienda evitar).",
    "Sin clasificar": "No aparece en las categorías del sitio (posible mismatch de nombre o entrada especial).",
}

def norm_key(s: str) -> str:
    s = (s or "").strip().lower()
    s = "".join(c for c in unicodedata.normalize("NFKD", s) if not unicodedata.combining(c))
    s = re.sub(r"\s+", " ", s)
    s = s.replace("–", "-").replace("—", "-")
    return s

def fetch(url: str) -> str:
    r = requests.get(url, headers=UA, timeout=30)
    r.raise_for_status()
    return r.text

def extract_names_from_directory_page(html: str) -> list[str]:
    soup = BeautifulSoup(html, "html.parser")

    # SOLO lista del contenido del post (evita menú/sidebar)
    anchors = soup.select("div.entry-content ul li a")

    out, seen = [], set()
    for a in anchors:
        text = (a.get_text() or "").strip()
        href = (a.get("href") or "").strip()

        # paginación "1 2 3 >>"
        if re.fullmatch(r"\d+|>>", text):
            continue

        # a veces cuela un post no-consultora (ej. "Cerramos...")
        if norm_key(text).startswith("cerramos el proximo verano"):
            continue

        # evitamos enlaces externos o basura
        if not href.startswith(BASE):
            continue

        # limpia "Opiniones de ..."
        name = re.sub(r"^Opiniones\s+de\s+", "", text, flags=re.I).strip()
        name = re.sub(r"\s+", " ", name)

        k = norm_key(name)
        if k and k not in seen:
            seen.add(k)
            out.append(name)

    return out

def extract_all_pages(dir_url: str, max_pages: int = 50) -> list[str]:
    all_names = []
    seen = set()

    for p in range(1, max_pages + 1):
        url = dir_url if p == 1 else f"{dir_url}?lcp_page0={p}"
        html = fetch(url)
        names = extract_names_from_directory_page(html)

        new = [n for n in names if norm_key(n) not in seen]
        if not new:
            break

        for n in new:
            seen.add(norm_key(n))
            all_names.append(n)

        time.sleep(0.4)

    return all_names

def main():
    # 1) lista principal
    all_consultoras = extract_all_pages(DIR_ALL, max_pages=15)

    # 2) listas por categoría (sube max_pages por si acaso)
    rec   = {norm_key(x) for x in extract_all_pages(DIR_REC,   max_pages=30)}
    nul   = {norm_key(x) for x in extract_all_pages(DIR_NUL,   max_pages=30)}
    norec = {norm_key(x) for x in extract_all_pages(DIR_NOREC, max_pages=60)}
    nogo  = {norm_key(x) for x in extract_all_pages(DIR_NOGO,  max_pages=60)}

    rows = []
    for name in all_consultoras:
        k = norm_key(name)
        if k in nogo:
            cat = "NO-GO"
        elif k in norec:
            cat = "No recomendada"
        elif k in rec:
            cat = "Recomendada"
        elif k in nul:
            cat = "Nula"
        else:
            cat = "Sin clasificar"

        rows.append({
            "nombre_consultora": name,
            "categoria": cat,
            "porque_breve": WHY[cat]
        })

    df = pd.DataFrame(rows).drop_duplicates(subset=["nombre_consultora"]).reset_index(drop=True)

    df.to_csv("consultoras_malditas.csv", index=False, encoding="utf-8-sig")
    df.to_excel("consultoras_malditas.xlsx", index=False)

    print("Total:", len(df))
    print(df["categoria"].value_counts(dropna=False))

if __name__ == "__main__":
    main()