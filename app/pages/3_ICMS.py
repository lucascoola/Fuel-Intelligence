"""Página ICMS: degraus do ICMS ad rem sobre o preço nacional (relação descritiva, sem afirmar causa)."""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import pandas as pd
import plotly.graph_objects as go
from plotly.subplots import make_subplots
import streamlit as st

import utils as u

u.configurar("ICMS")
st.title("ICMS ad rem e preço ao consumidor")
st.markdown("O ICMS ad rem é um valor fixo por litro, igual em todo o país, definido pelo CONFAZ. "
            "Abaixo, o preço nacional junto dos degraus do imposto. **É uma relação descritiva: preço de refinaria, câmbio e margens também mudam, então não dá para atribuir a variação ao imposto.**")

MAPA = {"GASOLINA_ANIDRO": "GASOLINA_C", "DIESEL_BIODIESEL": "DIESEL_S10"}
JANELA = 6
nac = u.carregar("preco_nacional_semanal")
icms = u.carregar("icms_ad_rem")
icms = icms.assign(produto=icms["produto"].map(MAPA)).dropna(subset=["produto"])
largo = nac.pivot(index="semana", columns="produto", values="preco")
largo = largo.reindex(pd.date_range(largo.index.min(), largo.index.max(), freq="7D"))
ultima = largo.index.max()

produto = st.sidebar.radio("Produto", ["GASOLINA_C", "DIESEL_S10"], format_func=u.NOMES.get)
desde = pd.Timestamp("2023-01-01")
g = icms[icms["produto"] == produto].sort_values("vigencia_inicio")
fig = make_subplots(specs=[[{"secondary_y": True}]])
p = largo[produto].loc[desde:]
fig.add_trace(go.Scatter(x=p.index, y=p.values, name=f"{u.NOMES[produto]}: preço (R$/L)", line=dict(color=u.CORES[produto], width=2), connectgaps=False), secondary_y=False)
fig.add_trace(go.Scatter(x=g["vigencia_inicio"], y=g["valor"], name="ICMS ad rem (R$/L)", line=dict(color="crimson", width=2, shape="hv"),
                         hovertemplate="%{x|%d/%m/%Y}<br>R$ %{y:.4f}/L<extra>ICMS ad rem</extra>"), secondary_y=True)
fig.update_xaxes(range=[desde, ultima + pd.Timedelta(days=30)])
fig.update_yaxes(title_text="Preço (R$/L)", secondary_y=False, gridcolor="#e8ecef")
fig.update_yaxes(title_text="ICMS ad rem (R$/L)", secondary_y=True, range=[0, float(g["valor"].max()) * 1.3], showgrid=False)
fig.update_layout(height=450, margin=dict(l=0, r=0, t=10, b=0), hovermode="x unified", plot_bgcolor="white", legend=dict(orientation="h", y=1.1))
st.plotly_chart(fig, width="stretch")

linhas = []
for i in range(1, len(g)):
    d0, delta = g.iloc[i]["vigencia_inicio"], g.iloc[i]["valor"] - g.iloc[i - 1]["valor"]
    fim = d0 + pd.DateOffset(days=7 * (JANELA + 1))
    if fim > ultima:
        continue
    antes = largo.loc[d0 - pd.DateOffset(days=7 * JANELA): d0 - pd.DateOffset(days=1)]
    depois = largo.loc[d0 + pd.DateOffset(days=7): fim]
    if antes[produto].notna().sum() < 4 or depois[produto].notna().sum() < 4:
        continue
    dp = depois[produto].mean() - antes[produto].mean()
    dc = depois["ETANOL_HIDRATADO"].mean() - antes["ETANOL_HIDRATADO"].mean()
    linhas.append({"Início da vigência": d0.strftime("%d/%m/%Y"), "Mudança do ICMS (R$/L)": round(delta, 4), "Mudança do preço (R$/L)": round(dp, 3),
                   "Repasse aparente": round(dp / delta, 2), "Etanol no mesmo período (controle, R$/L)": round(dc, 3)})
st.subheader(f"{JANELA} semanas antes × {JANELA} semanas depois de cada mudança")
if linhas:
    st.dataframe(pd.DataFrame(linhas), hide_index=True, width="stretch")
    st.caption("Repasse aparente = mudança do preço ÷ mudança do imposto (1,0 = repasse integral). O etanol não teve mudança de ad rem nessas datas e mostra quanto o preço se moveu por outros motivos. "
               "Os resultados variam muito entre mudanças e entre produtos: a análise é descritiva e não permite concluir sobre causa.")
else:
    st.info("Sem mudanças com semanas suficientes antes e depois.")
st.caption("Antes de mai/2023 o ICMS era percentual por estado e não está carregado. Vigências futuras (2027) não entram. A tabela de referência trata 'gasolina anidro' como a gasolina C do consumidor (suposição a confirmar).")
u.rodape("ICMS: CONFAZ (Real, digitado manualmente; fontes na tabela de referência).")
