"""
Etapa 4, passo 4: segmentação de municípios (K-means) por porte, riqueza, densidade de postos e volume por posto.

Saída:
  reports/segmentacao/escolha_k.csv, perfil_grupos.csv, municipios_grupos.csv
  reports/figures/segmentacao_mapa.png e segmentacao_pca.png

Uso:  python scripts/26_segmentar_municipios.py
"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
import geopandas as gpd
import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
import pandas as pd

from fuel_intel.database.conexao import conectar
from fuel_intel.ingestion.anp_precos import RAIZ
from fuel_intel.models import segmentacao as sg

SAIDA = RAIZ / "reports" / "segmentacao"
FIG = RAIZ / "reports" / "figures"
MALHA = RAIZ / "data" / "raw" / "ibge" / "malha_municipios_br.geojson"
# Nomes dados por interpretação humana do perfil da execução de 21/12/2026 (k = 4, semente fixa).
# Se os dados mudarem, confira o perfil antes de reutilizar: o número do grupo pode não ter o mesmo significado.
NOMES_GRUPOS = {0: "Pequenas, baixa renda, baixo volume", 1: "Pequenas, renda alta, volume médio",
                2: "Grandes cidades", 3: "Pequenas, renda média-baixa, volume intermediário"}
# "Pequenas" = população mediana de 31 a 34 mil (todos os grupos têm pelo menos 20 mil habitantes); só o grupo 2 é de grande porte.
pd.set_option("display.width", 200)
pd.set_option("display.max_columns", 30)


def carregar() -> pd.DataFrame:
    with conectar() as con:
        cur = con.execute("SELECT cod_ibge, nome, uf, regiao, populacao, pib_mil_reais, n_postos_anp, postos_por_100mil_hab, litros_otto_por_posto_mes FROM marts.mercado_municipio")
        m = pd.DataFrame(cur.fetchall(), columns=[c.name for c in cur.description])
    for c in ["populacao", "pib_mil_reais", "n_postos_anp", "postos_por_100mil_hab", "litros_otto_por_posto_mes"]:
        m[c] = pd.to_numeric(m[c], errors="coerce")
    return m


def main() -> None:
    m = carregar()
    d = sg.preparar(m)
    print(f"Municípios no banco: {len(m)} | elegíveis (>= {sg.POP_MIN:,} hab., com posto, PIB e vendas): {len(d)}")
    X = sg.matriz(d)
    tk = sg.testar_k(X)
    SAIDA.mkdir(parents=True, exist_ok=True)
    tk.round(4).to_csv(SAIDA / "escolha_k.csv", index=False)
    print("\n=== Escolha do número de grupos (silhueta: quanto maior, melhor separado) ===")
    print(tk.round(3).to_string(index=False))
    k = int(tk.sort_values("silhueta", ascending=False).iloc[0]["k"])
    print(f"\nk escolhido pela silhueta: {k}  (faixa permitida {sg.K_MIN}-{sg.K_MAX})")
    print(f"Estabilidade (ARI médio em subamostras de 80%): {sg.estabilidade(X, k):.2f}   (>= 0,7 = estável; < 0,5 = frágil)")

    rot = sg.ajustar(X, k)
    menor = int(pd.Series(rot).value_counts().min())
    if menor < 10:
        print(f"ATENÇÃO: o menor grupo tem só {menor} município(s): provável grupo de exceções (outliers), não um tipo de mercado.")
    p = sg.perfil(d, rot)
    p.to_csv(SAIDA / "perfil_grupos.csv")
    print("\n=== Perfil dos grupos (medianas) ===")
    print(p.to_string())
    d = d.assign(grupo=rot)
    usar_nomes = set(NOMES_GRUPOS) == set(range(k))
    d["nome_grupo"] = d["grupo"].map(NOMES_GRUPOS) if usar_nomes else d["grupo"].astype(str)
    print("\n=== Exemplos por grupo (5 maiores por população) ===")
    for g, x in d.groupby("grupo"):
        print(f"Grupo {g}:", ", ".join(f"{r.nome}/{r.uf}" for r in x.nlargest(5, "populacao").itertuples()))
        print("   por região:", x["regiao"].value_counts().to_dict())
    d[["cod_ibge", "nome", "uf", "regiao", "populacao", "grupo", "nome_grupo"]].to_csv(SAIDA / "municipios_grupos.csv", index=False, encoding="utf-8-sig")

    # PCA 2D só para conferir visualmente a separação (não é o agrupamento)
    Z = sg.projecao_2d(X)
    fig, ax = plt.subplots(figsize=(7, 6))
    ax.scatter(Z[:, 0], Z[:, 1], c=rot, cmap="tab10", s=8, alpha=0.7)
    ax.set_title("Municípios em 2 dimensões (PCA), cor = grupo", loc="left", fontweight="bold")
    FIG.mkdir(parents=True, exist_ok=True)
    fig.savefig(FIG / "segmentacao_pca.png", dpi=130, bbox_inches="tight")
    plt.close(fig)

    # Mapa
    if MALHA.exists():
        g = gpd.read_file(MALHA)
        col = next(c for c in ("codarea", "CD_MUN", "codigo") if c in g.columns)
        g = g.rename(columns={col: "cod_ibge"})[["cod_ibge", "geometry"]]
        g["cod_ibge"] = g["cod_ibge"].astype(str).str.zfill(7)
        g = g.merge(d[["cod_ibge", "nome_grupo"]], on="cod_ibge", how="left")
        fig, ax = plt.subplots(figsize=(9, 9))
        g[g["nome_grupo"].isna()].plot(ax=ax, color="#dcdcdc", linewidth=0)
        g[g["nome_grupo"].notna()].plot(ax=ax, column="nome_grupo", cmap="tab10", categorical=True, legend=True, linewidth=0,
                                        legend_kwds={"title": "grupo", "loc": "lower left", "frameon": False})
        ax.set_axis_off()
        ax.set_title("Segmentação de municípios por perfil de mercado", loc="left", fontsize=13, fontweight="bold")
        fig.text(0.01, 0.01, f"Cinza: fora da análise (< {sg.POP_MIN // 1000} mil hab. ou sem dados). Fontes: ANP, IBGE. Grupos = Derivado.", fontsize=7, color="gray")
        fig.savefig(FIG / "segmentacao_mapa.png", dpi=130, bbox_inches="tight")
        plt.close(fig)
    print("\nArquivos em", SAIDA)


if __name__ == "__main__":
    main()
