"""
Passo 1.3 — Baixa a série histórica de preços da ANP (arquivos semestrais).

Uso (na raiz do projeto, com o ambiente virtual ativado):
    python scripts/01_download_anp_precos.py                 # MVP: 2019 até hoje
    python scripts/01_download_anp_precos.py --inicio 2004   # série completa
    python scripts/01_download_anp_precos.py --forcar        # baixa de novo o que já existe
"""

import argparse
import logging
from datetime import date

from fuel_intel.ingestion import anp_precos


def main() -> None:
    parser = argparse.ArgumentParser(description="Download dos preços semestrais da ANP")
    parser.add_argument("--inicio", type=int, default=2019, help="primeiro ano (padrão: 2019)")
    parser.add_argument("--fim", type=int, default=date.today().year, help="último ano (padrão: ano atual)")
    parser.add_argument("--forcar", action="store_true", help="baixa de novo arquivos já existentes")
    args = parser.parse_args()

    # Mensagens com horário, para acompanhar o progresso e diagnosticar erros.
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)-8s %(message)s", datefmt="%H:%M:%S")

    contagem = anp_precos.executar(args.inicio, args.fim, forcar=args.forcar)
    logging.info("Resumo: %s", contagem)


if __name__ == "__main__":
    main()
