"""Teste da regra de cobertura do preço nacional."""
import numpy as np
import pandas as pd

from fuel_intel.processing.cobertura import preco_nacional


def test_semana_com_poucas_ufs_vira_nan():
    linhas = []
    for s in range(10):
        semana = pd.Timestamp("2024-01-01") + pd.Timedelta(weeks=s)
        n_ufs = 3 if s == 5 else 20                      # semana 5: só 3 UFs com amostra
        for i in range(20):
            linhas.append({"produto": "GASOLINA_C", "semana": semana, "uf": f"U{i}", "n_postos": 50 if i < n_ufs else 5, "preco_medio": 6.0})
    r = preco_nacional(pd.DataFrame(linhas))
    assert r["cobertura_ok"].sum() == 9
    assert np.isnan(r.loc[~r["cobertura_ok"], "preco"]).all()
    assert (r.loc[r["cobertura_ok"], "preco"] == 6.0).all()
