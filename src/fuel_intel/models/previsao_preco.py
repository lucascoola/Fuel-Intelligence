"""
Previsão de preço nacional semanal (Etapa 4, módulo "Previsão").

Regras do jogo (para não se enganar):
  - Tudo é comparado com a previsão INGÊNUA ("o preço da próxima semana é o de hoje"). Modelo que não bate a ingênua
    não serve, por mais sofisticado que seja.
  - Validação por janelas que avançam no tempo (walk-forward): em cada data de origem o modelo só vê o passado.
  - Preço de combustível é dominado por choques (política, câmbio, refinaria): o esperado é que a ingênua seja difícil
    de bater, principalmente em horizontes longos. O resultado é reportado como é.
  - Intervalos vêm dos erros reais da validação (quantis empíricos), não de suposições estatísticas.

Trabalhamos com log do preço: erro em log ≈ erro percentual e variações são comparáveis entre produtos.
"""
from __future__ import annotations

import warnings

import numpy as np
import pandas as pd
from sklearn.ensemble import HistGradientBoostingRegressor
from statsmodels.tsa.arima.model import ARIMA
from statsmodels.tsa.holtwinters import ExponentialSmoothing

HORIZONTES = [1, 4, 8, 12]            # semanas à frente avaliadas
H_MAX = max(HORIZONTES)
JANELA_MODELO = 156                   # ETS e ARIMA olham as últimas 156 semanas (3 anos)
MODELOS = ["ingenuo", "tendencia_8s", "ets", "arima", "gbm"]
SEMENTE = 42
MAX_BURACO = 16                       # maior buraco (semanas seguidas) que aceitamos interpolar; acima disso a série fica com NaN


def serie_regular(s: pd.Series) -> tuple[pd.Series, pd.Series]:
    """Série semanal sem buracos (interpolação linear de até MAX_BURACO semanas, DECLARADA) + máscara das semanas observadas de fato.
    Buracos = semanas sem coleta da ANP + semanas de cobertura insuficiente (viram NaN em processing/cobertura.py)."""
    idx = pd.date_range(s.index.min(), s.index.max(), freq="7D")
    obs = s.reindex(idx)
    return np.log(obs.interpolate(limit=MAX_BURACO, limit_area="inside")), obs.notna()


def painel_log(precos: pd.DataFrame) -> tuple[pd.DataFrame, pd.DataFrame]:
    """Painel semana x produto (log, interpolado) cortado na última semana em que TODOS os produtos têm dado observado.
    Sem esse corte, um produto cuja última semana foi anulada pela regra de cobertura ficaria com NaN no fim e o ajuste quebraria."""
    regulares, observadas = {}, {}
    for p in precos.columns:
        regulares[p], observadas[p] = serie_regular(precos[p].dropna())
    logs = pd.DataFrame(regulares)
    obs = pd.DataFrame(observadas).reindex(logs.index).astype("boolean").fillna(False).astype(bool)   # NaN = semana fora da série do produto
    fim = min(obs[p][obs[p]].index.max() for p in obs.columns)
    return logs.loc[:fim], obs.loc[:fim]


# ---------------------------------------------------------------- previsões de caminho (log), H_MAX semanas à frente
def prever_ingenuo(h: pd.Series) -> np.ndarray:
    return np.repeat(h.iloc[-1], H_MAX)


def prever_tendencia(h: pd.Series) -> np.ndarray:
    passo = (h.iloc[-1] - h.iloc[-9]) / 8
    return h.iloc[-1] + passo * np.arange(1, H_MAX + 1)


def _janela(h: pd.Series) -> np.ndarray | None:
    """Últimas JANELA_MODELO semanas; None se houver NaN (então o modelo NÃO prevê, em vez de devolver lixo ou esconder o problema)."""
    v = h.iloc[-JANELA_MODELO:].to_numpy()
    return None if np.isnan(v).any() else v


def prever_ets(h: pd.Series) -> np.ndarray:
    v = _janela(h)
    if v is None:
        return np.full(H_MAX, np.nan)
    try:
        with warnings.catch_warnings():
            warnings.simplefilter("ignore")
            ajuste = ExponentialSmoothing(v, trend="add", damped_trend=True, initialization_method="estimated").fit()
            return ajuste.forecast(H_MAX)
    except Exception:  # noqa: BLE001 - se o ajuste falhar, volta para a ingênua (e isso aparece nas métricas)
        return prever_ingenuo(h)


