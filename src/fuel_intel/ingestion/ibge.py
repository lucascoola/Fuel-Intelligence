"""
Coleta de dados do IBGE pela API de serviço de dados (sem chave de acesso).

- Localidades: lista oficial de municípios com o código IBGE de 7 dígitos.
  Esse código é a CHAVE que vai ligar ANP, IBGE e mapas no banco de dados.
- Agregados (SIDRA):
    tabela 6579, variável 9324 = população residente estimada (pessoas)
    tabela 5938, variável 37   = PIB a preços correntes (mil reais)
  'localidades=N6[all]' significa: nível 6 (município), todos.
- Malhas: contorno de todos os municípios em GeoJSON, para os mapas.

Documentação: https://servicodados.ibge.gov.br/api/docs/
"""

from __future__ import annotations

import logging
from datetime import date

from fuel_intel.ingestion.anp_precos import RAIZ
from fuel_intel.utils.http import baixar_json

log = logging.getLogger(__name__)

API = "https://servicodados.ibge.gov.br/api"
PASTA = RAIZ / "data" / "raw" / "ibge"

# (nome, tabela, variável, primeiro ano)
INDICADORES = [
    ("populacao", 6579, 9324, 2015),
    ("pib", 5938, 37, 2015),
]


def baixar_municipios() -> str:
    return baixar_json(f"{API}/v1/localidades/municipios", PASTA / "municipios.json",
                       fonte="ibge_localidades", periodo=date.today().isoformat())


def baixar_indicador(nome: str, tabela: int, variavel: int, ano: int) -> str:
    """Um arquivo por ano: se um ano não existir (ex.: ano sem estimativa), os outros seguem."""
    url = f"{API}/v3/agregados/{tabela}/periodos/{ano}/variaveis/{variavel}"
    return baixar_json(url, PASTA / nome / f"{nome}_{ano}.json", fonte=f"ibge_{nome}",
                       periodo=str(ano), params={"localidades": "N6[all]"})


def baixar_malha() -> str:
    # qualidade=minima: contornos simplificados, leves o bastante para mapas interativos.
    params = {"intrarregiao": "municipio", "formato": "application/vnd.geo+json", "qualidade": "minima"}
    return baixar_json(f"{API}/v3/malhas/paises/BR", PASTA / "malha_municipios_br.geojson",
                       fonte="ibge_malhas", periodo=date.today().isoformat(), params=params)


def executar() -> dict[str, int]:
    contagem: dict[str, int] = {}

    def conta(status: str) -> None:
        contagem[status] = contagem.get(status, 0) + 1

    conta(baixar_municipios())
    for nome, tabela, variavel, inicio in INDICADORES:
        for ano in range(inicio, date.today().year + 1):
            conta(baixar_indicador(nome, tabela, variavel, ano))
    conta(baixar_malha())
    return contagem
