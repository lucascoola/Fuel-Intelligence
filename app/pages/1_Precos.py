"""Página Preços: série por UF, ranking de UFs e dispersão entre UFs."""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import numpy as np
import pandas as pd
import plotly.graph_objects as go
import streamlit as st

import utils as u

u.configurar("Preços")
st.title("Preços por UF")

uf = u.carregar("preco_semanal_uf")
produto = st.sidebar.radio("Produto", [p for p in u.NOMES if p in set(uf["produto"])], format_func=lambda p: f"{u.NOMES[p]} ({u.UNIDADES[p]})")
UN = u.UNIDADES[produto]
d = uf[uf["produto"] == produto]
semanas = pd.date_range(d["semana"].min(), d["semana"].max(), freq="7D")
ini, fim = st.sidebar.select_slider("Período", options=list(semanas), value=(semanas[0], semanas[-1]), format_func=lambda x: f"{x:%m/%Y}")
d = d[(d["semana"] >= ini) & (d["semana"] <= fim)]

postos_medios = d.groupby("uf")["n_postos"].mean()
elegiveis = postos_medios[postos_medios >= u.min_postos(produto)].index
esconder = st.sidebar.checkbox(f"Ocultar UFs com menos de {u.min_postos(produto)} postos/semana (amostra pequena)", value=True)
ufs_validas = sorted(elegiveis if esconder else postos_medios.index)
ufs = st.sidebar.multiselect("UFs", ufs_validas, default=[x for x in ["SP", "RJ", "MG", "BA", "RS"] if x in ufs_validas])
st.sidebar.caption("A ANP pesquisa uma amostra de municípios por semana. Médias de UFs com poucos postos oscilam muito.")

aba1, aba2, aba3 = st.tabs(["Série por UF", "Ranking", "Dispersão entre UFs"])

with aba1:
    fig = go.Figure()
    for x in ufs:
        s = d[d["uf"] == x].set_index("semana")["preco_medio"].reindex(pd.date_range(ini, fim, freq="7D"))
        fig.add_trace(go.Scatter(x=s.index, y=s.values, name=x, mode="lines", connectgaps=False,
                                 hovertemplate="%{x|%d/%m/%Y}<br>R$ %{y:.2f}<extra>" + x + "</extra>"))
    fig.update_layout(height=450, margin=dict(l=0, r=0, t=10, b=0), yaxis_title=UN, hovermode="x unified", plot_bgcolor="white")
    fig.update_yaxes(gridcolor="#e8ecef")
    st.plotly_chart(fig, width="stretch")
    if not ufs:
        st.warning("Selecione ao menos uma UF na barra lateral.")

with aba2:
    ult = d[d["semana"] >= d["semana"].max() - pd.DateOffset(days=357)]
    rank = ult.groupby("uf").apply(lambda g: pd.Series({"preco": (g["preco_medio"] * g["n_postos"]).sum() / g["n_postos"].sum(),
                                                         "postos_por_semana": g["n_postos"].mean()}), include_groups=False).sort_values("preco")
    rank["amostra_ok"] = rank["postos_por_semana"] >= u.min_postos(produto)
    st.markdown(f"**{u.NOMES[produto]}: preço médio das últimas 52 semanas do período escolhido.** Barras cinza = amostra pequena.")
    fig = go.Figure(go.Bar(x=rank["preco"], y=rank.index, orientation="h", marker_color=["#1f77b4" if ok else "#c7c7c7" for ok in rank["amostra_ok"]],
                           customdata=rank["postos_por_semana"].round(0), hovertemplate="%{y}: R$ %{x:.2f}<br>%{customdata} postos/semana<extra></extra>"))
    fig.update_layout(height=650, margin=dict(l=0, r=0, t=10, b=0), xaxis=dict(range=[rank["preco"].min() * 0.95, rank["preco"].max() * 1.02], title=UN),
                      plot_bgcolor="white")
    fig.update_xaxes(gridcolor="#e8ecef")
    st.plotly_chart(fig, width="stretch")
    st.download_button("Baixar ranking (CSV)", rank.round(3).to_csv().encode("utf-8-sig"), file_name=f"ranking_{produto.lower()}.csv", mime="text/csv")

with aba3:
    m = uf[uf["produto"] == produto]
    ok = m.groupby("uf")["n_postos"].mean()
    ok = ok[ok >= u.min_postos(produto)].index
    p = m[m["uf"].isin(ok)].pivot(index="semana", columns="uf", values="preco_medio")
    p = p[p.notna().sum(axis=1) >= u.MIN_UFS_SEMANA].reindex(pd.date_range(m["semana"].min(), m["semana"].max(), freq="7D"))
    amp = (p.max(axis=1) - p.min(axis=1))
    fig = go.Figure(go.Scatter(x=amp.index, y=amp.values, line=dict(color=u.CORES[produto], width=2), connectgaps=False,
                               hovertemplate="%{x|%d/%m/%Y}<br>diferença R$ %{y:.2f}<extra></extra>"))
    fig.update_layout(height=400, margin=dict(l=0, r=0, t=10, b=0), yaxis_title=UN, plot_bgcolor="white")
    fig.update_yaxes(gridcolor="#e8ecef")
    st.markdown(f"**Diferença entre a UF mais cara e a mais barata** ({u.NOMES[produto]}). Só UFs com amostra suficiente ({len(ok)} UFs), e só semanas com pelo menos {u.MIN_UFS_SEMANA} UFs.")
    st.plotly_chart(fig, width="stretch")
    st.caption(f"Média da diferença: R$ {amp.mean():.2f} ({UN}). Mostra quanto os preços se afastam entre estados, sem explicar por quê (frete, impostos e margens não foram isolados).")

u.rodape()
