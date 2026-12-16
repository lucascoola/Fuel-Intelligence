"""
Coleta de postos de combustível (amenity=fuel) do OpenStreetMap via Overpass API.

Por que o OSM? O cadastro da ANP não tem latitude e longitude. O OSM tem, mas é
colaborativo: a cobertura varia por região. Por isso medimos a cobertura contra
o cadastro da ANP antes de confiar nele (script 08).

Uso responsável do servidor público (política do Overpass):
- uma consulta por UF, uma de cada vez, com pausa entre elas;
- nada de rodar em loop: os dados ficam salvos e só baixamos de novo quando necessário.

Licença: dados © OpenStreetMap contributors, ODbL. A atribuição deve aparecer
no README, no app e no painel.
"""

from __future__ import annotations

import json
import logging
import time
from datetime import date

import requests

from fuel_intel.ingestion.anp_precos import HEADERS, RAIZ, ArquivoRemoto, registrar_manifesto

log = logging.getLogger(__name__)

URL = "https://overpass-api.de/api/interpreter"
PASTA = RAIZ / "data" / "raw" / "osm"
UFS = ["AC", "AL", "AP", "AM", "BA", "CE", "DF", "ES", "GO", "MA", "MT", "MS", "MG", "PA",
       "PB", "PR", "PE", "PI", "RJ", "RN", "RS", "RO", "RR", "SC", "SP", "SE", "TO"]

# Linguagem Overpass QL:
# 1) acha a área do estado pelo código ISO (ex.: BR-SP);
# 2) pega nós, linhas e relações (nwr) marcados amenity=fuel dentro dela;
# 3) 'out center tags' devolve um ponto central e as etiquetas (nome, marca...).
CONSULTA = """
[out:json][timeout:300];
area["ISO3166-2"="BR-{uf}"]["admin_level"="4"]->.estado;
nwr["amenity"="fuel"](area.estado);
out center tags;
"""


def baixar_uf(uf: str, tentativas: int = 4, forcar: bool = False) -> str:
    destino = PASTA / f"postos_osm_{uf}.json"
    if destino.exists() and not forcar:
        log.info("Já existe, pulando: %s", destino.name)
        return "ja_existia"
    destino.parent.mkdir(parents=True, exist_ok=True)
    arq = ArquivoRemoto(url=f"{URL} (consulta amenity=fuel em BR-{uf})", destino=destino, periodo=date.today().isoformat())

    for tentativa in range(1, tentativas + 1):
        try:
            r = requests.post(URL, data={"data": CONSULTA.format(uf=uf)}, headers=HEADERS, timeout=(15, 360))
            if r.status_code in (429, 504):  # servidor ocupado: esperar mais antes de tentar de novo
                raise requests.HTTPError(f"servidor ocupado ({r.status_code})")
            r.raise_for_status()
            dados = r.json()
            n = len(dados.get("elements", []))
            if n == 0:
                raise ValueError("nenhum posto retornado (área não encontrada?)")
            destino.write_text(json.dumps(dados, ensure_ascii=False), encoding="utf-8")
            log.info("Baixado: %s (%d postos)", destino.name, n)
            registrar_manifesto(arq, "baixado", fonte="osm_postos")
            return "baixado"
        except (requests.RequestException, ValueError) as e:
            espera = 15 * tentativa
            log.warning("Falha %d/%d em %s (%s). Nova tentativa em %d s.", tentativa, tentativas, uf, e, espera)
            time.sleep(espera)

    registrar_manifesto(arq, "erro", fonte="osm_postos")
    return "erro"


def executar() -> dict[str, int]:
    contagem: dict[str, int] = {}
    for uf in UFS:
        status = baixar_uf(uf)
        contagem[status] = contagem.get(status, 0) + 1
        if status == "baixado":
            time.sleep(10)  # pausa de cortesia com o servidor público
    return contagem
