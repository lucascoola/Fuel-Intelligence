"""Testes da resolução de códigos IBGE das vendas (não precisam de banco)."""
import pandas as pd

from fuel_intel.database.carga_complementar import nomes_parecidos, resolver_codigos
from fuel_intel.processing.municipios import chave


def _dim():
    d = pd.DataFrame({"cod_ibge": ["1700350", "1702109", "5200050", "3303807", "1708254"],
                      "uf": ["TO", "TO", "GO", "RJ", "TO"],
                      "nome": ["Araguacema", "Araguaína", "Abadia de Goiás", "Paraty", "Tabocão"]})
    d["chave"] = d["nome"].map(chave)
    return d


def test_nomes_parecidos():
    assert nomes_parecidos("fortalezadotabocao", "tabocao")      # nome com complemento
    assert nomes_parecidos("parati", "paraty")                   # grafia antiga
    assert not nomes_parecidos("araguaina", "araguacema")        # cidades diferentes não se confundem


def test_resolver_codigos():
    df = pd.DataFrame({"codigo ibge": ["1702109", "1700359", "9999999", "1700350"],
                       "uf": ["TO", "TO", "SP", "TO"],
                       "municipio": ["ARAGUAINA", "ARAGUAINA", "XPTO", "ARAGUAINA"]})
    r = resolver_codigos(df, _dim())
    assert list(r["metodo"]) == ["exato", "nome_uf", "nao_resolvido", "nome_uf"]
    # código antigo de Araguaína (que hoje é de Araguacema) NÃO pode virar Araguacema:
    assert r.loc[3, "cod_oficial"] == "1702109"
