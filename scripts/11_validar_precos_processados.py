"""
Etapa 2, passo 1 (validação) — Abre os Parquet processados e confere o resultado.

Critérios:
- todos os arquivos leem juntos, com os mesmos tipos de coluna;
- CNPJ com 14 dígitos e CEP com 8 em todas as linhas;
- a lista de produtos e unidades é a esperada (sem variações de escrita);
- preço médio por produto e ano faz sentido (ex.: gasolina entre R$ 4 e R$ 8 por litro).
"""

from pathlib import Path

import pandas as pd

RAIZ = Path(__file__).resolve().parents[1]
PASTA = RAIZ / "data" / "interim" / "precos"


def main() -> None:
    # Lê só as colunas necessárias: o Parquet permite isso, o CSV não.
    colunas = ["cnpj", "cep", "uf", "produto", "unidade", "data_coleta", "valor_venda"]
    df = pd.concat((pd.read_parquet(a, columns=colunas) for a in sorted(PASTA.glob("*.parquet"))), ignore_index=True)
    print(f"Linhas: {len(df):,} | período: {df['data_coleta'].min():%d/%m/%Y} a {df['data_coleta'].max():%d/%m/%Y}".replace(",", "."))
    print(f"Postos distintos (CNPJ): {df['cnpj'].nunique():,} | UFs: {df['uf'].nunique()}".replace(",", "."))
    print(f"CNPJ fora de 14 dígitos: {(df['cnpj'].str.len() != 14).sum()} | CEP fora de 8 dígitos: {(df['cep'].str.len() != 8).sum()}")

    print("\nProdutos x unidades (linhas):")
    print(df.groupby(["produto", "unidade"], observed=True).size().to_string())

    print("\nPreço médio de venda por produto e ano:")
    df["ano"] = df["data_coleta"].dt.year
    tabela = df.pivot_table(index="produto", columns="ano", values="valor_venda", aggfunc="mean", observed=True).round(2)
    print(tabela.to_string())


if __name__ == "__main__":
    main()
