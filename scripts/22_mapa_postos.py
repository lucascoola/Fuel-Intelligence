"""
Etapa 3, passo 3: mapas estáticos por município (inteligência geográfica, versão inicial).

Mapa 1: postos por 100 mil habitantes (cadastro ANP + população IBGE).
Mapa 2: litros de gasolina+etanol por posto por mês (vendas ANP / postos do cadastro).
Municípios com menos de 20 mil habitantes aparecem em cinza claro: razões de cidades minúsculas oscilam demais
(um posto a mais muda tudo). Municípios fora da malha ou sem dado aparecem em cinza escuro e são listados.

Malha: IBGE (qualidade mínima, contornos simplificados). Fica sem o município instalado em 2025, se a malha for anterior.
Rótulos: postos e população = Real; razões = Derivado. Vendas de um ano, postos e população de outro: use para COMPARAR.

Uso:  python scripts/22_mapa_postos.py       (pip install geopandas)
Saída: reports/figures/mapa_postos_por_100mil.png, mapa_litros_por_posto.png e reports/eda/malha_sem_dados.csv
"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
import geopandas as gpd
import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
from matplotlib.colors import BoundaryNorm, ListedColormap
from matplotlib.patches import Patch

from fuel_intel.database.conexao import conectar
from fuel_intel.ingestion.anp_precos import RAIZ

MALHA = RAIZ / "data" / "raw" / "ibge" / "malha_municipios_br.geojson"
SAIDA_FIG = RAIZ / "reports" / "figures"
SAIDA_CSV = RAIZ / "reports" / "eda"
POP_MIN = 20_000
FONTE = "Fontes: ANP (cadastro de postos e vendas), IBGE (população e malha). Razões: Derivado."


def carregar() -> gpd.GeoDataFrame:
    with conectar() as con:
        cur = con.execute("SELECT cod_ibge, nome, uf, populacao, n_postos_anp, postos_por_100mil_hab, litros_otto_por_posto_mes FROM marts.mercado_municipio")
        m = pd.DataFrame(cur.fetchall(), columns=[c.name for c in cur.description])
    for c in ("populacao", "n_postos_anp", "postos_por_100mil_hab", "litros_otto_por_posto_mes"):
        m[c] = pd.to_numeric(m[c], errors="coerce")
    g = gpd.read_file(MALHA)
    coluna = next(c for c in ("codarea", "CD_MUN", "codigo") if c in g.columns)   # a API do IBGE usa 'codarea'
    g = g.rename(columns={coluna: "cod_ibge"})[["cod_ibge", "geometry"]]
    g["cod_ibge"] = g["cod_ibge"].astype(str).str.zfill(7)
    print(f"Polígonos na malha: {len(g)} | municípios no banco: {len(m)}")
    sem_poligono = m[~m["cod_ibge"].isin(g["cod_ibge"])]
    sem_municipio = g[~g["cod_ibge"].isin(m["cod_ibge"])]
    print(f"Municípios do banco SEM polígono: {len(sem_poligono)} {sem_poligono['nome'].tolist()[:5]}")
    print(f"Polígonos SEM município no banco: {len(sem_municipio)}")
    SAIDA_CSV.mkdir(parents=True, exist_ok=True)
    sem_poligono[["cod_ibge", "nome", "uf", "populacao"]].to_csv(SAIDA_CSV / "malha_sem_dados.csv", index=False)
    return g.merge(m, on="cod_ibge", how="left")


def mapa(g: gpd.GeoDataFrame, coluna: str, limites: list[float], titulo: str, rotulo: str, arquivo: str, cmap: str) -> None:
    ufs = g.dissolve(by="uf")
    pequeno = g["populacao"] < POP_MIN
    cores = plt.get_cmap(cmap)(np.linspace(0.15, 0.95, len(limites) - 1))
    norm = BoundaryNorm(limites, len(cores))
    fig, ax = plt.subplots(figsize=(9, 9))
    g.plot(ax=ax, color="#8c8c8c", linewidth=0)                                   # cinza escuro: sem dado
    if pequeno.any():
        g[pequeno].plot(ax=ax, color="#dcdcdc", linewidth=0)                        # cinza claro: município pequeno
    ok = g[~pequeno & g[coluna].notna()]
    ok.plot(ax=ax, column=coluna, cmap=ListedColormap(cores), norm=norm, linewidth=0)
    ufs.boundary.plot(ax=ax, color="white", linewidth=0.6)                        # contorno dos estados, para orientar a leitura
    ax.set_axis_off()
    ax.set_title(titulo, loc="left", fontsize=13, fontweight="bold")
    def fmt(x):
        return f"{x:,.0f}".replace(",", ".")
    rotulos = [f"até {fmt(limites[1])}"] + [f"{fmt(limites[i])} a {fmt(limites[i + 1])}" for i in range(1, len(cores) - 1)] + [f"mais de {fmt(limites[-2])}"]
    legenda = [Patch(color=cores[i], label=rotulos[i]) for i in range(len(cores))]
    legenda += [Patch(color="#dcdcdc", label=f"< {POP_MIN // 1000} mil hab. (não classificado)"), Patch(color="#8c8c8c", label="sem dado")]
    ax.legend(handles=legenda, title=rotulo, loc="lower left", frameon=False, fontsize=8, title_fontsize=9)
    fig.text(0.01, 0.01, FONTE, fontsize=7, color="gray")
    SAIDA_FIG.mkdir(parents=True, exist_ok=True)
    fig.savefig(SAIDA_FIG / arquivo, dpi=130, bbox_inches="tight")
    plt.close(fig)
    print("  figura:", SAIDA_FIG / arquivo)
    classes = pd.cut(ok[coluna], limites, include_lowest=True).value_counts().sort_index()
    print(classes.to_string())


def main() -> None:
    g = carregar()
    print("\n=== Mapa 1: postos por 100 mil habitantes ===")
    mapa(g, "postos_por_100mil_hab", [0, 10, 15, 20, 25, 30, 40, 1000], "Postos de combustível por 100 mil habitantes",
         "postos / 100 mil hab.", "mapa_postos_por_100mil.png", "viridis")
    print("\n=== Mapa 2: litros (gasolina + etanol) por posto por mês ===")
    mapa(g, "litros_otto_por_posto_mes", [0, 50_000, 100_000, 150_000, 200_000, 300_000, 10_000_000], "Venda de gasolina + etanol por posto, por mês",
         "litros por posto/mês", "mapa_litros_por_posto.png", "magma")


if __name__ == "__main__":
    main()
