"""Página Segmentos: grupos de municípios por perfil de mercado."""
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import plotly.express as px
import streamlit as st

import utils as u

u.configurar("Segmentos", "🧩")
st.title("Segmentos de municípios")
try:
    seg = u.carregar("segmentos_municipios")
    perfil = u.carregar("segmentos_perfil")
except FileNotFoundError:
    st.info("Rode scripts/26_segmentar_municipios.py e depois scripts/27_exportar_dados_app.py para ver esta página.")
    st.stop()
st.info("Grupos criados por K-means com base em porte, PIB per capita, postos por 100 mil habitantes e litros por posto, só para municípios com 20 mil habitantes ou mais. "
        "**A separação entre grupos é fraca (silhueta 0,28)**: os municípios formam mais um contínuo do que tipos distintos. Os grupos servem para organizar a leitura.")


@st.cache_data(show_spinner=False)
def malha() -> dict:
    return json.loads((u.DADOS / "malha.geojson").read_text(encoding="utf-8"))


fig = px.choropleth_map(seg, geojson=malha(), locations="cod_ibge", featureidkey="properties.cod_ibge", color="nome_grupo", hover_name="nome",
                        hover_data={"uf": True, "populacao": ":,.0f", "cod_ibge": False}, map_style="carto-positron", zoom=3.3, center={"lat": -14.5, "lon": -52},
                        opacity=0.85, color_discrete_sequence=px.colors.qualitative.Set2, labels={"nome_grupo": "grupo"})
fig.update_layout(height=620, margin=dict(l=0, r=0, t=0, b=0), legend=dict(orientation="h", y=-0.02, title=""))
st.plotly_chart(fig, width="stretch")
st.caption("Municípios sem cor ficam fora da análise (menos de 20 mil habitantes ou sem dados completos).")

st.subheader("Perfil dos grupos (medianas)")
nomes = seg.drop_duplicates("grupo").set_index("grupo")["nome_grupo"]
p = perfil.set_index("grupo").rename(index=nomes)
st.dataframe(p.rename(columns={"municipios": "Municípios", "populacao_mediana": "População mediana", "pib_per_capita_mediano_mil_reais": "PIB per capita (mil R$)",
                               "postos_100mil_mediano": "Postos por 100 mil hab.", "litros_posto_mes_mediano": "Litros por posto/mês", "pop_total_milhoes": "População total (milhões)"}), width="stretch")

st.subheader("Consulte um município")
escolha = st.selectbox("Município", seg.sort_values("nome").apply(lambda r: f"{r['nome']} / {r['uf']}", axis=1))
linha = seg[seg.apply(lambda r: f"{r['nome']} / {r['uf']}" == escolha, axis=1)].iloc[0]
st.success(f"{linha['nome']} ({linha['uf']}) está no grupo **{linha['nome_grupo']}**, com {int(linha['populacao']):,} habitantes.".replace(",", "."))
u.rodape("Segmentos = Derivado (K-means).")
