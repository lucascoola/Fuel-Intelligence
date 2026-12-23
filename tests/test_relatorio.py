"""Testa o gerador do relatório com dados sintéticos (só o método; números reais saem na máquina do Lucas)."""
import numpy as np
import pandas as pd

from fuel_intel.relatorio import montar, pct, _variacao


def dados():
    sem = pd.date_range("2024-01-01", periods=60, freq="W-MON")
    nac = pd.concat([pd.DataFrame({"produto": p, "semana": sem, "preco": base + np.arange(60) * 0.01}) for p, base in
                     [("GASOLINA_C", 6.0), ("ETANOL_HIDRATADO", 4.2)]])
    nac.loc[(nac["produto"] == "GASOLINA_C") & (nac["semana"] == sem[10]), "preco"] = np.nan
    uf = pd.DataFrame({"uf": list("ABCDEF"), "produto": "GASOLINA_C", "semana": sem[-1], "n_postos": [40, 50, 60, 35, 31, 5],
                       "preco_medio": [6.1, 6.3, 6.5, 6.7, 6.9, 9.9]})
    cons = pd.DataFrame([{"ano": 2023, "mes": m, "uf": "A", "produto": "GLP", "volume_m3": 1000.0} for m in range(1, 13)] +
                        [{"ano": 2024, "mes": 1, "uf": "A", "produto": "GLP", "volume_m3": 1.0}])
    al = pd.DataFrame({"uf": "A", "ano_mes": "2024-01", "nivel": "confirmado", "motivo": "x", "alertas": [3, 4], "produto": "GASOLINA_C"})
    av = pd.DataFrame({"cod_ibge": ["1", "1", "2"]})
    prev = pd.DataFrame({"produto": "GASOLINA_C", "modelo": "ingenuo", "semana": sem[-1] + pd.Timedelta(weeks=1),
                         "horizonte": 1, "previsto": 6.6, "inferior": 6.4, "superior": 6.8}, index=[0])
    seg = pd.DataFrame({"cod_ibge": ["1", "2"], "nome_grupo": ["G1", "G2"], "populacao": [100, 200]})
    return dict(preco_nacional_semanal=nac, preco_semanal_uf=uf, consumo_uf_mensal=cons, alertas_preco_agregado=al,
                alertas_vendas_municipio=av, previsao_12_semanas=prev, segmentos_municipios=seg)


def test_relatorio_gera_texto_coerente():
    t = montar(dados(), {"preco_ultima_semana": "2025-02-24"})
    assert "Gasolina comum (C)" in t and "Paridade" in t
    assert "F (" not in t.split("mais baratas")[1].split(";")[0]      # UF com 5 postos fica de fora
    assert "Último ano completo: **2023**" in t                       # 2024 tem só 1 mês
    assert "GASOLINA_C: 7" in t or "Gasolina comum (C): 7" in t        # soma dos alertas = 7
    assert "2 municípios com ao menos um alerta" in t                  # 2 códigos distintos
    assert "G1" in t and "G2" in t


def test_variacao_ignora_nan():
    s = pd.Series([1.0, np.nan, 2.0, 3.0])
    assert _variacao(s, 2) == 200.0
    assert pct(None) == "n/d"
