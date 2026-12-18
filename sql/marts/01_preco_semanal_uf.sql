-- Primeira view analítica: preço semanal por UF e produto.
-- Mostra também QUANTOS postos entram em cada média (regra do projeto: média sem amostra não vale).
CREATE OR REPLACE VIEW marts.preco_semanal_uf AS
SELECT
    m.uf,
    m.regiao,
    p.produto,
    pr.unidade,
    p.semana,
    COUNT(DISTINCT p.cnpj)                                   AS n_postos,
    ROUND(AVG(p.valor_venda), 3)                             AS preco_medio,
    ROUND(PERCENTILE_CONT(0.5) WITHIN GROUP (ORDER BY p.valor_venda)::numeric, 3) AS preco_mediano,
    ROUND(MIN(p.valor_venda), 3)                             AS preco_min,
    ROUND(MAX(p.valor_venda), 3)                             AS preco_max
FROM core.fato_preco p
JOIN core.dim_municipio m USING (cod_ibge)
JOIN core.dim_produto  pr USING (produto)
WHERE NOT p.preco_implausivel
GROUP BY m.uf, m.regiao, p.produto, pr.unidade, p.semana;
