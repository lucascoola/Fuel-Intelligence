"""
Requisições HTTP para APIs (JSON), com novas tentativas e registro no manifesto.

Por que um módulo separado? IBGE e Banco Central são APIs (respondem JSON),
diferentes dos arquivos da ANP. Mas as regras de segurança são as mesmas:
tentar de novo quando a rede falha, gravar o resultado sem alterar e anotar no manifesto.
"""

from __future__ import annotations

import json
import logging
import time
from pathlib import Path

import requests

from fuel_intel.ingestion.anp_precos import HEADERS, ArquivoRemoto, registrar_manifesto

log = logging.getLogger(__name__)


def baixar_json(url: str, destino: Path, fonte: str, periodo: str,
                params: dict | None = None, tentativas: int = 4, forcar: bool = False) -> str:
    """
    Faz um GET, confere que a resposta é JSON válido e grava em 'destino' exatamente como veio.
    Retorna 'baixado', 'ja_existia', 'vazio' ou 'erro'.
    """
    if destino.exists() and not forcar:
        log.info("Já existe, pulando: %s", destino.name)
        return "ja_existia"

    destino.parent.mkdir(parents=True, exist_ok=True)
    url_completa = requests.Request("GET", url, params=params).prepare().url  # URL com os parâmetros, para o manifesto
    arq = ArquivoRemoto(url=url_completa, destino=destino, periodo=periodo)

    for tentativa in range(1, tentativas + 1):
        try:
            r = requests.get(url, params=params, headers={**HEADERS, "Accept": "application/json"}, timeout=(15, 300))
            r.raise_for_status()
            dados = r.json()  # se não for JSON válido, isto levanta erro e tentamos de novo
            if not dados:
                log.warning("Resposta vazia: %s", url_completa)
                registrar_manifesto(arq, "vazio", fonte=fonte)
                return "vazio"
            destino.write_text(json.dumps(dados, ensure_ascii=False), encoding="utf-8")
            log.info("Baixado: %s (%.1f MB)", destino.name, destino.stat().st_size / 1e6)
            registrar_manifesto(arq, "baixado", fonte=fonte)
            return "baixado"
        except (requests.RequestException, ValueError) as e:
            espera = 2**tentativa
            log.warning("Falha %d/%d em %s (%s). Nova tentativa em %d s.", tentativa, tentativas, destino.name, e, espera)
            time.sleep(espera)

    log.error("Desisti: %s", url_completa)
    registrar_manifesto(arq, "erro", fonte=fonte)
    return "erro"
