"""Configuração comum dos testes: coloca src/ no caminho e abre uma conexão com o banco (ou pula os testes de banco)."""
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))


@pytest.fixture(scope="session")
def con():
    """Conexão com o banco real do projeto. Se o banco não estiver acessível, os testes de banco são pulados."""
    try:
        from fuel_intel.database.conexao import conectar
        c = conectar()
    except Exception as erro:  # noqa: BLE001
        pytest.skip(f"Banco indisponível: {erro}")
    yield c
    c.close()


@pytest.fixture(scope="session")
def consulta(con):
    """Atalho: consulta(sql) devolve a lista de linhas."""
    return lambda sql: con.execute(sql).fetchall()
