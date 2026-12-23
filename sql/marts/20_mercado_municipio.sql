-- View analítica: o "retrato" de cada município — mercado (vendas), demanda (população), oferta (postos).
-- É a base do módulo de inteligência geográfica.
--
-- Anos de referência (cada fonte tem o seu último ano; os anos aparecem na própria view):
--   vendas: último ano com vendas municipais; população: último ano disponível; PIB: último ano.
-- Rótulos: n_postos_anp, populacao e vendas = Real; as razões (por 100 mil hab., por posto) = Derivado.
-- Cuidado: razões misturam anos (ex.: vendas de 2024 / postos de 2026). Servem para COMPARAR municípios,
-- não como valor absoluto.
CREATE OR REPLACE VIEW marts.mercado_municipio AS
WITH ref AS (
    SELECT (SELECT MAX(ano) FROM core.fato_venda_municipio WHERE produto = 'GASOLINA_C') AS ano_vendas,
           (SELECT MAX(ano) FROM core.populacao)                                        AS ano_pop,
           (SELECT MAX(ano) FROM core.pib_municipal)                                    AS ano_pib
),
vendas AS (
    SELECT v.cod_ibge,
           SUM(v.quantidade) FILTER (WHERE v.produto IN ('GASOLINA_C', 'ETANOL_HIDRATADO')) AS litros_otto,
           SUM(v.quantidade) FILTER (WHERE v.produto = 'DIESEL')                           AS litros_diesel
    FROM core.fato_venda_municipio v
    JOIN ref ON v.ano = ref.ano_vendas
    GROUP BY v.cod_ibge
),
postos AS (
    SELECT cod_ibge, COUNT(*) AS n_postos_anp FROM core.cadastro_posto GROUP BY cod_ibge
),
na_pesquisa AS (
    SELECT DISTINCT cod_ibge FROM core.fato_preco
)
SELECT
    m.cod_ibge, m.nome, m.uf, m.regiao,
    ref.ano_vendas, ref.ano_pop, ref.ano_pib,
    pop.populacao,
    pib.pib_mil_reais,
    COALESCE(po.n_postos_anp, 0)                                              AS n_postos_anp,
    v.litros_otto,
    v.litros_diesel,
    ROUND(v.litros_otto / NULLIF(pv.populacao, 0), 1)                         AS litros_otto_por_habitante,
    ROUND(COALESCE(po.n_postos_anp, 0) * 100000.0 / NULLIF(pop.populacao, 0), 1) AS postos_por_100mil_hab,
    ROUND(v.litros_otto / NULLIF(po.n_postos_anp, 0) / 12.0, 0)               AS litros_otto_por_posto_mes,
    (np.cod_ibge IS NOT NULL)                                                 AS tem_pesquisa_precos
FROM core.dim_municipio m
CROSS JOIN ref
LEFT JOIN core.populacao pop      ON pop.cod_ibge = m.cod_ibge AND pop.ano = ref.ano_pop
LEFT JOIN core.populacao pv       ON pv.cod_ibge  = m.cod_ibge AND pv.ano  = ref.ano_vendas
LEFT JOIN core.pib_municipal pib  ON pib.cod_ibge = m.cod_ibge AND pib.ano = ref.ano_pib
LEFT JOIN vendas v                ON v.cod_ibge   = m.cod_ibge
LEFT JOIN postos po               ON po.cod_ibge  = m.cod_ibge
LEFT JOIN na_pesquisa np          ON np.cod_ibge  = m.cod_ibge;
