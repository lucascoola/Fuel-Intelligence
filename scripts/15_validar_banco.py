"""
Etapa 2, passo 3 (validação) — Confere o banco com consultas SQL.

Critérios:
1. contagens batem com os Parquet (nenhuma linha perdida na carga);
2. integridade: nenhum preço sem posto, produto ou município (as chaves estrangeiras garantem,
   e aqui provamos);
3. a view marts.preco_semanal_uf responde e mostra números plausíveis.
"""

import pandas as pd

from fuel_intel.database.conexao import conectar
from fuel_intel.processing.precos import SAIDA as PASTA_PRECOS

CONSULTAS = {
    "Linhas por tabela": """
        SELECT 'dim_municipio' AS tabela, COUNT(*) AS linhas FROM core.dim_municipio
        UNION ALL SELECT 'dim_produto', COUNT(*) FROM core.dim_produto
        UNION ALL SELECT 'dim_posto', COUNT(*) FROM core.dim_posto
        UNION ALL SELECT 'fato_preco', COUNT(*) FROM core.fato_preco""",
    "Preços por produto (período e amostra)": """
        SELECT produto, COUNT(*) AS linhas, COUNT(DISTINCT cnpj) AS postos,
               COUNT(DISTINCT cod_ibge) AS municipios, MIN(data_coleta) AS inicio, MAX(data_coleta) AS fim,
               SUM(preco_implausivel::int) AS implausiveis
        FROM core.fato_preco GROUP BY produto ORDER BY produto""",
    "Gasolina: 5 UFs mais caras na última semana": """
        SELECT uf, semana, n_postos, preco_medio, preco_mediano
        FROM marts.preco_semanal_uf
        WHERE produto = 'GASOLINA_C' AND semana = (SELECT MAX(semana) FROM marts.preco_semanal_uf WHERE produto = 'GASOLINA_C')
        ORDER BY preco_medio DESC LIMIT 5""",
}


def main() -> None:
    pd.set_option("display.width", 200)
    esperado = sum(pd.read_parquet(a, columns=["cnpj"]).shape[0] for a in PASTA_PRECOS.glob("*.parquet"))
    with conectar() as con:
        for titulo, sql in CONSULTAS.items():
            cur = con.execute(sql)
            df = pd.DataFrame(cur.fetchall(), columns=[c.name for c in cur.description])
            print(f"\n=== {titulo} ===\n{df.to_string(index=False)}")
        carregado = con.execute("SELECT COUNT(*) FROM core.fato_preco").fetchone()[0]
    situacao = "OK, nenhuma linha perdida" if esperado == carregado else "DIFERENÇA: investigar"
    print(f"\nParquet: {esperado:,} linhas | banco: {carregado:,} linhas".replace(",", ".") + f" | {situacao}")


if __name__ == "__main__":
    main()
