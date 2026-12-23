"""
Segmentação de municípios por perfil de mercado de combustíveis (Etapa 4, apoio ao módulo geográfico).

Pergunta: que "tipos" de município existem, olhando porte, riqueza, densidade de postos e volume por posto?
Método: K-means sobre 4 variáveis padronizadas. Cuidados:
  - só municípios com >= 20 mil habitantes (abaixo disso as razões oscilam demais) e com pelo menos 1 posto;
  - variáveis assimétricas em log; extremos aparados (percentis 1 e 99) para um município não puxar o grupo;
  - número de grupos escolhido por silhueta entre K_MIN e K_MAX (faixa declarada para manter interpretabilidade);
  - estabilidade medida por reamostragem (ARI entre agrupamentos de subamostras).
Grupos são descrições estatísticas, não "verdades": os nomes são dados por interpretação humana depois de ver o perfil.
"""
from __future__ import annotations

import numpy as np
import pandas as pd
from sklearn.cluster import KMeans
from sklearn.decomposition import PCA
from sklearn.metrics import adjusted_rand_score, silhouette_score
from sklearn.preprocessing import StandardScaler

POP_MIN = 20_000
K_MIN, K_MAX = 4, 8
SEMENTE = 42
VARIAVEIS = ["log_populacao", "log_pib_per_capita", "postos_por_100mil_hab", "log_litros_por_posto_mes"]


def preparar(m: pd.DataFrame) -> pd.DataFrame:
    """Recebe a view marts.mercado_municipio (numérica) e devolve as linhas elegíveis com as 4 variáveis."""
    d = m[(m["populacao"] >= POP_MIN) & (m["n_postos_anp"] > 0) & m["pib_mil_reais"].notna() & m["litros_otto_por_posto_mes"].notna()].copy()
    d = d[(d["pib_mil_reais"] > 0) & (d["litros_otto_por_posto_mes"] > 0)]
    d["log_populacao"] = np.log(d["populacao"])
    d["log_pib_per_capita"] = np.log(d["pib_mil_reais"] * 1000 / d["populacao"])
    d["log_litros_por_posto_mes"] = np.log(d["litros_otto_por_posto_mes"])
    for c in VARIAVEIS:
        lo, hi = d[c].quantile([0.01, 0.99])
        d[c + "_aparada"] = d[c].clip(lo, hi)
    return d


def matriz(d: pd.DataFrame) -> np.ndarray:
    return StandardScaler().fit_transform(d[[c + "_aparada" for c in VARIAVEIS]])


def testar_k(X: np.ndarray) -> pd.DataFrame:
    linhas = []
    for k in range(K_MIN, K_MAX + 1):
        km = KMeans(n_clusters=k, n_init=10, random_state=SEMENTE).fit(X)
        linhas.append({"k": k, "silhueta": silhouette_score(X, km.labels_), "inercia": km.inertia_,
                       "menor_grupo": int(np.bincount(km.labels_).min())})
    return pd.DataFrame(linhas)


def ajustar(X: np.ndarray, k: int) -> np.ndarray:
    return KMeans(n_clusters=k, n_init=10, random_state=SEMENTE).fit_predict(X)


def estabilidade(X: np.ndarray, k: int, repeticoes: int = 20, fracao: float = 0.8) -> float:
    """ARI médio entre o agrupamento completo e agrupamentos de subamostras de 80% (1 = idêntico, 0 = ao acaso)."""
    rng = np.random.default_rng(SEMENTE)
    base = ajustar(X, k)
    aris = []
    for i in range(repeticoes):
        idx = rng.choice(len(X), int(fracao * len(X)), replace=False)
        sub = KMeans(n_clusters=k, n_init=5, random_state=i).fit_predict(X[idx])
        aris.append(adjusted_rand_score(base[idx], sub))
    return float(np.mean(aris))


def perfil(d: pd.DataFrame, rotulos: np.ndarray) -> pd.DataFrame:
    d = d.assign(grupo=rotulos)
    d["pib_per_capita_mil_reais"] = d["pib_mil_reais"] / d["populacao"]
    p = d.groupby("grupo").agg(municipios=("cod_ibge", "size"), populacao_mediana=("populacao", "median"),
                              pib_per_capita_mediano_mil_reais=("pib_per_capita_mil_reais", "median"),
                              postos_100mil_mediano=("postos_por_100mil_hab", "median"),
                              litros_posto_mes_mediano=("litros_otto_por_posto_mes", "median"))
    p["pop_total_milhoes"] = d.groupby("grupo")["populacao"].sum() / 1e6
    return p.round(1)


def projecao_2d(X: np.ndarray) -> np.ndarray:
    return PCA(n_components=2, random_state=SEMENTE).fit_transform(X)
