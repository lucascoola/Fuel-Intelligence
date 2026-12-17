"""
Etapa 2, passo 2 — Casa os municípios da ANP (preços e cadastro de postos) com o código IBGE.

Uso:
    python scripts/12_casar_municipios.py

Ciclo de trabalho:
1. rode o script;
2. abra reports/municipios_nao_casados.csv;
3. para cada caso, ache o nome oficial na lista do IBGE e acrescente uma linha
   em data/reference/depara_municipios.csv;
4. rode de novo, até a cobertura de linhas passar de 99,9%.
"""

import logging

from fuel_intel.processing import municipios


def main() -> None:
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)-8s %(message)s", datefmt="%H:%M:%S")
    r = municipios.executar()

    print("\n=== Cobertura do casamento ===")
    for fonte, g in r.groupby("fonte"):
        casados = g["metodo"] != "nao_casado"
        print(f"{fonte}: {casados.sum()} de {len(g)} nomes distintos casados | "
              f"{100 * g.loc[casados, 'linhas'].sum() / g['linhas'].sum():.3f}% das linhas | "
              f"por método: {g['metodo'].value_counts().to_dict()}")

    nao = r[r["metodo"] == "nao_casado"].sort_values("linhas", ascending=False)
    print(f"\nNão casados: {len(nao)} (lista completa em reports/municipios_nao_casados.csv)")
    if len(nao):
        print(nao[["fonte", "uf", "municipio", "linhas"]].head(30).to_string(index=False))


if __name__ == "__main__":
    main()
