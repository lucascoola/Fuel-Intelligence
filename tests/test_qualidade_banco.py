"""
Testes de qualidade do banco (rodam contra o PostgreSQL real; pulam se ele não estiver acessível).
Cada teste protege uma regra que já quebrou ou poderia quebrar em silêncio.
"""
import pandas as pd
import pytest

from fuel_intel.ingestion.anp_precos import RAIZ


def um(consulta, sql):
    return consulta(sql)[0][0]


def test_municipios_ibge(consulta):
    assert um(consulta, "select count(*) from core.dim_municipio") == 5571


def test_precos_sem_orfaos(consulta):
    # as FKs já impedem, mas o teste documenta a regra
    assert um(consulta, "select count(*) from core.fato_preco f left join core.dim_posto p using (cnpj) where p.cnpj is null") == 0


def test_precos_batem_com_parquet(consulta):
    arquivos = list((RAIZ / "data" / "interim" / "precos").glob("*.parquet"))
    if not arquivos:
        pytest.skip("Parquet de preços não encontrado")
    total = sum(len(pd.read_parquet(a, columns=["cnpj"])) for a in arquivos)
    assert um(consulta, "select count(*) from core.fato_preco") == total


def test_precos_valores_validos(consulta):
    assert um(consulta, "select count(*) from core.fato_preco where valor_venda <= 0") == 0
    assert um(consulta, "select count(*) from core.fato_preco where semana > data_coleta or data_coleta - semana > 6") == 0


def test_glp_nunca_em_reais_por_litro(consulta):
    assert um(consulta, "select count(*) from core.dim_produto where grupo = 'GLP' and unidade <> 'R$/13kg'") == 0


def test_vendas_sem_chave_duplicada(consulta):
    # a chave primária garante; falha aqui = alguém afrouxou a chave
    assert um(consulta, "select count(*) from (select 1 from core.fato_venda_municipio group by ano, cod_ibge, produto having count(*) > 1) t") == 0


def test_vendas_negativas_so_glp_e_poucas(consulta):
    """
    Combustíveis líquidos nunca podem ter venda negativa. No GLP a ANP publica 43 valores negativos pequenos
    (2023-24, até -17 t; provavelmente ajustes, interpretação nossa). Mantidos como publicados e documentados.
    """
    assert um(consulta, "select count(*) from core.fato_venda_municipio where quantidade < 0 and produto not like 'GLP%'") == 0
    assert um(consulta, "select count(*) from core.fato_venda_municipio where quantidade < 0") <= 60
    assert um(consulta, "select coalesce(min(quantidade), 0) from core.fato_venda_municipio") > -50000


def test_vendas_municipio_vs_uf(consulta):
    """Soma dos municípios de cada UF deve ser da ordem das vendas da UF (gasolina C 2019); tolera 10% (buracos documentados)."""
    sql = """
        select m.uf, sum(v.quantidade) as mun, u.uf_litros
        from core.fato_venda_municipio v join core.dim_municipio m using (cod_ibge)
        join (select uf, sum(volume_m3) * 1000 as uf_litros from core.fato_venda_uf_mes
              where ano = 2019 and produto ilike 'gasolina c%' group by uf) u on u.uf = m.uf
        where v.ano = 2019 and v.produto = 'GASOLINA_C' group by m.uf, u.uf_litros"""
    linhas = consulta(sql)
    if not linhas:
        pytest.skip("Sem dados comparáveis (nome do produto na tabela de UF difere)")
    ruins = [(uf, float(m), float(u)) for uf, m, u in linhas if abs(float(m) / float(u) - 1) > 0.10]
    assert not ruins, f"UFs com diferença > 10%: {ruins}"


def test_populacao_positiva(consulta):
    assert um(consulta, "select count(*) from core.populacao where populacao <= 0") == 0


def test_icms_ad_rem_tem_fonte(consulta):
    assert um(consulta, "select count(*) from core.icms_ad_rem where fonte_url is null or tipo_dado is null") == 0
