"""
Etapa 2, passo 4 — Carrega no banco: cadastro de postos, vendas, população, PIB, BCB e ICMS.
Rode DEPOIS do script 14. Pode ser repetido à vontade (apaga e recria só estas tabelas).

Uso:
    python scripts/16_carregar_complementares.py

Obs.: se você rodar o 14 de novo, rode o 16 em seguida (o 14 recria o fato_preco e derruba as views que dependem dele).
"""

import logging

from fuel_intel.database import carga_complementar


def main() -> None:
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)-8s %(message)s", datefmt="%H:%M:%S")
    resumo = carga_complementar.executar()
    for chave, valor in resumo.items():
        print(f"{chave:32s} {valor:>12,}".replace(",", "."))


if __name__ == "__main__":
    main()
