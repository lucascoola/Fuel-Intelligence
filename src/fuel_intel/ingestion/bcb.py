"""
Coleta de séries do Banco Central pelo SGS (Sistema Gerenciador de Séries Temporais).

Séries usadas:
    1   = câmbio livre, dólar americano, venda (diária, R$ por US$)
    433 = IPCA, variação mensal (%)
    432 = meta da taxa Selic definida pelo Copom (% ao ano)

Armadilhas da API, já tratadas aqui:
- desde 26/03/2025, cada consulta aceita no máximo 10 anos -> baixamos em janelas de 5 anos;
- sem dataFinal a consulta falha -> sempre informamos as duas datas;
- datas no formato dd/mm/aaaa.
"""

from __future__ import annotations

import logging
from datetime import date

from fuel_intel.ingestion.anp_precos import RAIZ
from fuel_intel.utils.http import baixar_json

log = logging.getLogger(__name__)

URL = "https://api.bcb.gov.br/dados/serie/bcdata.sgs.{codigo}/dados"
PASTA = RAIZ / "data" / "raw" / "bcb"
SERIES = {1: "dolar_venda_diario", 433: "ipca_mensal", 432: "selic_meta"}
ANO_INICIO = 2015
ANOS_POR_JANELA = 5


def janelas(ano_inicio: int, hoje: date) -> list[tuple[date, date]]:
    """Ex.: 2015-2019, 2020-2024, 2025-hoje. Cada janela fica bem abaixo do limite de 10 anos."""
    resultado = []
    for ano in range(ano_inicio, hoje.year + 1, ANOS_POR_JANELA):
        fim = min(date(ano + ANOS_POR_JANELA - 1, 12, 31), hoje)
        resultado.append((date(ano, 1, 1), fim))
    return resultado


def executar(forcar_janela_atual: bool = True) -> dict[str, int]:
    hoje = date.today()
    contagem: dict[str, int] = {}
    for codigo, nome in SERIES.items():
        for inicio, fim in janelas(ANO_INICIO, hoje):
            destino = PASTA / nome / f"{nome}_{inicio:%Y}-{fim:%Y}.json"
            # A janela que termina hoje ainda recebe dados novos: sempre a baixamos de novo.
            forcar = forcar_janela_atual and fim == hoje
            status = baixar_json(
                URL.format(codigo=codigo), destino, fonte=f"bcb_{nome}", periodo=f"{inicio:%Y}-{fim:%Y}",
                params={"formato": "json", "dataInicial": f"{inicio:%d/%m/%Y}", "dataFinal": f"{fim:%d/%m/%Y}"},
                forcar=forcar,
            )
            contagem[status] = contagem.get(status, 0) + 1
    return contagem
