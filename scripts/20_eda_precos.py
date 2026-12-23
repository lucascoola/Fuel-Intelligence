"""
Etapa 3, passo 1: análise exploratória dos PREÇOS (dado Real da ANP; agregações Derivadas por nós).

Objetivo: responder 4 perguntas com números e gráficos, sem modelar nada ainda:
  1. Como os preços nacionais de gasolina C, etanol e diesel S10 evoluíram?
  2. A paridade etanol/gasolina (regra do consumidor: etanol compensa abaixo de ~70%) oscilou como?
  3. Quais UFs têm a gasolina mais cara e mais barata, e com quantos postos de amostra?
  4. As UFs estão mais próximas ou mais distantes entre si ao longo do tempo (dispersão)?

Regras do projeto aplicadas aqui:
  - preço "nacional" = média das UFs ponderada pelo nº de postos pesquisados (Derivado; a ANP não publica média nacional equivalente);
  - UF só entra em ranking/dispersão com pelo menos MIN_POSTOS postos médios por semana (amostra pequena engana);
  - GLP (R$/13kg) e GNV (R$/m3) ficam de fora: unidade diferente, nunca se mistura.

Uso:  python scripts/20_eda_precos.py      (precisa do banco carregado e de: pip install matplotlib)
Saída: reports/eda/*.csv  e  reports/figures/eda_*.png
"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
import matplotlib

matplotlib.use("Agg")  # gera arquivos, sem abrir janela
import matplotlib.pyplot as plt
import pandas as pd

from fuel_intel.database.conexao import conectar
from fuel_intel.ingestion.anp_precos import RAIZ
from fuel_intel.processing.cobertura import preco_nacional

PRODUTOS = ["GASOLINA_C", "ETANOL_HIDRATADO", "DIESEL_S10"]
MIN_UFS_SEMANA = 15      # dispersão só vale em semanas com pelo menos este nº de UFs elegíveis
MIN_POSTOS = 30          # média semanal mínima de postos por UF para entrar em ranking e dispersão
SAIDA_CSV = RAIZ / "reports" / "eda"
SAIDA_FIG = RAIZ / "reports" / "figures"
FONTE = "Fonte: ANP, levantamento semanal de preços (Real). Agregação: média ponderada por nº de postos (Derivado)."


def carregar() -> pd.DataFrame:
    sql = """SELECT uf, regiao, produto, semana, n_postos, preco_medio
             FROM marts.preco_semanal_uf WHERE produto = ANY(%s)"""
    with conectar() as con:
        df = pd.DataFrame(con.execute(sql, (PRODUTOS,)).fetchall(),
                          columns=["uf", "regiao", "produto", "semana", "n_postos", "preco_medio"])
    df["semana"] = pd.to_datetime(df["semana"])
    df["preco_medio"] = df["preco_medio"].astype(float)
    df["n_postos"] = df["n_postos"].astype(int)
    return df


def media_ponderada(g: pd.DataFrame) -> pd.Series:
    return pd.Series({"preco": (g["preco_medio"] * g["n_postos"]).sum() / g["n_postos"].sum(), "postos": g["n_postos"].sum()})


def estilo(ax, titulo: str, ylabel: str):
    ax.set_title(titulo, loc="left", fontsize=12, fontweight="bold")
    ax.set_ylabel(ylabel)
    ax.grid(axis="y", alpha=0.3)
    for lado in ("top", "right"):
        ax.spines[lado].set_visible(False)


def salvar(fig, nome: str):
    SAIDA_FIG.mkdir(parents=True, exist_ok=True)
    fig.text(0.01, 0.005, FONTE, fontsize=7, color="gray")
    fig.tight_layout(rect=(0, 0.03, 1, 1))
    fig.savefig(SAIDA_FIG / nome, dpi=130)
    plt.close(fig)
    print("  figura:", SAIDA_FIG / nome)


def main() -> None:
    SAIDA_CSV.mkdir(parents=True, exist_ok=True)
    df = carregar()
    print(f"{len(df):,} linhas UF x semana x produto, {df['semana'].min():%Y-%m-%d} a {df['semana'].max():%Y-%m-%d}")

    # 1. Série nacional semanal ------------------------------------------------------------------------------
    nac = preco_nacional(df)                      # semanas de cobertura baixa viram NaN (buraco), ver processing/cobertura.py
    print(f"Semanas com cobertura insuficiente (preço nacional = NaN): {int((~nac['cobertura_ok']).sum())} (de {len(nac)} produto-semana)")
    nac = nac.drop(columns=["ufs_elegiveis", "cobertura_ok"])
    nac.to_csv(SAIDA_CSV / "preco_nacional_semanal.csv", index=False)
    todas = pd.date_range(df["semana"].min(), df["semana"].max(), freq="7D")
    faltam = todas.difference(pd.DatetimeIndex(nac["semana"].unique()))
    print(f"Semanas sem nenhum dado na pesquisa: {len(faltam)}" + (f" (de {faltam.min():%Y-%m-%d} a {faltam.max():%Y-%m-%d})" if len(faltam) else ""))
    fig, ax = plt.subplots(figsize=(10, 4.5))
    for p, g in nac.groupby("produto"):
        g = g.set_index("semana")["preco"].reindex(todas)   # semana ausente = buraco no gráfico, não linha reta inventada
        ax.plot(g.index, g.values, label=p.replace("_", " ").title(), linewidth=1.6)
    estilo(ax, "Preço ao consumidor — média nacional semanal", "R$ por litro")
    ax.legend(frameon=False)
    salvar(fig, "eda_preco_nacional.png")

    anual = nac.assign(ano=nac["semana"].dt.year).groupby(["produto", "ano"])["preco"].mean().round(3).unstack(0)
    anual_var = (anual.pct_change() * 100).round(1).add_suffix("_var_%")
    pd.concat([anual, anual_var], axis=1).to_csv(SAIDA_CSV / "preco_nacional_anual.csv")
    print("\n=== Preço médio anual (R$/L) e variação % ===")
    print(pd.concat([anual, anual_var], axis=1).to_string())

    # 2. Paridade etanol / gasolina --------------------------------------------------------------------------
    larg = nac.pivot(index="semana", columns="produto", values="preco").reindex(todas)
    paridade = (larg["ETANOL_HIDRATADO"] / larg["GASOLINA_C"] * 100).rename("paridade_pct")
    paridade.to_csv(SAIDA_CSV / "paridade_etanol_gasolina.csv")
    fig, ax = plt.subplots(figsize=(10, 4))
    ax.plot(paridade.index, paridade.values, linewidth=1.6)
    ax.axhline(70, color="crimson", linestyle="--", linewidth=1)
    ax.text(paridade.index[0], 70.5, "70%: abaixo disso, etanol tende a compensar (regra prática)", color="crimson", fontsize=8)
    estilo(ax, "Paridade etanol / gasolina C — média nacional", "% (preço etanol ÷ preço gasolina)")
    salvar(fig, "eda_paridade.png")
    print(f"\nParidade: média {paridade.mean():.1f}%, mín. {paridade.min():.1f}% ({paridade.idxmin():%Y-%m-%d}), "
          f"máx. {paridade.max():.1f}% ({paridade.idxmax():%Y-%m-%d}); semanas abaixo de 70%: {(paridade < 70).sum()} de {len(paridade)}")

    # 3. Ranking de UFs, gasolina C, últimas 52 semanas -------------------------------------------------------
    g = df[df["produto"] == "GASOLINA_C"]
    corte = g["semana"].max() - pd.DateOffset(days=357)
    ult = g[g["semana"] >= corte]
    rank = ult.groupby("uf").apply(media_ponderada, include_groups=False)
    rank["postos_medios_por_semana"] = ult.groupby("uf")["n_postos"].mean().round(1)
    rank["amostra_ok"] = rank["postos_medios_por_semana"] >= MIN_POSTOS
    rank = rank.drop(columns="postos").rename(columns={"preco": "preco_medio_52s"}).sort_values("preco_medio_52s")
    rank.round(3).to_csv(SAIDA_CSV / "ranking_uf_gasolina_52s.csv")
    fig, ax = plt.subplots(figsize=(8, 7))
    cores = ["#1f77b4" if ok else "#c7c7c7" for ok in rank["amostra_ok"]]
    ax.barh(rank.index, rank["preco_medio_52s"], color=cores)
    ax.set_xlim(rank["preco_medio_52s"].min() * 0.95, rank["preco_medio_52s"].max() * 1.02)
    estilo(ax, f"Gasolina C por UF — média das últimas 52 semanas\n(cinza = menos de {MIN_POSTOS} postos/semana, amostra pequena)", "")
    ax.set_xlabel("R$ por litro")
    ax.grid(axis="x", alpha=0.3)
    salvar(fig, "eda_ranking_uf_gasolina.png")
    print("\n=== Gasolina C por UF, últimas 52 semanas ===")
    print(rank.round(2).to_string())

    # 4. Dispersão entre UFs ----------------------------------------------------------------------------------
    medios = g.groupby("uf")["n_postos"].mean()
    ufs_ok = medios[medios >= MIN_POSTOS].index
    if len(ufs_ok) < 3:
        print(f"\nDispersão: só {len(ufs_ok)} UFs com ≥ {MIN_POSTOS} postos/semana; reduza MIN_POSTOS para comparar.")
        return
    d = g[g["uf"].isin(ufs_ok)].pivot(index="semana", columns="uf", values="preco_medio")
    d = d[d.notna().sum(axis=1) >= MIN_UFS_SEMANA]   # semana com poucas UFs gera amplitude falsa (ex.: 0,00)
    d = d.reindex(todas)
    disp = pd.DataFrame({"min": d.min(axis=1), "max": d.max(axis=1), "amplitude": d.max(axis=1) - d.min(axis=1),
                         "cv_pct": d.std(axis=1) / d.mean(axis=1) * 100})
    disp.round(3).to_csv(SAIDA_CSV / "dispersao_uf_gasolina.csv")
    fig, ax = plt.subplots(figsize=(10, 4))
    ax.plot(disp.index, disp["amplitude"].values, linewidth=1.6)
    estilo(ax, f"Gasolina C: diferença entre a UF mais cara e a mais barata\n(só UFs com ≥ {MIN_POSTOS} postos/semana: {len(ufs_ok)} UFs)", "R$ por litro")
    salvar(fig, "eda_dispersao_uf.png")
    print(f"\nDispersão (UFs com amostra ok: {len(ufs_ok)}): amplitude média {disp['amplitude'].mean():.2f} R$/L, "
          f"mín. {disp['amplitude'].min():.2f}, máx. {disp['amplitude'].max():.2f}")
    print("\nArquivos CSV em", SAIDA_CSV)


if __name__ == "__main__":
    main()
