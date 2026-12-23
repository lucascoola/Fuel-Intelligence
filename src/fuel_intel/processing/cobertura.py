"""
Preço nacional semanal com controle de cobertura.

A pesquisa da ANP é uma amostra: em algumas semanas só poucas UFs têm postos suficientes, e a média nacional dessas
semanas fica enviesada (por exemplo, só estados baratos). Em vez de plotar um número enganoso, a semana de cobertura
baixa vira NaN (buraco no gráfico).

Regra: uma UF é "elegível" na semana se tiver ao menos MIN_POSTOS postos pesquisados (30 nos três combustíveis principais,
10 nos demais, que têm amostra menor). A semana tem cobertura OK se o número de UFs elegíveis for pelo menos 60% da mediana
das semanas daquele produto (≈ 15 UFs nos principais).
"""
from __future__ import annotations

import pandas as pd

PRINCIPAIS = {"GASOLINA_C", "ETANOL_HIDRATADO", "DIESEL_S10"}
MIN_POSTOS_PRINCIPAL = 30
MIN_POSTOS_OUTROS = 10
FRACAO_MEDIANA = 0.6


def min_postos(produto: str) -> int:
    return MIN_POSTOS_PRINCIPAL if produto in PRINCIPAIS else MIN_POSTOS_OUTROS


def preco_nacional(uf: pd.DataFrame) -> pd.DataFrame:
    """
    Entrada: colunas produto, semana, uf, n_postos, preco_medio (uma linha por UF e semana).
    Saída: produto, semana, preco (NaN se cobertura baixa), postos, ufs_elegiveis, cobertura_ok.
    """
    d = uf.copy()
    d["w"] = d["preco_medio"].astype(float) * d["n_postos"].astype(float)
    d["minimo"] = d["produto"].map(min_postos)
    d["elegivel"] = d["n_postos"] >= d["minimo"]
    g = d.groupby(["produto", "semana"]).agg(w=("w", "sum"), postos=("n_postos", "sum"), ufs_elegiveis=("elegivel", "sum")).reset_index()
    g["preco"] = g["w"] / g["postos"].astype(float)
    mediana = g.groupby("produto")["ufs_elegiveis"].transform("median")
    g["cobertura_ok"] = g["ufs_elegiveis"] >= FRACAO_MEDIANA * mediana
    g.loc[~g["cobertura_ok"], "preco"] = float("nan")
    return g[["produto", "semana", "preco", "postos", "ufs_elegiveis", "cobertura_ok"]]
