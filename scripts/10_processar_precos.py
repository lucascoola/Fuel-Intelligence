"""
Etapa 2, passo 1 — Lê todos os arquivos de preços da ANP, padroniza e grava em Parquet.

Uso:
    python scripts/10_processar_precos.py

Saídas:
    data/interim/precos/*.parquet   (um por arquivo de origem)
    reports/qualidade_precos.csv    (relatório de qualidade)
"""

import logging

import pandas as pd

from fuel_intel.processing import precos


def main() -> None:
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)-8s %(message)s", datefmt="%H:%M:%S")
    rel = precos.executar()

    pd.set_option("display.width", 250)
    pd.set_option("display.max_columns", 20)
    print("\n=== Relatório de qualidade ===")
    print(rel.drop(columns=["codificacao"]).to_string(index=False))
    lidas, finais = rel["linhas_lidas"].sum(), rel["linhas_finais"].sum()
    print(f"\nTotal: {lidas:,} linhas lidas -> {finais:,} linhas finais ({100 * finais / lidas:.2f}% aproveitadas)".replace(",", "."))


if __name__ == "__main__":
    main()
