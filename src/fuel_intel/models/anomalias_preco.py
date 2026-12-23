"""
Detecção de anomalias de preço por posto e semana (Etapa 4, módulo "Anomalias", nível 1).

Duas vistas independentes sobre o mesmo dado, combinadas no fim (opção C do plano):
  A. REGRA explicável: z-score robusto (mediana e MAD) do preço do posto contra o grupo da mesma semana
     (município, se houver postos suficientes; senão a UF) E desvio percentual mínimo. Dá o motivo de cada alerta.
  B. MODELO: Isolation Forest (scikit-learn) sobre três variáveis (desvio relativo, z robusto, variação sobre a
     observação anterior do próprio posto). Pega combinações incomuns que a regra não enxerga.

Não existe rótulo de "anomalia verdadeira" na fonte. Os alertas são CANDIDATOS a investigação, não erros confirmados.
Limiares são parâmetros de trabalho (escolha nossa), não verdades.
"""
from __future__ import annotations

import numpy as np
import pandas as pd
from sklearn.ensemble import IsolationForest

# Parâmetros de trabalho (todos ajustáveis; documentados no relatório)
MIN_POSTOS_MUNICIPIO = 5      # com menos postos na semana, a referência passa a ser a UF
PISO_MAD_PCT = 0.01           # MAD mínimo = 1% do preço mediano (evita z gigante quando todos cobram igual)
Z_REGRA = 4.0                 # |z robusto| mínimo para a regra A
DESVIO_REGRA = 0.10           # |desvio| mínimo (10% da referência) para a regra A
SALTO = 0.25                  # variação de 25% sobre o preço anterior do próprio posto = "salto"
DIAS_MAX_ANTERIOR = 14        # só compara com observação anterior de até 14 dias
CONTAMINACAO_IF = 0.005       # fração esperada pelo modelo (parâmetro do Isolation Forest, não uma verdade)
MIN_OBS_POSTO = 8             # histórico mínimo para conhecer o "nível habitual" de um posto frente aos vizinhos
PERSISTENTE_DESVIO = 0.10     # posto "persistentemente fora": desvio habitual de pelo menos 10% ...
PERSISTENTE_SHARE = 0.70      # ... em pelo menos 70% das suas observações, sempre do mesmo lado
CONGELADO_OBS = 3             # preço idêntico em pelo menos 3 observações seguidas ...
CONGELADO_REF = 0.05          # ... enquanto a referência dos vizinhos mudou pelo menos 5%
SEMENTE = 42


def _estatisticas_grupo(df: pd.DataFrame, chaves: list[str]) -> tuple[pd.Series, pd.Series, pd.Series]:
    """Mediana, MAD e contagem do preço dentro de cada grupo (ex.: município e semana)."""
    g = df.groupby(chaves, sort=False)["valor_venda"]
    mediana = g.transform("median")
    n = g.transform("count")
    desvio_abs = (df["valor_venda"] - mediana).abs()
    mad = desvio_abs.groupby([df[c] for c in chaves], sort=False).transform("median")
    return mediana, mad, n


