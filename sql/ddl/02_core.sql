-- Etapa 2, passo 3 — Tabelas do schema core (modelo estrela).
-- Dimensões: quem, onde, o quê. Fatos: as medições (preços).
-- O script de carga apaga e recria tudo (DROP ... CASCADE), então ele pode ser rodado várias vezes.

DROP TABLE IF EXISTS core.fato_preco CASCADE;
DROP TABLE IF EXISTS core.dim_posto CASCADE;
DROP TABLE IF EXISTS core.dim_produto CASCADE;
DROP TABLE IF EXISTS core.dim_municipio CASCADE;

-- Municípios oficiais do IBGE. Chave: código de 7 dígitos.
CREATE TABLE core.dim_municipio (
    cod_ibge    CHAR(7)      PRIMARY KEY,
    nome        TEXT         NOT NULL,
    uf          CHAR(2)      NOT NULL,
    regiao      VARCHAR(2)   NOT NULL
);

-- Produtos padronizados. 'unidade' impede misturar R$/L com R$/13kg numa mesma média.
CREATE TABLE core.dim_produto (
    produto     TEXT         PRIMARY KEY,
    unidade     TEXT         NOT NULL,
    grupo       TEXT         NOT NULL  -- GASOLINA, ETANOL, DIESEL, GNV, GLP
);

-- Postos que aparecem na pesquisa de preços (uma linha por CNPJ).
-- Endereço e bandeira = a observação mais recente do posto.
CREATE TABLE core.dim_posto (
    cnpj           CHAR(14)  PRIMARY KEY,
    revenda        TEXT,
    cod_ibge       CHAR(7)   REFERENCES core.dim_municipio (cod_ibge),
    bairro         TEXT,
    cep            CHAR(8),
    bandeira       TEXT,
    primeira_coleta DATE,
    ultima_coleta   DATE
);

-- Fato: um preço coletado em um posto, para um produto, numa data.
CREATE TABLE core.fato_preco (
    cnpj          CHAR(14)      NOT NULL REFERENCES core.dim_posto (cnpj),
    produto       TEXT          NOT NULL REFERENCES core.dim_produto (produto),
    data_coleta   DATE          NOT NULL,
    semana        DATE          NOT NULL,
    cod_ibge      CHAR(7)       NOT NULL REFERENCES core.dim_municipio (cod_ibge),
    valor_venda   NUMERIC(8,3)  NOT NULL,
    bandeira      TEXT,
    preco_implausivel BOOLEAN   NOT NULL DEFAULT FALSE,
    arquivo_origem TEXT         NOT NULL
);
