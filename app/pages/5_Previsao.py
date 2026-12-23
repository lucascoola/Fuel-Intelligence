"""Página Previsão: previsão de 12 semanas, com a validação contra a previsão ingênua."""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import pandas as pd
import plotly.graph_objects as go
import streamlit as st

import utils as u

u.configurar("Previsão", "📈")
st.title("Previsão de preços")
try:
    prev = u.carregar("previsao_12_semanas")
    met = u.carregar("previsao_metricas")
except FileNotFoundError:
    st.info("Rode scripts/25_previsao_precos.py e depois scripts/27_exportar_dados_app.py para ver esta página.")
    st.stop()

st.caption("Cobertura: gasolina comum, etanol hidratado e diesel S10 (os três com amostra de preços suficiente para validar modelos).")
st.info("**Preço de combustível é pouco previsível em nível além de poucas semanas.** Toda previsão aqui foi comparada com a mais simples possível "
        "(\"o preço continua igual\") em validação que avança no tempo. Onde o modelo não ganha dessa previsão, o painel usa a própria previsão simples.")
produto = st.sidebar.radio("Produto", u.PRINCIPAIS, format_func=u.NOMES.get)
nac = u.carregar("preco_nacional_semanal")
hist = nac[nac["produto"] == produto].set_index("semana")["preco"].iloc[-104:]
p = prev[prev["produto"] == produto]
modelo = p["modelo"].iloc[0]

fig = go.Figure()
fig.add_trace(go.Scatter(x=hist.index, y=hist.values, name="observado", mode="lines", line=dict(color=u.CORES[produto], width=2)))
fig.add_trace(go.Scatter(x=p["semana"], y=p["superior"], mode="lines", line=dict(width=0), showlegend=False, hoverinfo="skip"))
fig.add_trace(go.Scatter(x=p["semana"], y=p["inferior"], fill="tonexty", fillcolor="rgba(220,20,60,0.15)", mode="lines", line=dict(width=0), name="intervalo de 80%", hoverinfo="skip"))
fig.add_trace(go.Scatter(x=p["semana"], y=p["previsto"], name=f"previsão ({modelo})", mode="lines", line=dict(color="crimson", width=2),
                         hovertemplate="%{x|%d/%m/%Y}<br>R$ %{y:.2f}/L<extra>previsão</extra>"))
fig.update_layout(height=430, margin=dict(l=0, r=0, t=10, b=0), yaxis_title="R$ por litro", plot_bgcolor="white", hovermode="x unified", legend=dict(orientation="h", y=1.1))
fig.update_yaxes(gridcolor="#e8ecef")
st.plotly_chart(fig, width="stretch")
st.caption(f"Modelo escolhido para {u.NOMES[produto]}: **{modelo}**. O intervalo de 80% vem dos erros reais da validação (2022–2026), que incluem os choques de preço. "
           "Ele não foi testado fora da amostra e as origens da validação se sobrepõem: use como ordem de grandeza.")

st.subheader("Validação: o modelo bate a previsão ingênua?")
t = met[met["produto"] == produto]
tab = t.pivot(index="modelo", columns="horizonte", values="razao_vs_ingenuo").round(3)
tab.columns = [f"{c} semana(s)" for c in tab.columns]
st.dataframe(tab.rename(index={"ingenuo": "ingênuo (referência = 1,00)", "tendencia_8s": "tendência de 8 semanas", "ets": "ETS amortecido", "arima": "ARIMA(1,1,1)", "gbm": "GBM"}),
             width="stretch")
st.caption("Erro médio em R$/L dividido pelo da previsão ingênua. **Abaixo de 1,00 = melhor que a ingênua.** Acima = pior. "
           "Validação com origens a cada 2 semanas desde jan/2022, avaliada só em semanas realmente observadas.")
u.rodape("Previsão = Estimado.")
