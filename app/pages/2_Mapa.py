"""Página Mapa: indicadores por município em mapa interativo."""
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import plotly.express as px
import streamlit as st

import utils as u

u.configurar("Mapa", "🗺️")
st.title("Mapa de mercado por município")


@st.cache_data(show_spinner=False)
def malha() -> dict:
    return json.loads((u.DADOS / "malha.geojson").read_text(encoding="utf-8"))


m = u.carregar("mercado_municipio")
meta = u.meta()
METRICAS = {
    "postos_por_100mil_hab": ("Postos por 100 mil habitantes", "Cadastro ANP ÷ população IBGE (Derivado)", "Viridis"),
    "litros_otto_por_posto_mes": ("Litros de gasolina + etanol por posto por mês", "Vendas ANP ÷ postos do cadastro ÷ 12 (Derivado)", "Magma"),
    "litros_otto_por_habitante": ("Litros de gasolina + etanol por habitante por ano", "Vendas ANP ÷ população (Derivado). Cuidado: venda é registrada onde está a distribuidora", "Cividis"),
}
chave = st.sidebar.selectbox("Indicador", list(METRICAS), format_func=lambda k: METRICAS[k][0])
pop_min = st.sidebar.select_slider("População mínima", options=[0, 5_000, 20_000, 50_000, 100_000, 500_000], value=20_000, format_func=lambda x: f"{x:,}".replace(",", "."))
ufs = st.sidebar.multiselect("UFs (vazio = Brasil)", sorted(m["uf"].unique()))
st.sidebar.caption("Municípios pequenos têm razões instáveis (um posto a mais muda tudo). Por isso o filtro padrão é 20 mil habitantes.")

d = m[(m["populacao"] >= pop_min) & m[chave].notna()]
if ufs:
    d = d[d["uf"].isin(ufs)]
if d.empty:
    st.warning("Nenhum município com esses filtros.")
    st.stop()

nome, descricao, escala = METRICAS[chave]
teto = float(d[chave].quantile(0.98))     # escala cortada no percentil 98: uma exceção não apaga o resto do mapa
st.markdown(f"**{nome}** · {len(d):,} municípios".replace(",", "."))
fig = px.choropleth_map(d, geojson=malha(), locations="cod_ibge", featureidkey="properties.cod_ibge", color=chave,
                        color_continuous_scale=escala, range_color=(float(d[chave].quantile(0.02)), teto),
                        hover_name="nome", hover_data={"uf": True, "populacao": ":,.0f", "n_postos_anp": True, chave: ":.1f", "cod_ibge": False},
                        map_style="carto-positron", zoom=3.3 if not ufs else 5, center={"lat": -14.5, "lon": -52},
                        opacity=0.85, labels={chave: nome})
fig.update_layout(height=650, margin=dict(l=0, r=0, t=0, b=0), coloraxis_colorbar=dict(title="", len=0.6))
st.plotly_chart(fig, width="stretch")
st.caption(f"{descricao}. Escala cortada no percentil 98 para não esconder o padrão geral. População de {meta['ano_populacao']}, vendas de {meta['ano_vendas']}, postos do cadastro atual: use para COMPARAR municípios.")

c1, c2 = st.columns(2)
c1.markdown("**Menores valores**")
c1.dataframe(d.nsmallest(10, chave)[["nome", "uf", "populacao", "n_postos_anp", chave]].rename(columns={chave: nome}), hide_index=True, width="stretch")
c2.markdown("**Maiores valores**")
c2.dataframe(d.nlargest(10, chave)[["nome", "uf", "populacao", "n_postos_anp", chave]].rename(columns={chave: nome}), hide_index=True, width="stretch")
u.rodape("Malha: IBGE (simplificada).")
