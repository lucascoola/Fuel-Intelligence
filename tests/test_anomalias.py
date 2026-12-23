"""Testes do detector de anomalias com dados pequenos e controlados (não precisam de banco)."""
import numpy as np
import pandas as pd

from fuel_intel.models import anomalias_preco as ap


def _base(n_postos=30, semanas=4):
    linhas = []
    for s in range(semanas):
        for p in range(n_postos):
            linhas.append({"cnpj": f"{p:014d}", "cod_ibge": "3550308", "uf": "SP",
                           "semana": pd.Timestamp("2024-01-01") + pd.Timedelta(weeks=s),
                           "data_coleta": pd.Timestamp("2024-01-02") + pd.Timedelta(weeks=s),
                           "valor_venda": 6.00 + 0.02 * (p % 5)})
    return pd.DataFrame(linhas)


def test_preco_normal_nao_alerta_e_erro_de_digitacao_alerta():
    df = _base()
    df.loc[10, "valor_venda"] = 60.0      # preço com vírgula no lugar errado
    df = ap.calcular_variaveis(df)
    a = ap.regra_a(df)
    assert a.sum() == 1
    assert df.loc[a, "valor_venda"].iloc[0] == 60.0


def test_mad_zero_nao_gera_alerta_em_diferenca_pequena():
    df = _base()
    df["valor_venda"] = 6.0               # todos iguais: MAD = 0
    df.loc[3, "valor_venda"] = 6.10       # +1,7%: abaixo do desvio mínimo de 10%
    df = ap.calcular_variaveis(df)
    assert not ap.regra_a(df).any()


def test_referencia_cai_para_uf_com_poucos_postos():
    df = _base(n_postos=3)
    df = ap.calcular_variaveis(df)
    assert (df["nivel_ref"] == "uf").all()


def test_posto_sempre_caro_nao_e_anomalia_mas_e_persistente():
    df = _base(n_postos=30, semanas=12)
    df.loc[df["cnpj"] == f"{7:014d}", "valor_venda"] = 7.40       # posto 7: sempre ~20% acima dos vizinhos
    df = ap.calcular_variaveis(df)
    assert not ap.regra_a(df).any()
    pers = ap.postos_persistentes(df)
    assert list(pers.index) == [f"{7:014d}"]
    # mas um salto REPENTINO desse mesmo posto continua gerando alerta
    ultimo = df[df["cnpj"] == f"{7:014d}"].index[-1]
    df.loc[ultimo, "valor_venda"] = 10.0
    df = ap.calcular_variaveis(df.drop(columns=[c for c in df.columns if c not in ["cnpj", "cod_ibge", "uf", "semana", "data_coleta", "valor_venda"]]))
    assert ap.regra_a(df).sum() == 1


def test_preco_congelado_enquanto_vizinhos_caem():
    df = _base(n_postos=30, semanas=8)
    df["valor_venda"] = df["valor_venda"] - 0.1 * df["semana"].rank(method="dense")   # mercado cai ~R$0,10 por semana
    alvo = df["cnpj"] == f"{3:014d}"
    df.loc[alvo, "valor_venda"] = 6.00                                                  # posto 3 não mexe no preço
    df = ap.calcular_variaveis(df)          # reordena as linhas: refaz a máscara depois
    ult = df[df["cnpj"] == f"{3:014d}"].iloc[-1]
    assert ult["obs_mesmo_preco"] == 8
    assert ult["variacao_ref_no_periodo"] < -0.05
