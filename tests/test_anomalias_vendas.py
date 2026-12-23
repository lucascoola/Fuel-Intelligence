"""Testes do detector de anomalias de vendas por município (sem banco)."""
import numpy as np
import pandas as pd

from fuel_intel.models import anomalias_vendas as av


def _municipios(n=40, ano=2024):
    rng = np.random.default_rng(0)
    pop = rng.integers(25_000, 90_000, n)
    litros = pop * rng.normal(300, 20, n)
    return pd.DataFrame({"ano": ano, "cod_ibge": [f"{i:07d}" for i in range(n)], "uf": "GO", "populacao": pop, "grupo": "OTTO", "litros": litros})


def test_municipio_normal_nao_alerta_e_outlier_alerta():
    df = _municipios()
    df.loc[5, "litros"] = df.loc[5, "populacao"] * 3000       # 10x os pares
    d = av.detectar(df)
    assert d["alerta"].sum() == 1
    assert d.loc[d["alerta"], "cod_ibge"].iloc[0] == df.loc[5, "cod_ibge"]


def test_pares_de_outra_faixa_nao_contam():
    df = _municipios()
    grande = pd.DataFrame({"ano": 2024, "cod_ibge": ["9999999"], "uf": "GO", "populacao": [2_000_000], "grupo": "OTTO", "litros": [2_000_000 * 900.0]})
    d = av.detectar(pd.concat([df, grande], ignore_index=True))
    g = d[d["cod_ibge"] == "9999999"].iloc[0]
    assert g["faixa"] == ">100 mil"
    assert g["nivel_pares"] == "Brasil+faixa"        # sozinho na faixa: cai para Brasil+faixa, sem inventar pares
