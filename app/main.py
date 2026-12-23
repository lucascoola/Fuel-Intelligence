"""Fuel Intelligence — Visão geral (página inicial). Rodar com:  streamlit run app/main.py"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import pandas as pd
import plotly.graph_objects as go
import streamlit as st

import utils as u

u.configurar("Visão geral")
st.title("Fuel Intelligence")
st.markdown("**Inteligência de mercado de combustíveis no Brasil**, com dados públicos da ANP, IBGE, Banco Central e CONFAZ.")

nac = u.carregar("preco_nacional_semanal")
presentes = set(nac["produto"].unique())
largo = nac.pivot(index="semana", columns="produto", values="preco")
largo = largo.reindex(pd.date_range(largo.index.min(), largo.index.max(), freq="7D"))
ultima = largo.index.max()

grupo = st.radio("Grupo de produtos (cada grupo tem a sua unidade; nunca misturamos unidades)", list(u.GRUPOS), horizontal=True)
produtos = [p for p in u.GRUPOS[grupo] if p in presentes]
st.subheader(f"Preço nacional · semana de {ultima:%d/%m/%Y}")
cols = st.columns(max(len(produtos), 1) + (1 if grupo.startswith("Combust") else 0))
for col, p in zip(cols, produtos):
    s = largo[p].dropna()
    v4, v52 = u.variacao(largo[p], 4), u.variacao(largo[p], 52)
    col.metric(u.NOMES[p], f"{u.brl(s.iloc[-1])} {u.UNIDADES[p].replace('R$', '').strip()}", f"{v4:+.1f}% em 4 semanas" if v4 is not None else None)
    col.caption((f"{v52:+.1f}% em 52 semanas" if v52 is not None else "") + f" · último dado: {s.index[-1]:%d/%m/%Y}")
if grupo.startswith("Combust"):
    paridade = (largo["ETANOL_HIDRATADO"] / largo["GASOLINA_C"] * 100).dropna()
    cols[len(produtos)].metric("Paridade etanol / gasolina", f"{paridade.iloc[-1]:.1f}%", f"média histórica {paridade.mean():.1f}%", delta_color="off")
    cols[len(produtos)].caption("Abaixo de ~70%, o etanol tende a compensar (regra prática).")

st.subheader("Evolução semanal")
escolhidos = st.multiselect("Produtos", produtos, default=[p for p in produtos if p in u.PRINCIPAIS] or produtos, format_func=u.NOMES.get)
desde = st.slider("A partir de", min_value=largo.index.min().to_pydatetime(), max_value=ultima.to_pydatetime(),
                  value=largo.index.min().to_pydatetime(), format="MM/YYYY")
fig = go.Figure()
for p in escolhidos:
    s = largo[p].loc[desde:]
    fig.add_trace(go.Scatter(x=s.index, y=s.values, name=u.NOMES[p], mode="lines", line=dict(color=u.CORES[p], width=2), connectgaps=False,
                             hovertemplate="%{x|%d/%m/%Y}<br>R$ %{y:.2f}<extra>" + u.NOMES[p] + "</extra>"))
unidade = u.UNIDADES[produtos[0]] if produtos else ""
fig.update_layout(height=430, margin=dict(l=0, r=0, t=10, b=0), yaxis_title=unidade, hovermode="x unified",
                  legend=dict(orientation="h", y=1.08), plot_bgcolor="white")
fig.update_yaxes(gridcolor="#e8ecef")
st.plotly_chart(fig, width="stretch")
st.info("Semanas sem coleta da ANP (por exemplo, ago a out de 2020) e semanas de **cobertura insuficiente** (poucas UFs com amostra, que distorceriam a média nacional) "
        "aparecem como interrupção na linha, não como dado inventado.")

st.markdown("**Navegue pelas páginas no menu à esquerda.** Cada análise informa se o dado é *Real*, *Derivado* ou *Estimado* e quais são as limitações. "
            "A página **Consumo** traz as vendas de todos os combustíveis (gasolina, etanol, diesel, GLP, querosene de aviação e outros).")
u.rodape()
