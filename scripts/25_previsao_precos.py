"""
Etapa 4, passo 3: previsão do preço nacional semanal de gasolina C, etanol hidratado e diesel S10.

Modelos: ingênuo (preço de hoje), tendência de 8 semanas, ETS amortecido, ARIMA(1,1,1) e GBM direto.
Validação: walk-forward a partir de jan/2022 (origem a cada 2 semanas; só vê o passado), horizontes de 1, 4, 8 e 12 semanas.
Regra: modelo só substitui a previsão ingênua se ganhar por pelo menos 3% no erro médio. Intervalos de 80% = quantis dos erros reais.

ATENÇÃO: série nacional = média das UFs ponderada por postos (Derivado). A amostra de municípios da ANP muda ao longo do tempo.
As 8 semanas sem coleta em ago–out/2020 são interpoladas (só para o ajuste; nunca entram como "real" na avaliação).

Uso:  python scripts/25_previsao_precos.py        (pip install statsmodels; leva alguns minutos)
Saída: reports/previsao/*.csv e reports/figures/previsao_<produto>.png
"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
import pandas as pd

from fuel_intel.database.conexao import conectar
from fuel_intel.ingestion.anp_precos import RAIZ
from fuel_intel.models import previsao_preco as pp
from fuel_intel.processing.cobertura import preco_nacional

PRODUTOS = ["GASOLINA_C", "ETANOL_HIDRATADO", "DIESEL_S10"]
SAIDA = RAIZ / "reports" / "previsao"
FIG = RAIZ / "reports" / "figures"
pd.set_option("display.width", 200)


def carregar() -> pd.DataFrame:
    with conectar() as con:
        cur = con.execute("SELECT produto, semana, uf, n_postos, preco_medio FROM marts.preco_semanal_uf WHERE produto = ANY(%s)", (PRODUTOS,))
        df = pd.DataFrame(cur.fetchall(), columns=["produto", "semana", "uf", "n_postos", "preco_medio"])
    df["semana"] = pd.to_datetime(df["semana"])
    nac = preco_nacional(df)                       # semanas de cobertura baixa viram NaN e são interpoladas só para o ajuste
    print(f"Semanas com cobertura insuficiente (viram buraco e não entram na avaliação): {int((~nac['cobertura_ok']).sum())}")
    return nac.pivot(index="semana", columns="produto", values="preco")[PRODUTOS]


def grafico(precos: pd.DataFrame, prev: pd.DataFrame, produto: str) -> None:
    p = prev[prev["produto"] == produto]
    hist = precos[produto].dropna().iloc[-104:]
    fig, ax = plt.subplots(figsize=(10, 4.5))
    ax.plot(hist.index, hist.values, color="#1f77b4", linewidth=1.6, label="observado (últimas 104 semanas)")
    ax.plot(p["semana"], p["previsto"], color="crimson", linewidth=1.6, label=f"previsão ({p['modelo'].iloc[0]})")
    ax.fill_between(p["semana"], p["inferior"], p["superior"], color="crimson", alpha=0.2, label="intervalo de 80% (erros da validação)")
    ax.set_title(f"{produto.replace('_', ' ').title()}: previsão de 12 semanas", loc="left", fontsize=12, fontweight="bold")
    ax.set_ylabel("R$ por litro")
    ax.grid(axis="y", alpha=0.3)
    ax.legend(frameon=False, fontsize=8)
    for lado in ("top", "right"):
        ax.spines[lado].set_visible(False)
    fig.text(0.01, 0.005, "Fonte: ANP (Real); média nacional ponderada e previsão = Derivado/Estimado. Intervalo vem de erros históricos: choques de política não são previsíveis.",
             fontsize=7, color="gray")
    fig.tight_layout(rect=(0, 0.03, 1, 1))
    FIG.mkdir(parents=True, exist_ok=True)
    fig.savefig(FIG / f"previsao_{produto.lower()}.png", dpi=130)
    plt.close(fig)


def main() -> None:
    precos = carregar()
    logs, _ = pp.painel_log(precos)
    print(f"Série: {precos.index.min():%Y-%m-%d} a {precos.index.max():%Y-%m-%d}, {len(precos)} semanas | base da previsão: última semana com dado de todos os produtos = {logs.index[-1]:%Y-%m-%d}")
    r = pp.walk_forward(precos)
    t = pp.resumo(r)
    SAIDA.mkdir(parents=True, exist_ok=True)
    t.round(4).to_csv(SAIDA / "metricas_walk_forward.csv", index=False)
    print(f"Origens/horizontes descartados por algum modelo não prever (comparação só na amostra comum): {r.attrs.get('frac_descartada', 0):.1%}")
    print(f"Origens avaliadas: {r['origem'].nunique()} | {r['origem'].min():%Y-%m-%d} a {r['origem'].max():%Y-%m-%d}")
    for p in PRODUTOS:
        print(f"\n===== {p} =====  (razão < 1 = melhor que a ingênua; MAE em R$/L)")
        x = t[t["produto"] == p].pivot(index="modelo", columns="horizonte", values=["mae_rs", "razao_vs_ingenuo"]).reindex(pp.MODELOS)
        print(x.round(3).to_string())
        print("Modelo escolhido:", pp.escolher_modelo(t, p))
    prev = pp.previsao_final(precos, r, t)
    num = prev.select_dtypes("number").columns
    prev[num] = prev[num].round(4)
    prev.to_csv(SAIDA / "previsao_12_semanas.csv", index=False)
    for p in PRODUTOS:
        grafico(precos, prev, p)
    print("\n=== Previsão (semanas 1, 4, 8, 12) ===")
    print(prev[prev["horizonte"].isin(pp.HORIZONTES)].to_string(index=False))
    print("\nArquivos em", SAIDA)


if __name__ == "__main__":
    main()