def prever_arima(h: pd.Series) -> np.ndarray:
    v = _janela(h)
    if v is None:
        return np.full(H_MAX, np.nan)
    try:
        with warnings.catch_warnings():
            warnings.simplefilter("ignore")
            return ARIMA(v, order=(1, 1, 1)).fit().forecast(H_MAX)
    except Exception:  # noqa: BLE001
        return prever_ingenuo(h)


# ---------------------------------------------------------------- GBM direto (um modelo por horizonte, todos os produtos juntos)
def _atributos(logs: pd.DataFrame) -> pd.DataFrame:
    """Variáveis em cada semana t, só com informação até t. 'logs' tem uma coluna por produto (log do preço)."""
    out = []
    for p in logs.columns:
        x = logs[p]
        outros = [c for c in logs.columns if c != p]
        f = pd.DataFrame({
            "r1": x.diff(1), "r4": x.diff(4), "r13": x.diff(13),
            "desvio26": x - x.rolling(26).mean(),
            "outros_r4": logs[outros].diff(4).mean(axis=1),
            "produto": list(logs.columns).index(p),
        }, index=logs.index)
        f["produto_nome"] = p
        out.append(f)
    return pd.concat(out)


def prever_gbm(logs: pd.DataFrame, horizontes=HORIZONTES) -> dict[str, dict[int, float]]:
    """Retorna {produto: {h: log do preço previsto h semanas à frente}}, usando só dados até a última linha de 'logs'.
    Treina um modelo por horizonte (uma vez, com todos os produtos juntos) e prevê todos os produtos."""
    atr = _atributos(logs)
    cols = ["r1", "r4", "r13", "desvio26", "outros_r4", "produto"]
    ultimos = atr[atr.index == logs.index[-1]]
    res = {p: {} for p in logs.columns}
    for h in horizontes:
        alvo = pd.concat([(logs[p].shift(-h) - logs[p]).rename("y").to_frame().assign(produto_nome=p) for p in logs.columns])
        d = atr.join(alvo[["y"]]).dropna(subset=cols + ["y"])      # linhas cujo alvo já é conhecido na data de origem
        modelo = HistGradientBoostingRegressor(max_depth=3, max_iter=100, learning_rate=0.05, min_samples_leaf=20, random_state=SEMENTE)
        modelo.fit(d[cols], d["y"])
        for p in logs.columns:
            u = ultimos[ultimos["produto_nome"] == p][cols]
            res[p][h] = float(logs[p].iloc[-1] + modelo.predict(u)[0])
    return res


# ---------------------------------------------------------------- validação walk-forward
def walk_forward(precos: pd.DataFrame, origem_inicio: str = "2022-01-03", passo: int = 2) -> pd.DataFrame:
    """
    'precos': semana x produto (preço nacional). Em cada origem, treina só com o passado e prevê 1, 4, 8 e 12 semanas.
    Só avalia contra semanas realmente observadas (não interpoladas). Devolve uma linha por origem, produto, modelo e horizonte.
    """
    logs, obs = painel_log(precos)
    inicio = max(pd.Timestamp(origem_inicio), logs.index[0] + pd.Timedelta(weeks=104))
    origens = [o for o in logs.index[::passo] if inicio <= o <= logs.index[-1] - pd.Timedelta(weeks=min(HORIZONTES))]
    linhas = []
    for o in origens:
        passado = logs.loc[:o]
        gbm_todos = prever_gbm(passado)
        for p in logs.columns:
            h = passado[p]
            caminhos = {"ingenuo": prever_ingenuo(h), "tendencia_8s": prever_tendencia(h), "ets": prever_ets(h), "arima": prever_arima(h)}
            gbm = gbm_todos[p]
            for k in HORIZONTES:
                alvo = o + pd.Timedelta(weeks=k)
                if alvo not in logs.index or not obs.loc[alvo, p]:
                    continue
                real = logs.loc[alvo, p]
                for m, caminho in caminhos.items():
                    linhas.append((o, p, m, k, real, caminho[k - 1]))
                linhas.append((o, p, "gbm", k, real, gbm[k]))
    r = pd.DataFrame(linhas, columns=["origem", "produto", "modelo", "horizonte", "log_real", "log_previsto"])
    r["erro_log"] = r["log_previsto"] - r["log_real"]
    r["erro_abs_rs"] = (np.exp(r["log_previsto"]) - np.exp(r["log_real"])).abs()
    # MESMA AMOSTRA para todos os modelos: se um modelo não previu numa origem (NaN), essa origem sai para todos.
    # Sem isso a média de cada modelo é feita em períodos diferentes e a razão contra a ingênua não significa nada.
    chave = ["origem", "produto", "horizonte"]
    completo = r["erro_abs_rs"].notna().groupby([r[c] for c in chave]).transform("sum") == len(MODELOS)
    r.attrs["frac_descartada"] = float(1 - completo.mean())
    return r[completo].reset_index(drop=True)


