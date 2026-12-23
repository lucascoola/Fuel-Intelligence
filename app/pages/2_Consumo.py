"""Página Consumo: vendas de todos os combustíveis (ANP). Por UF e mês, e por município no último ano."""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import pandas as pd
import plotly.express as px
import streamlit as st

import utils as u

u.configurar("Consumo", "🛢️")
st.title("Consumo de combustíveis")
st.markdown("Vendas das distribuidoras, publicadas pela ANP. **É o melhor retrato público de consumo, mas é venda das distribuidoras, não consumo final**, "
            "e a atribuição a UF e município pode não coincidir com o lugar onde o combustível é usado.")
try:
    v = u.carregar("consumo_uf_mensal")
    pop = u.carregar("populacao_uf_ano")
    mun = u.carregar("consumo_municipio_ultimo_ano")
except FileNotFoundError:
    st.info("Rode scripts/27_exportar_dados_app.py para gerar os dados desta página.")
    st.stop()


def nome(p: str) -> str:
    return p.replace("_", " ").title().replace("Glp", "GLP").replace("Gnv", "GNV")


todos = sorted(v["produto"].unique())
completos = v.groupby("ano")["mes"].nunique()
anos_ok = [int(a) for a in completos[completos == 12].index]
ano_parcial = [int(a) for a in completos[completos < 12].index]
ult_ano = max(anos_ok)
tamanho = v[v["ano"] == ult_ano].groupby("produto")["volume_m3"].sum().sort_values(ascending=False)

st.sidebar.markdown("**Filtros**")
produtos = st.sidebar.multiselect("Produtos", todos, default=list(tamanho.index[:4]), format_func=nome)
ufs = st.sidebar.multiselect("UFs (vazio = Brasil)", sorted(v["uf"].unique()))
st.sidebar.caption("Unidade da fonte: m³ por produto (inclusive GLP). Anos incompletos ficam de fora das comparações anuais"
                   + (f" (em andamento: {', '.join(map(str, ano_parcial))})." if ano_parcial else "."))
d = v[v["produto"].isin(produtos)]
if ufs:
    d = d[d["uf"].isin(ufs)]
escopo = ", ".join(ufs) if ufs else "Brasil"

aba1, aba2, aba3, aba4, aba5 = st.tabs(["Evolução anual", "Composição", "Por UF", "Sazonalidade", "Municípios"])

with aba1:
    a = d[d["ano"].isin(anos_ok)].groupby(["ano", "produto"])["volume_m3"].sum().reset_index()
    a["milhoes_m3"] = a["volume_m3"] / 1e6
    a["Produto"] = a["produto"].map(nome)
    fig = px.line(a, x="ano", y="milhoes_m3", color="Produto", markers=True)
    fig.update_layout(height=430, margin=dict(l=0, r=0, t=10, b=0), yaxis_title="milhões de m³ por ano", xaxis_title="", plot_bgcolor="white", legend=dict(orientation="h", y=1.1, title=""))
    fig.update_yaxes(gridcolor="#e8ecef")
    st.plotly_chart(fig, width="stretch")
    st.caption(f"{escopo} · anos completos ({min(anos_ok)}–{ult_ano}).")
    ultimos = a[a["ano"] == ult_ano].set_index("produto")["milhoes_m3"]
    antes = a[a["ano"] == ult_ano - 1].set_index("produto")["milhoes_m3"]
    var = ((ultimos / antes - 1) * 100).round(1).rename("Variação sobre o ano anterior (%)")
    st.dataframe(pd.DataFrame({f"{ult_ano} (milhões de m³)": ultimos.round(2), var.name: var}).rename(index=nome), width="stretch")

with aba2:
    a = d[d["ano"].isin(anos_ok)].groupby(["ano", "produto"])["volume_m3"].sum().reset_index()
    a["participação (%)"] = a["volume_m3"] / a.groupby("ano")["volume_m3"].transform("sum") * 100
    a["Produto"] = a["produto"].map(nome)
    fig = px.area(a, x="ano", y="participação (%)", color="Produto")
    fig.update_layout(height=430, margin=dict(l=0, r=0, t=10, b=0), xaxis_title="", plot_bgcolor="white", legend=dict(orientation="h", y=1.1, title=""))
    st.plotly_chart(fig, width="stretch")
    st.caption("Participação dentro dos produtos selecionados na barra lateral. Somar produtos em m³ é uma comparação de volume físico, não de energia.")