def calcular_variaveis(df: pd.DataFrame) -> pd.DataFrame:
    """
    Recebe colunas: cnpj, cod_ibge, uf, semana, data_coleta, valor_venda (um único produto).
    Acrescenta: referencia, nivel_ref ('municipio' ou 'uf'), desvio, escala, z_robusto, desvio_habitual (do posto),
    referencia_ajustada, desvio_ajustado, z_ajustado e variacao_anterior.
    """
    df = df.sort_values(["cnpj", "data_coleta"]).reset_index(drop=True)
    med_m, mad_m, n_m = _estatisticas_grupo(df, ["cod_ibge", "semana"])
    med_u, mad_u, _ = _estatisticas_grupo(df, ["uf", "semana"])
    usa_mun = n_m >= MIN_POSTOS_MUNICIPIO
    df["referencia"] = med_m.where(usa_mun, med_u)
    mad = mad_m.where(usa_mun, mad_u)
    df["nivel_ref"] = np.where(usa_mun, "municipio", "uf")
    mad = np.maximum(mad, PISO_MAD_PCT * df["referencia"])
    df["desvio"] = df["valor_venda"] / df["referencia"] - 1
    df["escala"] = 1.4826 * mad      # desvio-padrão "robusto" do grupo, em R$
    df["z_robusto"] = (df["valor_venda"] - df["referencia"]) / df["escala"]

    # Nível habitual do posto frente aos vizinhos (mediana do seu desvio ao longo do tempo). Um posto de rodovia ou
    # de bairro nobre pode ser sempre 15% mais caro: isso é POSIÇÃO DE MERCADO, não anomalia. O alerta compara o preço
    # com o que se espera DESTE posto (referência dos vizinhos x nível habitual), não só com os vizinhos.
    n_obs = df.groupby("cnpj")["desvio"].transform("count")
    habitual = df.groupby("cnpj")["desvio"].transform("median").where(n_obs >= MIN_OBS_POSTO, 0.0)
    df["desvio_habitual"] = habitual
    df["referencia_ajustada"] = df["referencia"] * (1 + habitual)
    df["desvio_ajustado"] = df["valor_venda"] / df["referencia_ajustada"] - 1
    df["z_ajustado"] = (df["valor_venda"] - df["referencia_ajustada"]) / df["escala"]

    # variação sobre a observação anterior do MESMO posto (se for recente)
    anterior = df.groupby("cnpj")["valor_venda"].shift(1)
    dias = (df["data_coleta"] - df.groupby("cnpj")["data_coleta"].shift(1)).dt.days
    df["variacao_anterior"] = (df["valor_venda"] / anterior - 1).where(dias <= DIAS_MAX_ANTERIOR)

    # Preço "congelado": o posto repete exatamente o mesmo preço enquanto o mercado se mexe (preço desatualizado?).
    mudou = df["valor_venda"].ne(df.groupby("cnpj")["valor_venda"].shift(1))
    bloco = mudou.groupby(df["cnpj"]).cumsum()
    df["obs_mesmo_preco"] = df.groupby([df["cnpj"], bloco]).cumcount() + 1
    ref_inicio = df.groupby([df["cnpj"], bloco])["referencia"].transform("first")
    df["variacao_ref_no_periodo"] = df["referencia"] / ref_inicio - 1
    return df


def regra_a(df: pd.DataFrame) -> pd.Series:
    return (df["z_ajustado"].abs() >= Z_REGRA) & (df["desvio_ajustado"].abs() >= DESVIO_REGRA)


def postos_persistentes(df: pd.DataFrame) -> pd.DataFrame:
    """
    Postos que ficam SEMPRE bem acima ou abaixo dos vizinhos (posição de mercado, não anomalia pontual).
    Interessante para inteligência de mercado: quem pratica preço premium ou de desconto de forma estrutural.
    """
    g = df.groupby("cnpj")
    base = pd.DataFrame({"observacoes": g["desvio"].count(), "desvio_habitual": g["desvio"].median(),
                         "cod_ibge": g["cod_ibge"].first(), "uf": g["uf"].first()})
    mesmo_lado = df.assign(lado=np.sign(df["desvio"]), grande=df["desvio"].abs() >= PERSISTENTE_DESVIO)
    base["share_fora"] = mesmo_lado.groupby("cnpj").apply(
        lambda x: (x["grande"] & (x["lado"] == np.sign(x["desvio"].median()))).mean(), include_groups=False)
    ok = (base["observacoes"] >= MIN_OBS_POSTO) & (base["desvio_habitual"].abs() >= PERSISTENTE_DESVIO) & (base["share_fora"] >= PERSISTENTE_SHARE)
    return base[ok].sort_values("desvio_habitual", key=lambda s: -s.abs())


