-- Etapa 2, passo 3 — Camadas do banco.
-- staging: cópia fiel das fontes (não usada nesta versão: os Parquet de data/interim já cumprem esse papel)
-- core:    tabelas limpas, integradas e com chaves (é o "coração" do banco)
-- marts:   views prontas para análise, Power BI e Streamlit
CREATE SCHEMA IF NOT EXISTS staging;
CREATE SCHEMA IF NOT EXISTS core;
CREATE SCHEMA IF NOT EXISTS marts;
