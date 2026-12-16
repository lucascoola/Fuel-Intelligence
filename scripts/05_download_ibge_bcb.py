"""
Passo 1.5 — Coleta IBGE (municípios, população, PIB, malha) e Banco Central (câmbio, IPCA, Selic).

Uso (na raiz do projeto, com o ambiente virtual ativado):
    python scripts/05_download_ibge_bcb.py
"""

import logging

from fuel_intel.ingestion import bcb, ibge


def main() -> None:
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)-8s %(message)s", datefmt="%H:%M:%S")
    logging.info("Resumo IBGE: %s", ibge.executar())
    logging.info("Resumo BCB: %s", bcb.executar())


if __name__ == "__main__":
    main()
