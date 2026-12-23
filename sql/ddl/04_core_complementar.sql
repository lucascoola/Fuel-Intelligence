-- Etapa 2, passo 4 — Demais tabelas do schema core.
-- Todas ligam ao município pelo código IBGE (dim_municipio), a chave do projeto.
-- Idempotente: apaga e recria só estas tabelas (e as views que dependem delas).

DROP TABLE IF EXISTS core.cadastro_posto CASCADE;
DROP TABLE IF EXISTS core.fato_venda_municipio CASCADE;
DROP TABLE IF EXISTS core.fato_venda_uf_mes CASCADE;
DROP TABLE IF EXISTS core.populacao CASCADE;
DROP TABLE IF EXISTS core.pib_municipal CASCADE;
DROP TABLE IF EXISTS core.serie_bcb CASCADE;
DROP TABLE IF EXISTS core.icms_ad_rem CASCADE;

-- TODOS os postos autorizados pela ANP (retrato atual, ~46 mil). É a fonte da CONTAGEM de postos.
-- Atenção: não confundir com core.dim_posto (só os postos da pesquisa de preços).
CREATE TABLE core.cadastro_posto (
    codigo_isimp     TEXT PRIMARY KEY,
    autorizacao      TEXT,
    cnpj             CHAR(14),
    razao_social     TEXT,
    cod_ibge         CHAR(7) REFERENCES core.dim_municipio (cod_ibge),
    uf               CHAR(2),
    bairro           TEXT,
    cep              CHAR(8),
    bandeira         TEXT,
    data_publicacao  DATE,
    data_vinculacao  DATE
);

-- Vendas anuais por município. Unidade: L (gasolina, etanol, diesel) ou kg (GLP).
CREATE TABLE core.fato_venda_municipio (
    ano         SMALLINT      NOT NULL,
    cod_ibge    CHAR(7)       NOT NULL REFERENCES core.dim_municipio (cod_ibge),
    produto     TEXT          NOT NULL,
    unidade     TEXT          NOT NULL,
    quantidade  NUMERIC(18,3),
    PRIMARY KEY (ano, cod_ibge, produto)
);

-- Vendas mensais por UF, em m3 (série longa, desde 1990: base da sazonalidade e da previsão).
CREATE TABLE core.fato_venda_uf_mes (
    ano         SMALLINT      NOT NULL,
    mes         SMALLINT      NOT NULL,
    uf          CHAR(2)       NOT NULL,
    produto     TEXT          NOT NULL,
    volume_m3   NUMERIC(18,3),
    PRIMARY KEY (ano, mes, uf, produto)
);

CREATE TABLE core.populacao (
    cod_ibge    CHAR(7)   NOT NULL REFERENCES core.dim_municipio (cod_ibge),
    ano         SMALLINT  NOT NULL,
    populacao   INTEGER   NOT NULL,
    PRIMARY KEY (cod_ibge, ano)
);

CREATE TABLE core.pib_municipal (
    cod_ibge        CHAR(7)   NOT NULL REFERENCES core.dim_municipio (cod_ibge),
    ano             SMALLINT  NOT NULL,
    pib_mil_reais   NUMERIC(18,0) NOT NULL,
    PRIMARY KEY (cod_ibge, ano)
);

-- Séries do Banco Central: dolar_venda_diario (R$/US$), ipca_mensal (% no mês), selic_meta (% a.a.).
CREATE TABLE core.serie_bcb (
    serie   TEXT     NOT NULL,
    data    DATE     NOT NULL,
    valor   NUMERIC  NOT NULL,
    PRIMARY KEY (serie, data)
);

-- Tabela montada à mão (data/reference/icms_ad_rem.csv), com a fonte de cada linha.
CREATE TABLE core.icms_ad_rem (
    produto          TEXT          NOT NULL,
    unidade          TEXT          NOT NULL,
    valor            NUMERIC(8,4)  NOT NULL,
    vigencia_inicio  DATE          NOT NULL,
    norma            TEXT,
    fonte_url        TEXT          NOT NULL,
    tipo_dado        TEXT          NOT NULL,
    observacao       TEXT,
    PRIMARY KEY (produto, vigencia_inicio)
);

CREATE INDEX ix_cadastro_municipio ON core.cadastro_posto (cod_ibge);
CREATE INDEX ix_venda_municipio    ON core.fato_venda_municipio (cod_ibge, produto);
