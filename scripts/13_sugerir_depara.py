"""
Etapa 2, passo 2 (apoio) — Sugere o nome oficial do IBGE para cada município não casado.

Técnica: "fuzzy matching" (casamento aproximado). Para cada nome não casado, compara
com todos os municípios DA MESMA UF e mede a semelhança de 0 a 1 (difflib, biblioteca padrão).
Ex.: "SANTA ISABEL DO PARA" x "Santa Izabel do Pará" -> 0,97.

IMPORTANTE: é só sugestão. Semelhança alta não prova que é o mesmo município, e um
município renomeado pode não se parecer em nada com o nome antigo. Você confere cada
caso antes de copiar para data/reference/depara_municipios.csv.

Uso:
    python scripts/13_sugerir_depara.py
Saída:
    reports/sugestoes_depara.csv  (rascunho para revisão, no mesmo formato do de-para)
"""

from difflib import SequenceMatcher
from pathlib import Path

import pandas as pd

from fuel_intel.processing.municipios import NAO_CASADOS, SAIDA_DIM, chave

RAIZ = Path(__file__).resolve().parents[1]
SAIDA = RAIZ / "reports" / "sugestoes_depara.csv"


def main() -> None:
    nao = pd.read_csv(NAO_CASADOS, dtype=str)
    dim = pd.read_parquet(SAIDA_DIM)
    linhas = []
    for _, n in nao.iterrows():
        candidatos = dim[dim["uf"] == n["uf"]].copy()
        candidatos["semelhanca"] = candidatos["chave"].map(lambda c: SequenceMatcher(None, chave(n["municipio"]), c).ratio())
        top = candidatos.nlargest(3, "semelhanca")
        print(f"\n{n['uf']} | {n['municipio']}  ({n['linhas']} postos)")
        for _, c in top.iterrows():
            print(f"    {c['semelhanca']:.2f}  {c['nome']}  ({c['cod_ibge']})")
        melhor = top.iloc[0]
        linhas.append({
            "uf": n["uf"],
            "nome_fonte": n["municipio"],
            "nome_ibge": melhor["nome"],
            "motivo": f"grafia diferente (semelhança {melhor['semelhanca']:.2f}) - CONFERIR",
            "fonte_url": "https://servicodados.ibge.gov.br/api/v1/localidades/municipios",
        })
    pd.DataFrame(linhas).to_csv(SAIDA, index=False, encoding="utf-8")
    print(f"\nRascunho salvo em {SAIDA.relative_to(RAIZ)}. Revise antes de copiar para o de-para.")


if __name__ == "__main__":
    main()