def _matriz(df: pd.DataFrame) -> np.ndarray:
    return np.column_stack([
        df["desvio_ajustado"].clip(-1, 2).to_numpy(),
        df["z_ajustado"].clip(-20, 20).to_numpy(),
        df["variacao_anterior"].fillna(0).clip(-0.5, 0.5).to_numpy(),
    ])


def treinar_modelo(df: pd.DataFrame, amostra: int = 200_000) -> IsolationForest:
    base = df.sample(min(amostra, len(df)), random_state=SEMENTE)
    modelo = IsolationForest(n_estimators=100, contamination=CONTAMINACAO_IF, random_state=SEMENTE, n_jobs=-1)
    return modelo.fit(_matriz(base))


def modelo_b(df: pd.DataFrame, modelo: IsolationForest) -> pd.Series:
    return pd.Series(modelo.predict(_matriz(df)) == -1, index=df.index)


def motivo(df: pd.DataFrame) -> pd.Series:
    """Texto curto com a razão mais forte de cada alerta."""
    m = np.select(
        [(df["valor_venda"] >= 2 * df["referencia"]) | (df["valor_venda"] <= 0.5 * df["referencia"]),
         df["variacao_anterior"].abs() >= SALTO,
         (df["obs_mesmo_preco"] >= CONGELADO_OBS) & (df["variacao_ref_no_periodo"].abs() >= CONGELADO_REF)],
        ["≥ 2x ou ≤ ½ da referência (possível erro de digitação)", "salto ≥ 25% sobre o próprio preço anterior",
         "preço parado enquanto os vizinhos se moveram (possível preço desatualizado)"],
        default="desvio em relação ao nível habitual do posto e dos vizinhos")
    return pd.Series(m, index=df.index)


def marcar(df: pd.DataFrame, modelo: IsolationForest) -> pd.DataFrame:
    df = df.copy()
    df["alerta_regra"] = regra_a(df)
    df["alerta_modelo"] = modelo_b(df, modelo)
    df["nivel"] = np.select([df["alerta_regra"] & df["alerta_modelo"], df["alerta_regra"], df["alerta_modelo"]],
                            ["confirmado", "so_regra", "so_modelo"], default="")
    df["motivo"] = motivo(df)
    return df


def teste_simulado(df: pd.DataFrame, modelo: IsolationForest, magnitudes=(0.10, 0.25, 0.50), n: int = 3000) -> pd.DataFrame:
    """
    SIMULADO (não é resultado real): escolhe postos aleatórios, multiplica o preço por (1 ± magnitude) e mede quantos
    o detector acha. Serve só para saber a sensibilidade do método, não para dizer quantas anomalias existem.
    """
    rng = np.random.default_rng(SEMENTE)
    base = df[(df["desvio_ajustado"].abs() < 0.05)].dropna(subset=["referencia"])
    linhas = []
    for mag in magnitudes:
        amostra = base.sample(min(n, len(base)), random_state=SEMENTE).copy()
        sinal = rng.choice([-1, 1], size=len(amostra))
        amostra["valor_venda"] = amostra["valor_venda"] * (1 + sinal * mag)
        amostra["desvio_ajustado"] = amostra["valor_venda"] / amostra["referencia_ajustada"] - 1
        amostra["z_ajustado"] = (amostra["valor_venda"] - amostra["referencia_ajustada"]) / amostra["escala"]
        amostra["variacao_anterior"] = np.nan   # conservador: sem ajuda do histórico do posto
        a, b = regra_a(amostra), modelo_b(amostra, modelo)
        linhas.append({"magnitude": f"±{mag:.0%}", "simulados": len(amostra), "achados_regra_%": round(100 * a.mean(), 1),
                       "achados_modelo_%": round(100 * b.mean(), 1), "achados_algum_%": round(100 * (a | b).mean(), 1)})
    return pd.DataFrame(linhas)