def resumo(r: pd.DataFrame) -> pd.DataFrame:
    """MAE em R$/L, MAPE e razão contra a ingênua (menor que 1 = melhor que a ingênua), por produto, horizonte e modelo."""
    g = r.groupby(["produto", "horizonte", "modelo"])
    t = pd.DataFrame({"origens": g.size(), "mae_rs": g["erro_abs_rs"].mean(), "mape_pct": g["erro_log"].apply(lambda e: 100 * (np.exp(e.abs()) - 1).mean())}).reset_index()
    base = t[t["modelo"] == "ingenuo"].set_index(["produto", "horizonte"])["mae_rs"]
    t["razao_vs_ingenuo"] = t.apply(lambda x: x["mae_rs"] / base[(x["produto"], x["horizonte"])], axis=1)
    return t


def escolher_modelo(t: pd.DataFrame, produto: str, margem: float = 0.97) -> str:
    """Modelo com menor razão média contra a ingênua; só abandona a ingênua se ganhar por pelo menos 3%."""
    m = t[t["produto"] == produto].groupby("modelo")["razao_vs_ingenuo"].mean().sort_values()
    melhor = m.index[0]
    return melhor if (melhor != "ingenuo" and m.iloc[0] <= margem) else "ingenuo"


def previsao_final(precos: pd.DataFrame, r: pd.DataFrame, t: pd.DataFrame, nivel: float = 0.8) -> pd.DataFrame:
    """Previsão das próximas H_MAX semanas com o modelo escolhido; intervalos = quantis dos erros de validação (interpolados nos horizontes)."""
    logs, _ = painel_log(precos)
    ultima = logs.index[-1]
    gbm_todos = prever_gbm(logs, horizontes=list(range(1, H_MAX + 1)))
    linhas = []
    for p in logs.columns:
        modelo = escolher_modelo(t, p)
        h = logs[p]
        if modelo == "gbm":
            g = gbm_todos[p]
            caminho = np.array([g[k] for k in range(1, H_MAX + 1)])
        else:
            caminho = {"ingenuo": prever_ingenuo, "tendencia_8s": prever_tendencia, "ets": prever_ets, "arima": prever_arima}[modelo](h)
        if np.isnan(caminho).any():
            raise ValueError(f"{p}: previsão com NaN (buraco maior que {MAX_BURACO} semanas na janela de ajuste?)")
        e = r[(r["produto"] == p) & (r["modelo"] == modelo)]
        qi = [e[e["horizonte"] == k]["erro_log"].quantile((1 - nivel) / 2) for k in HORIZONTES]
        qs = [e[e["horizonte"] == k]["erro_log"].quantile(1 - (1 - nivel) / 2) for k in HORIZONTES]
        for k in range(1, H_MAX + 1):
            linhas.append({"produto": p, "modelo": modelo, "semana": ultima + pd.Timedelta(weeks=k), "horizonte": k,
                           "previsto": float(np.exp(caminho[k - 1])),
                           "inferior": float(np.exp(caminho[k - 1] - np.interp(k, HORIZONTES, qs))),
                           "superior": float(np.exp(caminho[k - 1] - np.interp(k, HORIZONTES, qi)))})
    return pd.DataFrame(linhas)
