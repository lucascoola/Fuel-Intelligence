"""Testes da segmentação com dados artificiais de 3 tipos bem distintos."""
import numpy as np
import pandas as pd

from fuel_intel.models import segmentacao as sg


def _municipios(n=60, seed=0):
    rng = np.random.default_rng(seed)
    linhas = []
    for i in range(n):
        tipo = i % 3
        pop = [30_000, 150_000, 800_000][tipo] * rng.uniform(0.8, 1.2)
        linhas.append({"cod_ibge": f"{i:07d}", "nome": f"M{i}", "uf": "SP", "regiao": "SE", "populacao": pop,
                       "pib_mil_reais": pop * [15, 35, 60][tipo] * rng.uniform(0.9, 1.1),
                       "n_postos_anp": max(1, int(pop / 100_000 * [30, 20, 12][tipo])),
                       "postos_por_100mil_hab": [30, 20, 12][tipo] * rng.uniform(0.9, 1.1),
                       "litros_otto_por_posto_mes": [60_000, 150_000, 250_000][tipo] * rng.uniform(0.9, 1.1)})
    return pd.DataFrame(linhas)


def test_preparar_exclui_municipios_pequenos_ou_sem_posto():
    m = _municipios()
    m.loc[0, "populacao"] = 5_000
    m.loc[1, "n_postos_anp"] = 0
    d = sg.preparar(m)
    assert len(d) == len(m) - 2


def test_tres_tipos_sao_recuperados_e_estaveis():
    m = _municipios()
    d = sg.preparar(m)
    X = sg.matriz(d)
    rot = sg.ajustar(X, 3)
    # cada tipo original deve cair inteiro em um único grupo
    tipo = np.arange(len(m)) % 3
    for t in range(3):
        assert len(set(rot[tipo[d.index] == t])) == 1
    assert sg.estabilidade(X, 3, repeticoes=5) > 0.9
