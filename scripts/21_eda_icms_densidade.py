"""
Etapa 3, passo 2: (A) o preço reagiu às mudanças do ICMS ad rem?  (B) como é a densidade de postos pelos municípios?

(A) ICMS ad rem (CONFAZ, Real) x preço nacional (ANP, Real; média ponderada = Derivado).
    Para cada data de vigência com ICMS anterior comparável (2024-02, 2025-02, 2026-01) comparamos o preço médio nas
    6 semanas ANTES com as 6 semanas DEPOIS e dividimos pela mudança do ICMS (repasse aparente).
    Controle: o ETANOL HIDRATADO, que não teve mudança de ad rem nessas datas, mostra quanto o preço mexeu "por outros motivos".
    ATENÇÃO: isto NÃO prova causa. Preço da refinaria, câmbio, mistura de etanol e margens mudam ao mesmo tempo.
    Antes de mai/2023 o ICMS era percentual por estado (não carregado): fora desta análise.
    A tabela mapeia GASOLINA_ANIDRO -> gasolina C e DIESEL_BIODIESEL -> diesel S10, como está no arquivo de referência.

(B) Densidade de postos: usa marts.mercado_municipio (postos do cadastro ANP; população IBGE; vendas ANP).
    Só municípios com população >= 20 mil entram nas medianas (municípios minúsculos geram razões instáveis).

Uso:  python scripts/21_eda_icms_densidade.py
Saída: reports/eda/*.csv e reports/figures/eda_*.png
"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd

from fuel_intel.database.conexao import conectar
from fuel_intel.ingestion.anp_precos import RAIZ

SAIDA_CSV = RAIZ / "reports" / "eda"
SAIDA_FIG = RAIZ / "reports" / "figures"
JANELA_SEMANAS = 6
POP_MIN_MEDIANA = 20_000
POP_MIN_RANKING = 100_000
MAPA_ICMS = {"GASOLINA_ANIDRO": "GASOLINA_C", "DIESEL_BIODIESEL": "DIESEL_S10"}
FONTE = "Fontes: ANP, CONFAZ, IBGE (Real). Razões e médias ponderadas: Derivado."


def consulta(sql: str, params=None) -> pd.DataFrame:
    with conectar() as con:
        cur = con.execute(sql, params)
        return pd.DataFrame(cur.fetchall(), columns=[c.name for c in cur.description])


def salvar(fig, nome: str):
    SAIDA_FIG.mkdir(parents=True, exist_ok=True)
    fig.text(0.01, 0.005, FONTE, fontsize=7, color="gray")
    fig.tight_layout(rect=(0, 0.03, 1, 1))
    fig.savefig(SAIDA_FIG / nome, dpi=130)
    plt.close(fig)
    print("  figura:", SAIDA_FIG / nome)


def limpar(ax, titulo: str):
    ax.set_title(titulo, loc="left", fontsize=12, fontweight="bold")
    ax.grid(axis="y", alpha=0.3)
    for lado in ("top", "right"):
        ax.spines[lado].set_visible(False)


# ------------------------------------------------------------------------------------------------------------------
def parte_a() -> None:
    print("\n##### A. ICMS ad rem x preço #####")
    df = consulta("""SELECT produto, semana, n_postos, preco_medio FROM marts.preco_semanal_uf
                     WHERE produto IN ('GASOLINA_C', 'DIESEL_S10', 'ETANOL_HIDRATADO')""")
    df["semana"] = pd.to_datetime(df["semana"])
    df["w"] = df["preco_medio"].astype(float) * df["n_postos"].astype(float)
    nac = df.groupby(["produto", "semana"]).agg(w=("w", "sum"), n=("n_postos", "sum"))
    nac["preco"] = nac["w"] / nac["n"].astype(float)
    nac = nac["preco"].unstack(0)
    nac.index = pd.DatetimeIndex(nac.index)

    icms = consulta("SELECT produto, valor, vigencia_inicio FROM core.icms_ad_rem ORDER BY produto, vigencia_inicio")
    icms["produto"] = icms["produto"].map(MAPA_ICMS)
    icms = icms.dropna(subset=["produto"])
    icms["valor"] = icms["valor"].astype(float)
    icms["vigencia_inicio"] = pd.to_datetime(icms["vigencia_inicio"])
    ultima = nac.index.max()

    linhas = []
    for prod, g in icms.groupby("produto"):
        g = g.sort_values("vigencia_inicio").reset_index(drop=True)
        for i in range(1, len(g)):
            d, delta = g.loc[i, "vigencia_inicio"], g.loc[i, "valor"] - g.loc[i - 1, "valor"]
            fim = d + pd.DateOffset(days=7 * (JANELA_SEMANAS + 1))
            if fim > ultima:   # vigência futura ou sem semanas suficientes depois
                continue
            antes = nac.loc[d - pd.DateOffset(days=7 * JANELA_SEMANAS): d - pd.DateOffset(days=1)]
            depois = nac.loc[d + pd.DateOffset(days=7): fim]
            if len(antes) < 4 or len(depois) < 4:
                linhas.append({"produto": prod, "vigencia": d.date(), "delta_icms": round(delta, 4), "obs": "semanas insuficientes na pesquisa"})
                continue
            dp = depois[prod].mean() - antes[prod].mean()
            dc = depois["ETANOL_HIDRATADO"].mean() - antes["ETANOL_HIDRATADO"].mean()
            linhas.append({"produto": prod, "vigencia": d.date(), "delta_icms": round(delta, 4), "preco_antes": round(antes[prod].mean(), 3),
                           "preco_depois": round(depois[prod].mean(), 3), "delta_preco": round(dp, 3),
                           "repasse_aparente": round(dp / delta, 2), "delta_etanol_controle": round(dc, 3), "obs": ""})
    tab = pd.DataFrame(linhas)
    SAIDA_CSV.mkdir(parents=True, exist_ok=True)
    tab.to_csv(SAIDA_CSV / "icms_vs_preco_janelas.csv", index=False)
    print(f"Janela: {JANELA_SEMANAS} semanas antes x {JANELA_SEMANAS} depois. 'repasse_aparente' = delta_preco / delta_icms (1,0 = repasse integral).")
    print(tab.to_string(index=False) if len(tab) else "Nenhuma mudança com semanas suficientes.")

    # Gráfico: preço semanal x degraus do ICMS (eixo direito)
    desde = pd.Timestamp("2023-01-01")
    fig, axes = plt.subplots(2, 1, figsize=(10, 7), sharex=True)
    for ax, prod, nome in zip(axes, ["GASOLINA_C", "DIESEL_S10"], ["Gasolina C", "Diesel S10"]):
        p = nac[prod].loc[desde:]
        ax.plot(p.index, p.values, color="#1f77b4", linewidth=1.6, label=f"{nome}: preço ao consumidor (R$/L)")
        ax2 = ax.twinx()
        g = icms[icms["produto"] == prod]
        ax2.step(g["vigencia_inicio"], g["valor"], where="post", color="crimson", linewidth=1.4, label="ICMS ad rem (R$/L)")
        ax2.set_xlim(desde, ultima + pd.DateOffset(days=30))
        ax2.set_ylim(0, max(g["valor"].max() * 1.25, 1))
        limpar(ax, f"{nome}: preço e ICMS ad rem")
        ax.set_ylabel("Preço (R$/L)")
        ax2.set_ylabel("ICMS (R$/L)", color="crimson")
        ax2.spines["top"].set_visible(False)
        h1, l1 = ax.get_legend_handles_labels()
        h2, l2 = ax2.get_legend_handles_labels()
        ax.legend(h1 + h2, l1 + l2, frameon=False, loc="upper left", fontsize=8)
    salvar(fig, "eda_icms_vs_preco.png")


# ------------------------------------------------------------------------------------------------------------------
def parte_b() -> None:
    print("\n##### B. Densidade de postos por município #####")
    m = consulta("SELECT * FROM marts.mercado_municipio")
    for c in ("populacao", "postos_por_100mil_hab", "litros_otto_por_posto_mes", "litros_otto_por_habitante", "n_postos_anp"):
        m[c] = pd.to_numeric(m[c], errors="coerce")
    ano_pop = m["ano_pop"].iloc[0]
    print(f"Municípios: {len(m)} | com população: {m['populacao'].notna().sum()} | população ref. {ano_pop}, vendas ref. {m['ano_vendas'].iloc[0]}")
    base = m[m["populacao"] >= POP_MIN_MEDIANA].copy()
    print(f"Municípios com >= {POP_MIN_MEDIANA:,} habitantes: {len(base)}")
    print("Postos por 100 mil hab. (todos esses municípios):", base["postos_por_100mil_hab"].describe().round(1).to_dict())

    por_uf = base.groupby("uf").agg(municipios=("cod_ibge", "count"), mediana_postos_100mil=("postos_por_100mil_hab", "median"),
                                    mediana_litros_posto_mes=("litros_otto_por_posto_mes", "median")).round(1).sort_values("mediana_postos_100mil")
    por_uf.to_csv(SAIDA_CSV / "densidade_postos_por_uf.csv")
    print("\n=== Mediana por UF (municípios >= 20 mil hab.) ===")
    print(por_uf.to_string())

    grandes = m[m["populacao"] >= POP_MIN_RANKING].dropna(subset=["postos_por_100mil_hab"]).sort_values("postos_por_100mil_hab")
    cols = ["nome", "uf", "populacao", "n_postos_anp", "postos_por_100mil_hab", "litros_otto_por_posto_mes"]
    grandes[cols].to_csv(SAIDA_CSV / "densidade_municipios_grandes.csv", index=False)
    print(f"\n=== {POP_MIN_RANKING:,}+ habitantes ({len(grandes)} municípios): 12 com MENOS postos por 100 mil hab. ===")
    print(grandes[cols].head(12).to_string(index=False))
    print("\n=== 12 com MAIS postos por 100 mil hab. ===")
    print(grandes[cols].tail(12).to_string(index=False))

    capitais = ["Salvador", "Goiânia", "Rio de Janeiro", "São Paulo", "Curitiba", "Belo Horizonte", "Fortaleza", "Manaus", "Brasília", "Porto Alegre", "Recife"]
    cap = m[m["nome"].isin(capitais) & (m["populacao"] >= POP_MIN_RANKING)]
    print("\n=== Capitais selecionadas ===")
    print(cap[cols].sort_values("postos_por_100mil_hab").to_string(index=False))

    fig, axes = plt.subplots(1, 2, figsize=(12, 5))
    ax = axes[0]
    ax.hist(base["postos_por_100mil_hab"].dropna().clip(upper=base["postos_por_100mil_hab"].quantile(0.99)), bins=40, color="#1f77b4")
    limpar(ax, f"Postos por 100 mil hab.\n(municípios ≥ {POP_MIN_MEDIANA // 1000} mil hab.)")
    ax.set_xlabel("postos por 100 mil habitantes (cauda cortada no percentil 99)")
    ax = axes[1]
    ok = base[(base["n_postos_anp"] > 0)]
    ax.scatter(ok["populacao"], ok["n_postos_anp"], s=6, alpha=0.4)
    ax.set_xscale("log")
    ax.set_yscale("log")
    limpar(ax, "Postos x população (escala log)")
    ax.set_xlabel("população")
    ax.set_ylabel("postos no cadastro ANP")
    salvar(fig, "eda_densidade_postos.png")


if __name__ == "__main__":
    parte_a()
    parte_b()
    print("\nCSVs em", SAIDA_CSV)
