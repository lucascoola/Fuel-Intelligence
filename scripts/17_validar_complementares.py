"""
Etapa 2, passo 4 (validação) — Confere as tabelas complementares com SQL.

A checagem mais importante é CRUZADA: duas fontes diferentes da ANP medem a mesma coisa
(vendas de gasolina C), uma por município/ano (litros) e outra por UF/mês (m3).
Somadas, devem dar quase o mesmo número. Se não derem, há erro de leitura ou de unidade.
"""

import pandas as pd

from fuel_intel.database.conexao import conectar

CONSULTAS = {
    # 'distintos' = cadastro: postos com município; vendas/população/PIB: municípios (ou UFs); BCB: séries; ICMS: produtos.
    "Linhas por tabela": """
        SELECT 'cadastro_posto' AS tabela, COUNT(*) AS linhas, COUNT(cod_ibge) AS distintos FROM core.cadastro_posto
        UNION ALL SELECT 'fato_venda_municipio', COUNT(*), COUNT(DISTINCT cod_ibge) FROM core.fato_venda_municipio
        UNION ALL SELECT 'fato_venda_uf_mes', COUNT(*), COUNT(DISTINCT uf) FROM core.fato_venda_uf_mes
        UNION ALL SELECT 'populacao', COUNT(*), COUNT(DISTINCT cod_ibge) FROM core.populacao
        UNION ALL SELECT 'pib_municipal', COUNT(*), COUNT(DISTINCT cod_ibge) FROM core.pib_municipal
        UNION ALL SELECT 'serie_bcb', COUNT(*), COUNT(DISTINCT serie) FROM core.serie_bcb
        UNION ALL SELECT 'icms_ad_rem', COUNT(*), COUNT(DISTINCT produto) FROM core.icms_ad_rem""",
    "Produtos na série de vendas por UF (para conferir os nomes)": """
        SELECT produto, MIN(ano) AS desde, MAX(ano) AS ate, COUNT(*) AS linhas
        FROM core.fato_venda_uf_mes GROUP BY produto ORDER BY produto""",
    "Validação cruzada: gasolina C, município/ano (L) x UF/mês (m3), em milhões de litros": """
        SELECT m.ano,
               ROUND(m.total / 1e6)            AS soma_municipios,
               ROUND(u.total * 1000 / 1e6)     AS soma_ufs,
               ROUND(100.0 * m.total / NULLIF(u.total * 1000, 0), 1) AS razao_pct
        FROM (SELECT ano, SUM(quantidade) AS total FROM core.fato_venda_municipio
              WHERE produto = 'GASOLINA_C' GROUP BY ano) m
        JOIN (SELECT ano, SUM(volume_m3) AS total FROM core.fato_venda_uf_mes
              WHERE produto ILIKE 'GASOLINA C%' GROUP BY ano) u USING (ano)
        WHERE m.ano >= 2019 ORDER BY m.ano""",
    "População total do Brasil por ano (milhões)": """
        SELECT ano, COUNT(*) AS municipios, ROUND(SUM(populacao) / 1e6, 1) AS milhoes
        FROM core.populacao GROUP BY ano ORDER BY ano""",
    "10 municípios com maior venda de gasolina+etanol (view marts.mercado_municipio)": """
        SELECT nome, uf, populacao, n_postos_anp, ROUND(litros_otto / 1e6) AS milhoes_litros,
               postos_por_100mil_hab, tem_pesquisa_precos
        FROM marts.mercado_municipio ORDER BY litros_otto DESC NULLS LAST LIMIT 10""",
    "Municípios sem nenhum posto no cadastro, mas com venda registrada": """
        SELECT COUNT(*) AS municipios FROM marts.mercado_municipio WHERE n_postos_anp = 0 AND litros_otto > 0""",
}


def main() -> None:
    pd.set_option("display.width", 200)
    with conectar() as con:
        for titulo, sql in CONSULTAS.items():
            cur = con.execute(sql)
            df = pd.DataFrame(cur.fetchall(), columns=[c.name for c in cur.description])
            print(f"\n=== {titulo} ===\n{df.to_string(index=False)}")


if __name__ == "__main__":
    main()
