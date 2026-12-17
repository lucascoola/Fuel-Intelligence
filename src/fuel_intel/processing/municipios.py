"""
Etapa 2, passo 2 — Casamento de municípios: nome na ANP -> código IBGE de 7 dígitos.

Por que isso importa: o código IBGE é a única chave que liga preços, cadastro de postos,
vendas, população, PIB e mapas. Nome de município não serve como chave: muda de grafia
("D'OESTE", "D OESTE", "DOESTE"), tem acento ou não, e às vezes o município é renomeado.

Estratégia em 3 camadas:
1. Chave de comparação agressiva: maiúsculas, sem acento e só letras e números
   ("Santa Bárbara d'Oeste" -> "SANTABARBARADOESTE"), sempre junto com a UF,
   porque há nomes iguais em estados diferentes (ex.: Bom Jesus existe em vários).
2. De-para manual (data/reference/depara_municipios.csv) para o que sobrar.
3. O que ainda não casar vai para reports/municipios_nao_casados.csv. Nada é descartado.
"""

from __future__ import annotations

import json
import logging
import re
import unicodedata
from pathlib import Path

import pandas as pd

from fuel_intel.ingestion.anp_precos import RAIZ

log = logging.getLogger(__name__)

IBGE_JSON = RAIZ / "data" / "raw" / "ibge" / "municipios.json"
DEPARA = RAIZ / "data" / "reference" / "depara_municipios.csv"
PRECOS = RAIZ / "data" / "interim" / "precos"
SAIDA_DIM = RAIZ / "data" / "interim" / "ibge" / "municipios.parquet"
SAIDA_DEPARA = RAIZ / "data" / "interim" / "depara_municipios.parquet"
NAO_CASADOS = RAIZ / "reports" / "municipios_nao_casados.csv"


def chave(nome: str) -> str:
    """'Santa Bárbara d'Oeste' -> 'SANTABARBARADOESTE'."""
    if not isinstance(nome, str):
        return ""
    sem_acento = unicodedata.normalize("NFKD", nome).encode("ascii", "ignore").decode()
    return re.sub(r"[^A-Z0-9]", "", sem_acento.upper())


def _uf_do_municipio(m: dict) -> tuple[str, str]:
    """
    A UF fica aninhada no JSON do IBGE. Alguns municípios novos vêm sem 'microrregiao',
    então tentamos também o caminho pela região imediata/intermediária.
    """
    try:
        uf = m["microrregiao"]["mesorregiao"]["UF"]
    except (TypeError, KeyError):
        uf = m["regiao-imediata"]["regiao-intermediaria"]["UF"]
    return uf["sigla"], uf["regiao"]["sigla"]


def dimensao_municipios() -> pd.DataFrame:
    """Tabela oficial de municípios: código, nome, UF, região e chave de comparação."""
    linhas = []
    for m in json.loads(IBGE_JSON.read_text(encoding="utf-8")):
        uf, regiao = _uf_do_municipio(m)
        linhas.append({"cod_ibge": str(m["id"]), "nome": m["nome"], "uf": uf, "regiao": regiao, "chave": chave(m["nome"])})
    dim = pd.DataFrame(linhas)
    repetidos = dim[dim.duplicated(["uf", "chave"], keep=False)]
    if len(repetidos):
        log.warning("Chaves repetidas dentro da mesma UF (casamento ambíguo):\n%s", repetidos)
    return dim


def nomes_das_fontes() -> pd.DataFrame:
    """Pares (fonte, UF, nome) distintos encontrados nos preços e no cadastro de postos, com a contagem de linhas."""
    partes = []
    if PRECOS.exists():
        precos = pd.concat(
            (pd.read_parquet(a, columns=["uf", "municipio"]) for a in sorted(PRECOS.glob("*.parquet"))), ignore_index=True
        )
        partes.append(precos.astype(str).value_counts().rename("linhas").reset_index().assign(fonte="anp_precos"))
    cadastros = sorted((RAIZ / "data" / "raw" / "anp" / "postos").glob("postos_*.csv"))
    if cadastros:
        postos = pd.read_csv(cadastros[-1], sep=";", dtype=str, usecols=["UF", "MUNICIPIO"])
        postos = postos.rename(columns={"UF": "uf", "MUNICIPIO": "municipio"}).apply(lambda s: s.str.strip().str.upper())
        partes.append(postos.value_counts().rename("linhas").reset_index().assign(fonte="anp_postos"))
    return pd.concat(partes, ignore_index=True)


def casar(nomes: pd.DataFrame, dim: pd.DataFrame) -> pd.DataFrame:
    nomes = nomes.assign(chave=nomes["municipio"].map(chave))
    resultado = nomes.merge(dim[["uf", "chave", "cod_ibge"]], on=["uf", "chave"], how="left")
    resultado["metodo"] = resultado["cod_ibge"].notna().map({True: "automatico", False: None})

    # Camada 2: de-para manual. O código vem do nome oficial, buscado na própria dimensão do IBGE.
    depara = pd.read_csv(DEPARA, dtype=str) if DEPARA.exists() else pd.DataFrame()
    if len(depara):
        depara = depara.assign(chave=depara["nome_fonte"].map(chave), chave_ibge=depara["nome_ibge"].map(chave))
        depara = depara.merge(dim[["uf", "chave", "cod_ibge"]].rename(columns={"chave": "chave_ibge", "cod_ibge": "cod_manual"}),
                              on=["uf", "chave_ibge"], how="left")
        invalidos = depara[depara["cod_manual"].isna()]
        if len(invalidos):
            log.warning("De-para com nome_ibge que não existe na lista do IBGE:\n%s", invalidos[["uf", "nome_fonte", "nome_ibge"]])
        resultado = resultado.merge(depara[["uf", "chave", "cod_manual"]], on=["uf", "chave"], how="left")
        manual = resultado["cod_ibge"].isna() & resultado["cod_manual"].notna()
        resultado.loc[manual, "cod_ibge"] = resultado.loc[manual, "cod_manual"]
        resultado.loc[manual, "metodo"] = "manual"
        resultado = resultado.drop(columns="cod_manual")

    resultado["metodo"] = resultado["metodo"].fillna("nao_casado")
    return resultado


def executar() -> pd.DataFrame:
    dim = dimensao_municipios()
    SAIDA_DIM.parent.mkdir(parents=True, exist_ok=True)
    dim.to_parquet(SAIDA_DIM, index=False)

    resultado = casar(nomes_das_fontes(), dim)
    resultado.to_parquet(SAIDA_DEPARA, index=False)

    nao = resultado[resultado["metodo"] == "nao_casado"].sort_values("linhas", ascending=False)
    NAO_CASADOS.parent.mkdir(parents=True, exist_ok=True)
    nao[["fonte", "uf", "municipio", "linhas"]].to_csv(NAO_CASADOS, index=False, encoding="utf-8")
    return resultado
