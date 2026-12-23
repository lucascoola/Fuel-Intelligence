"""Funções comuns do painel: leitura dos dados exportados (cache), cores, formatação e rodapé de fontes."""
from __future__ import annotations

import json
from pathlib import Path

import pandas as pd
import streamlit as st

DADOS = Path(__file__).resolve().parent / "data"
PRODUTOS = {   # chave: (nome, unidade, cor)
    "GASOLINA_C": ("Gasolina comum (C)", "R$/L", "#1f77b4"),
    "GASOLINA_C_ADITIVADA": ("Gasolina C aditivada", "R$/L", "#6baed6"),
    "ETANOL_HIDRATADO": ("Etanol hidratado", "R$/L", "#2ca02c"),
    "DIESEL_S10": ("Diesel S10", "R$/L", "#e08214"),
    "DIESEL_S500": ("Diesel S500", "R$/L", "#a65c0b"),
    "GNV": ("GNV", "R$/m³", "#7f7f7f"),
    "GLP_P13": ("GLP (botijão de 13 kg)", "R$/botijão", "#9467bd"),
}
NOMES = {k: v[0] for k, v in PRODUTOS.items()}
UNIDADES = {k: v[1] for k, v in PRODUTOS.items()}
CORES = {k: v[2] for k, v in PRODUTOS.items()}
PRINCIPAIS = ["GASOLINA_C", "ETANOL_HIDRATADO", "DIESEL_S10"]     # os que têm anomalias e previsão
GRUPOS = {"Combustíveis líquidos (R$/L)": ["GASOLINA_C", "GASOLINA_C_ADITIVADA", "ETANOL_HIDRATADO", "DIESEL_S10", "DIESEL_S500"],
          "GLP, botijão de 13 kg (R$/botijão)": ["GLP_P13"], "GNV (R$/m³)": ["GNV"]}   # nunca misturar unidades no mesmo gráfico
MIN_POSTOS_PRINCIPAL = 30            # UF com menos postos médios por semana = amostra pequena
MIN_POSTOS_OUTROS = 10               # GLP, GNV, aditivada e S500 têm amostra menor
MIN_UFS_SEMANA = 15                  # dispersão só vale com pelo menos este nº de UFs elegíveis na semana


def min_postos(produto: str) -> int:
    return MIN_POSTOS_PRINCIPAL if produto in PRINCIPAIS else MIN_POSTOS_OUTROS


ROTULO_FONTE = "Fonte: ANP, levantamento semanal de preços (Real). Média nacional ponderada por nº de postos = Derivado."


@st.cache_data(show_spinner=False)
def carregar(nome: str) -> pd.DataFrame:
    return pd.read_parquet(DADOS / f"{nome}.parquet")


@st.cache_data(show_spinner=False)
def meta() -> dict:
    return json.loads((DADOS / "meta.json").read_text(encoding="utf-8"))


def configurar(titulo: str, icone: str = "⛽") -> None:
    st.set_page_config(page_title=f"Fuel Intelligence · {titulo}", page_icon=icone, layout="wide")
    st.markdown("""<style>
        .block-container {padding-top: 2rem; max-width: 1250px;}
        [data-testid="stMetricValue"] {font-size: 1.7rem;}
        h1, h2, h3 {letter-spacing: -0.01em;}
    </style>""", unsafe_allow_html=True)


def rodape(extra: str = "") -> None:
    m = meta()
    st.caption(f"{ROTULO_FONTE} {extra} Dados até a semana de {m['preco_ultima_semana']}; exportados em {m['gerado_em']}.")


def variacao(serie: pd.Series, semanas: int) -> float | None:
    s = serie.dropna()
    if len(s) <= semanas:
        return None
    return (s.iloc[-1] / s.iloc[-1 - semanas] - 1) * 100


def brl(x: float) -> str:
    return f"R$ {x:,.2f}".replace(",", "X").replace(".", ",").replace("X", ".")
