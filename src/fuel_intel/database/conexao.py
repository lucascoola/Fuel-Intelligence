"""
Conexão com o PostgreSQL.

As credenciais ficam no arquivo .env (fora do Git) e viram variáveis de ambiente PGHOST, PGPORT,
PGDATABASE, PGUSER e PGPASSWORD. O psycopg lê essas variáveis sozinho: a senha nunca aparece no código.
"""

from __future__ import annotations

import os
from pathlib import Path

import psycopg
from dotenv import load_dotenv

from fuel_intel.ingestion.anp_precos import RAIZ

env_path = Path(RAIZ) / ".env"
load_dotenv(env_path, override=True)


def _parametros_conexao(banco: str) -> dict[str, object]:
    params: dict[str, object] = {
        "dbname": banco,
        "host": os.getenv("PGHOST", "127.0.0.1"),
        "port": int(os.getenv("PGPORT", "5433")),
    }
    for chave_env, chave_psycopg in (
        ("PGUSER", "user"),
        ("PGPASSWORD", "password"),
    ):
        valor = os.getenv(chave_env)
        if valor:
            params[chave_psycopg] = valor
    return params


def conectar(banco: str | None = None) -> psycopg.Connection:
    """Abre uma conexão. 'banco' troca o banco de destino (ex.: 'postgres' para criar o fuel_intel)."""
    destino = banco or os.getenv("PGDATABASE", "fuel_intel")
    return psycopg.connect(**_parametros_conexao(destino))


def criar_banco_se_preciso() -> None:
    """Cria o banco do projeto, se ainda não existir."""
    nome = os.getenv("PGDATABASE", "fuel_intel")
    params = _parametros_conexao("postgres")
    with psycopg.connect(**params, autocommit=True) as con:
        existe = con.execute(
            "SELECT 1 FROM pg_database WHERE datname = %s",
            (nome,),
        ).fetchone()
        if existe is None:
            con.execute(f'CREATE DATABASE "{nome}"')

            


