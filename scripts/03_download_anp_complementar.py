"""
Passo 1.4 — Baixa os preços mensais recentes, o cadastro de postos e as vendas da ANP.

Uso (na raiz do projeto, com o ambiente virtual ativado):
    python scripts/03_download_anp_complementar.py
"""

import logging

from fuel_intel.ingestion import anp_complementar


def main() -> None:
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)-8s %(message)s", datefmt="%H:%M:%S")
    resumo = anp_complementar.executar()
    for fonte, contagem in resumo.items():
        logging.info("Resumo %s: %s", fonte, contagem)


if __name__ == "__main__":
    main()
