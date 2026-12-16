"""
Passo 1.6 (validação)

1. Cobertura do OSM: postos no OSM / postos no cadastro da ANP, por UF.
   Cobertura baixa numa UF = ali o mapa por coordenada vai ficar incompleto,
   e a análise geográfica deve usar o município como unidade.
2. Tabela de ICMS: cada linha tem fonte, valores positivos, datas válidas.
"""

import json
from pathlib import Path

import pandas as pd

RAIZ = Path(__file__).resolve().parents[1]


def cobertura_osm() -> None:
    print("=== Cobertura OSM x cadastro ANP ===")
    cadastros = sorted((RAIZ / "data" / "raw" / "anp" / "postos").glob("postos_*.csv"))
    if not cadastros:
        print("Cadastro ANP não encontrado (rode o script 03).")
        return
    anp = pd.read_csv(cadastros[-1], sep=";", dtype=str, usecols=["UF"])["UF"].str.strip().value_counts()

    osm = {}
    for arq in sorted((RAIZ / "data" / "raw" / "osm").glob("postos_osm_*.json")):
        uf = arq.stem.split("_")[-1]
        elementos = json.loads(arq.read_text(encoding="utf-8"))["elements"]
        osm[uf] = len(elementos)

    tabela = pd.DataFrame({"postos_anp": anp, "postos_osm": pd.Series(osm)}).fillna(0).astype(int)
    tabela["cobertura_%"] = (100 * tabela["postos_osm"] / tabela["postos_anp"]).round(1)
    tabela = tabela.sort_values("cobertura_%")
    print(tabela.to_string())
    total = 100 * tabela["postos_osm"].sum() / tabela["postos_anp"].sum()
    print(f"\nBrasil: {tabela['postos_osm'].sum()} postos no OSM para {tabela['postos_anp'].sum()} no cadastro ANP "
          f"({total:.1f}%). Obs.: o OSM pode incluir postos sem autorização ANP, então >100% é possível.")


def checar_icms() -> None:
    print("\n=== Tabela de ICMS ad rem ===")
    df = pd.read_csv(RAIZ / "data" / "reference" / "icms_ad_rem.csv", dtype={"valor": float})
    df["vigencia_inicio"] = pd.to_datetime(df["vigencia_inicio"], format="%Y-%m-%d", errors="coerce")
    problemas = []
    if df["fonte_url"].isna().any():
        problemas.append("linha sem fonte")
    if (df["valor"] <= 0).any():
        problemas.append("valor não positivo")
    if df["vigencia_inicio"].isna().any():
        problemas.append("data inválida")
    if df.duplicated(["produto", "vigencia_inicio"]).any():
        problemas.append("produto repetido na mesma data")
    print(df[["produto", "unidade", "valor", "vigencia_inicio", "observacao"]].fillna("").to_string(index=False))
    print("\nProblemas:", ", ".join(problemas) if problemas else "nenhum")


if __name__ == "__main__":
    cobertura_osm()
    checar_icms()
