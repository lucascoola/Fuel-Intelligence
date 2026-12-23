"""Página Anomalias: alertas agregados de preço e de vendas. Candidatos a investigação, não erros confirmados."""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import numpy as np
import plotly.express as px
import streamlit as st

import utils as u

u.configurar("Anomalias", "🔎")
st.title("Anomalias")
st.warning("**Alertas são candidatos a investigação, não erros confirmados.** Um preço ou volume fora do padrão pode ser real (posto de rodovia, base de distribuição, reajuste que o posto ainda não repassou). "
           "Aqui só aparecem agregados por UF e município. Nenhum posto é identificado.")

st.caption("Cobertura: preços de gasolina comum, etanol hidratado e diesel S10; vendas de gasolina+etanol e diesel.")
aba1, aba2 = st.tabs(["Preços (posto × semana)", "Vendas (município × ano)"])


def aba_precos():
    try:
        a = u.carregar("alertas_preco_agregado")
    except FileNotFoundError:
        st.info("Rode scripts/23_anomalias_precos.py e depois scripts/27_exportar_dados_app.py para ver esta aba.")
        return
    produto = st.radio("Produto", u.PRINCIPAIS, format_func=u.NOMES.get, horizontal=True)
    x = a[a["produto"] == produto]
    x = x[x["nivel"].isin(["confirmado", "so_regra"])]
    c1, c2 = st.columns(2)
    por_ano = x.assign(ano=x["ano_mes"].dt.year).groupby(["ano", "motivo"])["alertas"].sum().reset_index()
    fig = px.bar(por_ano, x="ano", y="alertas", color="motivo", color_discrete_sequence=["#1f77b4", "#e08214", "#7f7f7f", "#2ca02c"])
    fig.update_layout(height=380, margin=dict(l=0, r=0, t=30, b=0), title="Alertas por ano e motivo", legend=dict(orientation="h", y=-0.25, title=""), plot_bgcolor="white")
    c1.plotly_chart(fig, width="stretch")
    por_mes = x.groupby("ano_mes")["alertas"].sum().reset_index()
    fig = px.line(por_mes, x="ano_mes", y="alertas")
    fig.update_traces(line_color=u.CORES[produto])
    fig.update_layout(height=380, margin=dict(l=0, r=0, t=30, b=0), title="Alertas por mês", plot_bgcolor="white", xaxis_title="", yaxis_title="alertas")
    c2.plotly_chart(fig, width="stretch")
    por_uf = x.groupby("uf")["alertas"].sum().sort_values(ascending=False).reset_index()
    st.markdown("**Alertas por UF (contagem absoluta; UFs com mais postos pesquisados têm naturalmente mais alertas)**")
    st.bar_chart(por_uf.set_index("uf"), height=260)
    st.caption("Regra: z-score robusto ajustado pelo nível habitual do posto ≥ 4 e desvio ≥ 10%. Só desvios de pelo menos 10 a 15% são detectáveis. "
               "Picos mensais coincidem com períodos de mudança rápida de preço: parte dos alertas é defasagem de repasse.")

def aba_vendas():
    try:
        v = u.carregar("alertas_vendas_municipio")
    except FileNotFoundError:
        st.info("Rode scripts/24_anomalias_vendas.py e depois scripts/27_exportar_dados_app.py para ver esta aba.")
        return
    st.markdown("Municípios cujas vendas por habitante destoam de municípios parecidos (mesma UF e faixa de população). "
                "**Litros por habitante alto não prova erro**: pode ser base de distribuição ou posto de rodovia.")
    grupo = st.radio("Grupo", ["OTTO", "DIESEL"], format_func=lambda g: "Gasolina + etanol" if g == "OTTO" else "Diesel", horizontal=True)
    tipo = st.multiselect("Tipo", ["estrutural", "pontual"], default=["estrutural"])
    w = v[(v["grupo"] == grupo) & (v["tipo"].isin(tipo))]
    res = (w.groupby(["cod_ibge", "nome", "uf"]).agg(anos_com_alerta=("ano", "nunique"), populacao=("populacao", "last"),
                                                      razao_mediana=("razao", "median"), postos_cadastro=("n_postos", "last")).reset_index())
    res = res.assign(_dist=res["razao_mediana"].clip(lower=1e-6).apply(lambda r: abs(np.log(r)))).sort_values("_dist", ascending=False).drop(columns="_dist")
    st.dataframe(res.rename(columns={"nome": "Município", "uf": "UF", "anos_com_alerta": "Anos com alerta", "populacao": "População",
                                     "razao_mediana": "Vendas ÷ esperado (mediana)", "postos_cadastro": "Postos no cadastro"}).drop(columns="cod_ibge"),
                 hide_index=True, width="stretch")
    st.caption("'Vendas ÷ esperado' compara com a mediana de municípios da mesma UF e faixa de população no mesmo ano. Estrutural = alerta em pelo menos 60% dos anos analisados. "
               "Anos analisados: 2015–2021 e 2024 (população do IBGE indisponível em 2022–2023).")
with aba1:
    aba_precos()
with aba2:
    aba_vendas()
u.rodape("Anomalias: cálculo próprio (Derivado).")
