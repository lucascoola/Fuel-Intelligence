"""
Etapa 2, passo 3 — Carga dos dados tratados no PostgreSQL (schema core).

Ordem (as chaves estrangeiras exigem que as dimensões existam antes dos fatos):
1. DDL: schemas e tabelas (sql/ddl/01 e 02);
2. dim_municipio (IBGE) e dim_produto;
3. dim_posto: um registro por CNPJ, com a observação mais recente;
4. fato_preco: arquivo por arquivo, via COPY;
5. índices e views (sql/ddl/03 e sql/marts).

Por que COPY e não pandas.to_sql? O to_sql faz INSERTs linha a linha: 7 milhões de linhas
levariam horas. O COPY é o carregador em massa do PostgreSQL: o mesmo volume em poucos minutos.
"""

from __future__ import annotations

import html
import io
import logging
from pathlib import Path

import pandas as pd

from fuel_intel.database.conexao import conectar, criar_banco_se_preciso
from fuel_intel.ingestion.anp_precos import RAIZ
from fuel_intel.processing.municipios import SAIDA_DEPARA, SAIDA_DIM
from fuel_intel.processing.precos import SAIDA as PASTA_PRECOS
from fuel_intel.processing.precos import _fora_da_faixa

log = logging.getLogger(__name__)
SQL = RAIZ / "sql"

PRODUTOS = [
    ("GASOLINA_C", "R$/L", "GASOLINA"),
    ("GASOLINA_C_ADITIVADA", "R$/L", "GASOLINA"),
    ("ETANOL_HIDRATADO", "R$/L", "ETANOL"),
    ("DIESEL_S500", "R$/L", "DIESEL"),
    ("DIESEL_S10", "R$/L", "DIESEL"),
    ("DIESEL_S50", "R$/L", "DIESEL"),
    ("GNV", "R$/m3", "GNV"),
    ("GLP_P13", "R$/13kg", "GLP"),
]


def rodar_sql(con, arquivo: Path) -> None:
    log.info("SQL: %s", arquivo.relative_to(RAIZ).as_posix())
    con.execute(arquivo.read_text(encoding="utf-8"))


def copiar(con, tabela: str, df: pd.DataFrame) -> None:
    """Envia um DataFrame para uma tabela com COPY (formato CSV em memória). Vazio vira NULL."""
    buffer = io.StringIO()
    df.to_csv(buffer, index=False, header=False, date_format="%Y-%m-%d")
    buffer.seek(0)
    colunas = ", ".join(df.columns)
    with con.cursor().copy(f"COPY {tabela} ({colunas}) FROM STDIN WITH (FORMAT csv)") as cp:
        while bloco := buffer.read(1024 * 1024):
            cp.write(bloco)


def mapa_municipios() -> pd.DataFrame:
    """De-para (uf, nome na ANP) -> cod_ibge, só da fonte de preços."""
    d = pd.read_parquet(SAIDA_DEPARA)
    d = d[(d["fonte"] == "anp_precos") & (d["metodo"] != "nao_casado")]
    return d[["uf", "municipio", "cod_ibge"]].drop_duplicates()


def preparar_arquivo(arquivo: Path, mapa: pd.DataFrame) -> pd.DataFrame:
    """Lê um Parquet de preços e acrescenta cod_ibge e a marca de preço implausível."""
    df = pd.read_parquet(arquivo)
    df["uf"] = df["uf"].astype(str)
    df["municipio"] = df["municipio"].astype(str)
    df = df.merge(mapa, on=["uf", "municipio"], how="left")
    df["preco_implausivel"] = _fora_da_faixa(df)
    return df


def montar_dim_posto(arquivos: list[Path], mapa: pd.DataFrame) -> pd.DataFrame:
    """Resume cada arquivo por CNPJ e depois junta os resumos: nunca carrega os 7 milhões de linhas de uma vez."""
    resumos = []
    for arq in arquivos:
        df = preparar_arquivo(arq, mapa).sort_values("data_coleta")
        g = df.groupby("cnpj", observed=True)
        ultimo = g[["revenda", "cod_ibge", "bairro", "cep", "bandeira", "data_coleta"]].last()
        ultimo["primeira_coleta"] = g["data_coleta"].min()
        resumos.append(ultimo.rename(columns={"data_coleta": "ultima_coleta"}).reset_index())
    todos = pd.concat(resumos).sort_values("ultima_coleta")
    g = todos.groupby("cnpj")
    dim = g[["revenda", "cod_ibge", "bairro", "cep", "bandeira", "ultima_coleta"]].last()
    dim["primeira_coleta"] = g["primeira_coleta"].min()
    for col in ("bandeira", "cod_ibge", "bairro", "revenda", "cep"):
        dim[col] = dim[col].astype("string")
    # A ANP grava "&" como "&amp;" nos nomes (ex.: "OLIVEIRA &amp; FREITAS LTDA"): desfazemos aqui.
    dim["revenda"] = dim["revenda"].map(lambda x: html.unescape(x) if isinstance(x, str) else x)
    return dim.reset_index()[["cnpj", "revenda", "cod_ibge", "bairro", "cep", "bandeira", "primeira_coleta", "ultima_coleta"]]


def executar() -> dict:
    criar_banco_se_preciso()
    arquivos = sorted(PASTA_PRECOS.glob("*.parquet"))
    mapa = mapa_municipios()
    resumo = {}

    with conectar() as con:  # uma transação: se algo falhar, nada fica pela metade
        rodar_sql(con, SQL / "ddl" / "01_schemas.sql")
        rodar_sql(con, SQL / "ddl" / "02_core.sql")

        dim_mun = pd.read_parquet(SAIDA_DIM)[["cod_ibge", "nome", "uf", "regiao"]]
        copiar(con, "core.dim_municipio", dim_mun)
        copiar(con, "core.dim_produto", pd.DataFrame(PRODUTOS, columns=["produto", "unidade", "grupo"]))
        resumo["dim_municipio"] = len(dim_mun)

        log.info("Montando dim_posto a partir de %d arquivos...", len(arquivos))
        dim_posto = montar_dim_posto(arquivos, mapa)
        copiar(con, "core.dim_posto", dim_posto)
        resumo["dim_posto"] = len(dim_posto)

        total = 0
        colunas = ["cnpj", "produto", "data_coleta", "semana", "cod_ibge", "valor_venda",
                   "bandeira", "preco_implausivel", "arquivo_origem"]
        for arq in arquivos:
            df = preparar_arquivo(arq, mapa)
            sem_mun = df["cod_ibge"].isna().sum()
            if sem_mun:
                raise ValueError(f"{arq.name}: {sem_mun} linhas sem código IBGE. Rode antes o script 12.")
            copiar(con, "core.fato_preco", df[colunas])
            total += len(df)
            log.info("  %s: %d linhas carregadas", arq.name, len(df))
        resumo["fato_preco"] = total

        log.info("Criando índices e views...")
        rodar_sql(con, SQL / "ddl" / "03_indices.sql")
        # Só as views 0x (que dependem apenas de fato_preco). As demais são criadas pelo script 16.
        for view in sorted((SQL / "marts").glob("0*.sql")):
            rodar_sql(con, view)
    return resumo
