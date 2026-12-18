"""
Etapa 2, passo 3 — Cria o banco fuel_intel e carrega as tabelas do schema core.

Antes da primeira vez:
    1. copie .env.example para .env e coloque a senha do usuário postgres;
    2. pip install -r requirements.txt

Uso:
    python scripts/14_carregar_banco.py
"""

import logging
import time

from fuel_intel.database import carga


def main() -> None:
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)-8s %(message)s", datefmt="%H:%M:%S")
    inicio = time.time()
    resumo = carga.executar()
    logging.info("Carga concluída em %.1f min: %s", (time.time() - inicio) / 60, resumo)


if __name__ == "__main__":
    main()
