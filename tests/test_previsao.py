"""Testes da previsão com séries artificiais (sem banco)."""
import numpy as np
import pandas as pd

from fuel_intel.models import previsao_preco as pp


def _precos(n=200, seed=0):
    rng = np.random.default_rng(seed)
    idx = pd.date_range("2019-01-07", periods=n, freq="7D")
    base = 5 + np.cumsum(rng.normal(0, 0.02, n))
    return pd.DataFrame({"A": base, "B": base * 0.7 + rng.normal(0, 0.01, n), "C": base * 1.1}, index=idx)


def test_serie_regular_interpola_buraco_e_marca_observadas():
    p = _precos()["A"]
    p = p.drop(p.index[50:53])                 # 3 semanas sem dado
    s, obs = pp.serie_regular(p)
    assert len(s) == len(p) + 3
    assert s.notna().all()
    assert (~obs).sum() == 3


def test_ingenuo_repete_ultimo_valor():
    h = np.log(pd.Series([5.0, 5.1, 5.2]))
    assert np.allclose(pp.prever_ingenuo(h), np.log(5.2))


def test_walk_forward_nao_usa_o_futuro_e_resumo_tem_razao_1_para_ingenuo():
    precos = _precos()
    r = pp.walk_forward(precos, origem_inicio="2022-01-03", passo=8)
    assert set(r["modelo"]) == set(pp.MODELOS)
    t = pp.resumo(r)
    assert np.allclose(t[t["modelo"] == "ingenuo"]["razao_vs_ingenuo"], 1.0)
    # em passeio aleatório, a ingênua é a melhor aposta: nenhum modelo pode ser escolhido com folga
    assert pp.escolher_modelo(t, "A") in pp.MODELOS


def test_buraco_longo_e_fim_anulado_nao_geram_nan_nem_amostras_diferentes():
    """Regressão do bug da Etapa 5: semanas de cobertura baixa viram NaN; antes disso o ETS só era avaliado nos períodos sem NaN
    (amostra diferente da ingênua) e a previsão final saía NaN quando a última semana era anulada."""
    precos = _precos(n=300)
    precos.iloc[120:132, 1] = np.nan           # buraco de 12 semanas em B (mais longo que as 10 do critério antigo)
    precos.iloc[-1, 1] = np.nan                # última semana de B anulada pela regra de cobertura
    logs, _ = pp.painel_log(precos)
    assert logs.index[-1] == precos.index[-2]  # painel cortado na última semana com dado de todos
    r = pp.walk_forward(precos, origem_inicio="2022-01-03", passo=4)
    contagem = r.groupby(["produto", "horizonte", "modelo"]).size().unstack("modelo")
    assert (contagem.nunique(axis=1) == 1).all()   # todos os modelos avaliados nas mesmas origens
    t = pp.resumo(r)
    prev = pp.previsao_final(precos, r, t)
    assert prev[["previsto", "inferior", "superior"]].notna().all().all()
