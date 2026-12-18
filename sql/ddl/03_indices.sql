-- Índices criados DEPOIS da carga: inserir milhões de linhas sem índice e indexar no fim é bem mais rápido.
-- Cada índice atende a um padrão de consulta das próximas etapas.
CREATE INDEX IF NOT EXISTS ix_preco_produto_semana ON core.fato_preco (produto, semana);   -- séries temporais
CREATE INDEX IF NOT EXISTS ix_preco_municipio      ON core.fato_preco (cod_ibge, produto);  -- comparação regional
CREATE INDEX IF NOT EXISTS ix_preco_posto_data     ON core.fato_preco (cnpj, data_coleta); -- histórico de um posto (anomalias)
ANALYZE core.fato_preco;
