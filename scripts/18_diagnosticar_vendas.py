"""
Etapa 2, passo 4 (diagnóstico) — Mostra como cada linha de vendas por município foi resolvida
(exato, nome_uf, prefixo6, ambiguo, nao_resolvido), os casos de chave repetida e os municípios
com venda mas sem nenhum posto no cadastro.

Só LÊ: não altera arquivos nem o banco.

Uso:
    python scripts/18_diagnosticar_vendas.py
"""

import pandas as pd

from fuel_intel.database.carga_complementar import RAW, ler_csv, resolver_codigos
from fuel_intel.database.conexao import conectar
from fuel_intel.processing.municipios import SAIDA_DIM

pd.set_option("display.width", 220)
pd.set_option("display.max_columns", 30)


def resolucao() -> None:
    dim = pd.read_parquet(SAIDA_DIM)
    partes = []
    for arq in sorted((RAW / "anp" / "vendas" / "municipio_anual").glob("*.csv")):
        df = resolver_codigos(ler_csv(arq).drop_duplicates().reset_index(drop=True), dim)
        df["arquivo"] = arq.name.replace("vendas-anuais-de-", "").replace("-por-municipio.csv", "")
        partes.append(df[["arquivo", "ano", "uf", "municipio", "codigo ibge", "cod_oficial", "metodo"]])
    d = pd.concat(partes)
    d["ano"] = pd.to_numeric(d["ano"], errors="coerce")

    print("=== Resolução por arquivo ===")
    print(pd.crosstab(d["arquivo"], d["metodo"]).to_string())
    print("\n=== Resolução por período ===")
    d["periodo"] = pd.cut(d["ano"], [1989, 1991, 1999, 2010, 2030], labels=["1990-91", "1992-99", "2000-10", "2011+"])
    print(pd.crosstab(d["periodo"], d["metodo"]).to_string())

    # Chaves repetidas: duas linhas do MESMO arquivo e ano que viraram o mesmo município.
    r = d[d["cod_oficial"].notna()]
    rep = r[r.duplicated(["arquivo", "ano", "cod_oficial"], keep=False)]
    print(f"\n=== Chaves repetidas: {len(rep)} linhas em {rep.groupby(['arquivo', 'ano', 'cod_oficial']).ngroups} grupos ===")
    if len(rep):
        combos = rep.groupby(["arquivo", "ano", "cod_oficial"])["metodo"].agg(lambda m: " + ".join(sorted(m)))
        print("Combinações de método dentro dos grupos:")
        print(combos.value_counts().head(10).to_string())
        exemplos = rep.sort_values(["arquivo", "ano", "cod_oficial"]).head(16)
        print("\nExemplos (cod_oficial é onde as linhas colidiram):")
        print(exemplos[["arquivo", "ano", "uf", "municipio", "codigo ibge", "cod_oficial", "metodo"]].to_string(index=False))

    for metodo in ("ambiguo", "nao_resolvido"):
        x = d[d["metodo"] == metodo]
        print(f"\n=== {metodo}: {len(x)} linhas, {x['codigo ibge'].nunique()} códigos ===")
        print("Por ano:", x.groupby("ano").size().to_dict())
        print(x.groupby(["codigo ibge", "uf", "municipio"]).size().sort_values(ascending=False).head(12).to_string())


def sem_posto() -> None:
    with conectar() as con:
        cur = con.execute("""
            SELECT cod_ibge, nome, uf, populacao, ROUND(litros_otto / 1e6, 2) AS milhoes_litros,
                   ROUND(litros_otto / NULLIF(populacao, 0)) AS litros_por_habitante
            FROM marts.mercado_municipio WHERE n_postos_anp = 0 AND litros_otto > 0 ORDER BY litros_otto DESC""")
        df = pd.DataFrame(cur.fetchall(), columns=[c.name for c in cur.description])
        media = con.execute("SELECT ROUND(SUM(litros_otto) / SUM(populacao)) FROM marts.mercado_municipio").fetchone()[0]
    print(f"\n=== Municípios com venda e sem posto no cadastro (média do Brasil: {media} L/habitante) ===")
    print(df.to_string(index=False))


if __name__ == "__main__":
    resolucao()
    sem_posto()
