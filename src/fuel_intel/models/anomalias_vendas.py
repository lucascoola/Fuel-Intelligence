"""
Anomalias de vendas por município (Etapa 4, módulo "Anomalias", nível 3).

Pergunta: que municípios vendem muito mais (ou muito menos) combustível por habitante do que municípios parecidos?
Método: z-score robusto (mediana e MAD) de log(litros por habitante) dentro de um grupo de pares:
  pares = mesmo ano, mesmo grupo de produto, mesma UF e mesma faixa de população;
  se o grupo tiver menos de MIN_PARES municípios, os pares passam a ser todo o Brasil na mesma faixa de população.
Log porque a razão (3x mais, 3x menos) é a leitura natural; faixa de população porque cidades pequenas e grandes
não são comparáveis (cidade grande atende gente de fora).

IMPORTANTE: litros por habitante alto NÃO prova erro. Pode ser posto de rodovia, base de distribuição ou venda
registrada no município da distribuidora (hipótese, não verificada). Alerta = candidato a investigação.
"""
from __future__ import annotations

import numpy as np
import pandas as pd

FAIXAS = [0, 5_000, 20_000, 100_000, np.inf]
ROTULOS = ["<5 mil", "5-20 mil", "20-100 mil", ">100 mil"]
MIN_PARES = 8                 # pares mínimos no grupo UF x faixa
PISO_ESCALA = 0.15            # escala mínima em log (≈ ±16%), evita z gigante em grupos muito homogêneos
Z_MIN = 4.0
RAZAO_MIN = 3.0               # precisa vender ao menos 3x (ou no máximo 1/3) do esperado


def detectar(df: pd.DataFrame) -> pd.DataFrame:
    """
    Entrada (formato longo): ano, cod_ibge, uf, populacao, grupo (ex.: 'OTTO', 'DIESEL'), litros.
    Saída: as mesmas linhas válidas com l_hab, faixa, nivel_pares, esperado_l_hab, razao, z, alerta.
    """
    d = df[(df["populacao"] > 0) & (df["litros"] > 0)].copy()
    d["l_hab"] = d["litros"] / d["populacao"]
    d["log_l_hab"] = np.log(d["l_hab"])
    d["faixa"] = pd.cut(d["populacao"], FAIXAS, labels=ROTULOS, right=False).astype(str)

    def estat(chaves):
        g = d.groupby(chaves, observed=True)["log_l_hab"]
        med = g.transform("median")
        mad = (d["log_l_hab"] - med).abs().groupby([d[c] for c in chaves], observed=True).transform("median")
        return med, mad, g.transform("count")

    med_uf, mad_uf, n_uf = estat(["ano", "grupo", "uf", "faixa"])
    med_br, mad_br, _ = estat(["ano", "grupo", "faixa"])
    usa_uf = n_uf >= MIN_PARES
    med = med_uf.where(usa_uf, med_br)
    mad = mad_uf.where(usa_uf, mad_br)
    d["nivel_pares"] = np.where(usa_uf, "UF+faixa", "Brasil+faixa")
    escala = np.maximum(1.4826 * mad, PISO_ESCALA)
    d["esperado_l_hab"] = np.exp(med)
    d["razao"] = d["l_hab"] / d["esperado_l_hab"]
    d["z"] = (d["log_l_hab"] - med) / escala
    d["alerta"] = (d["z"].abs() >= Z_MIN) & ((d["razao"] >= RAZAO_MIN) | (d["razao"] <= 1 / RAZAO_MIN))
    return d.drop(columns="log_l_hab")


def persistencia(d: pd.DataFrame) -> pd.DataFrame:
    """Por município e grupo: em quantos dos anos analisados houve alerta, e do mesmo lado?"""
    g = d.groupby(["cod_ibge", "grupo"])
    out = pd.DataFrame({"anos_analisados": g["ano"].nunique(), "anos_com_alerta": g["alerta"].sum(),
                        "razao_mediana": g["razao"].median()})
    out["tipo"] = np.where(out["anos_com_alerta"] == 0, "",
                           np.where(out["anos_com_alerta"] >= np.maximum(2, 0.6 * out["anos_analisados"]), "estrutural", "pontual"))
    return out.reset_index()