with aba3:
    anos_pop = sorted(set(pop["ano"]) & set(anos_ok))
    c1, c2 = st.columns(2)
    p1 = c1.selectbox("Produto", todos, format_func=nome, index=todos.index(tamanho.index[0]))
    a1 = c2.selectbox("Ano", anos_pop, index=len(anos_pop) - 1)
    x = v[(v["produto"] == p1) & (v["ano"] == a1)].groupby("uf")["volume_m3"].sum().reset_index().merge(pop[pop["ano"] == a1][["uf", "populacao"]], on="uf")
    x["m3_por_mil_hab"] = x["volume_m3"] / x["populacao"] * 1000
    x = x.sort_values("m3_por_mil_hab")
    fig = px.bar(x, x="m3_por_mil_hab", y="uf", orientation="h", color_discrete_sequence=["#1f77b4"])
    fig.update_layout(height=650, margin=dict(l=0, r=0, t=10, b=0), xaxis_title="m³ por mil habitantes (= litros por habitante)", yaxis_title="", plot_bgcolor="white")
    fig.update_xaxes(gridcolor="#e8ecef")
    st.plotly_chart(fig, width="stretch")
    st.caption(f"{nome(p1)}, {a1}. Venda ÷ população do IBGE. UFs que concentram distribuidoras ou refino podem aparecer acima do consumo real. População indisponível em 2022 e 2023.")

with aba4:
    p2 = st.selectbox("Produto", todos, format_func=nome, index=todos.index(tamanho.index[0]), key="saz")
    base = v[(v["produto"] == p2) & (v["ano"].isin(anos_ok[-5:]))]
    if ufs:
        base = base[base["uf"].isin(ufs)]
    m = base.groupby(["ano", "mes"])["volume_m3"].sum().reset_index()
    m["indice"] = m["volume_m3"] / m.groupby("ano")["volume_m3"].transform("mean")
    saz = m.groupby("mes")["indice"].mean().reset_index()
    fig = px.bar(saz, x="mes", y="indice", color_discrete_sequence=["#1f77b4"])
    fig.add_hline(y=1, line_dash="dash", line_color="gray")
    fig.update_layout(height=380, margin=dict(l=0, r=0, t=10, b=0), xaxis=dict(tickmode="array", tickvals=list(range(1, 13)), ticktext=["jan", "fev", "mar", "abr", "mai", "jun", "jul", "ago", "set", "out", "nov", "dez"], title=""),
                      yaxis_title="índice (1,00 = média do ano)", plot_bgcolor="white")
    st.plotly_chart(fig, width="stretch")
    st.caption(f"{nome(p2)} · {escopo} · média dos últimos {len(anos_ok[-5:])} anos completos. Meses mais longos (31 dias) têm índice naturalmente um pouco maior.")

with aba5:
    prod_m = sorted(mun["produto"].unique())
    pad = prod_m.index("GASOLINA_C") if "GASOLINA_C" in prod_m else 0
    p3 = st.selectbox("Produto", prod_m, index=pad, format_func=nome, key="mun")
    pop_min = st.select_slider("População mínima", [5_000, 20_000, 50_000, 100_000], value=20_000, format_func=lambda x: f"{x:,}".replace(",", "."))
    z = mun[(mun["produto"] == p3) & (mun["populacao"] >= pop_min)].copy()
    z["por_habitante"] = z["quantidade"] / z["populacao"]
    unidade = z["unidade"].iloc[0] if len(z) else ""
    st.markdown(f"**{nome(p3)} em {int(mun['ano'].iloc[0])}: {unidade} por habitante** · {len(z):,} municípios".replace(",", "."))
    cols = ["nome", "uf", "populacao", "por_habitante"]
    ren = {"nome": "Município", "uf": "UF", "populacao": "População", "por_habitante": f"{unidade}/habitante"}
    def tabela(d: pd.DataFrame) -> pd.DataFrame:
        d = d[cols].copy()
        d["populacao"] = d["populacao"].map(lambda x: f"{int(x):,}".replace(",", "."))          # 29392 -> 29.392
        d["por_habitante"] = d["por_habitante"].map(lambda x: f"{x:,.1f}".replace(",", "X").replace(".", ",").replace("X", "."))
        return d.rename(columns=ren)

    c1, c2 = st.columns(2)
    c1.markdown("**Maiores**")
    c1.dataframe(tabela(z.nlargest(15, "por_habitante")), hide_index=True, width="stretch")
    c2.markdown("**Menores**")
    c2.dataframe(tabela(z.nsmallest(15, "por_habitante")), hide_index=True, width="stretch")
    st.caption("Valores muito altos costumam indicar base de distribuição ou posto de rodovia; muito baixos, periferias que abastecem na cidade vizinha (hipóteses, não verificadas). "
               "GLP vem em kg (P13 = botijão de 13 kg; OUTROS = demais embalagens).")
u.rodape("Vendas: ANP (Real). Razões por habitante = Derivado.")
