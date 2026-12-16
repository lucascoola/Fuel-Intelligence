"""
Ingestão das bases complementares da ANP:

1. Preços MENSAIS dos meses que ainda não têm arquivo semestral
   (hoje: julho a novembro de 2026, porque o 2º semestre de 2026 ainda não fechou).
2. Cadastro de postos revendedores (retrato atual de todos os postos autorizados).
3. Vendas: volume por UF e mês, e volume por município e ano.

Reaproveita a função baixar() do módulo de preços: mesma segurança
(.part, novas tentativas, pular o que já existe) e o mesmo manifesto.
"""

from __future__ import annotations

import logging
import time
from datetime import date

from fuel_intel.ingestion.anp_precos import RAIZ, ArquivoRemoto, baixar, carregar_config, registrar_manifesto

log = logging.getLogger(__name__)


def meses_sem_semestral(hoje: date | None = None) -> list[tuple[int, int]]:
    """
    Meses do semestre corrente que já terminaram. São esses que só existem em arquivo mensal.
    Ex.: em 16/12/2026 -> julho a novembro de 2026.
    """
    hoje = hoje or date.today()
    primeiro_mes = 1 if hoje.month <= 6 else 7
    return [(hoje.year, m) for m in range(primeiro_mes, hoje.month)]


def lista_precos_mensais() -> list[ArquivoRemoto]:
    cfg = carregar_config("anp_precos_mensal")
    pasta = RAIZ / cfg["destino"]
    arquivos = []
    excecoes = cfg.get("excecoes", {})
    for ano, mes in meses_sem_semestral():
        for produto in cfg["arquivos_por_mes"]:
            nome = f"{mes:02d}-{produto}.csv"
            # Se o mês tem nome fora do padrão no portal, usamos o modelo de sources.yaml.
            modelo = excecoes.get(f"{ano}-{mes:02d}")
            nome_remoto = modelo.format(ano=ano, mes=f"{mes:02d}", produto=produto) if modelo else nome
            arquivos.append(ArquivoRemoto(
                url=f"{cfg['url_base']}/{ano}/{nome_remoto}",
                destino=pasta / f"{ano}-{nome}",  # o ano entra no nome local para não haver colisão entre anos
                periodo=f"{ano}-{mes:02d}",
            ))
    return arquivos


def lista_postos() -> list[ArquivoRemoto]:
    cfg = carregar_config("anp_postos")
    # O cadastro é um retrato: guardamos com a data do download para montar histórico com o tempo.
    hoje = date.today().isoformat()
    destino = RAIZ / cfg["destino"] / f"postos_{hoje}.csv"
    return [ArquivoRemoto(url=cfg["url"], destino=destino, periodo=hoje)]


def lista_vendas() -> list[ArquivoRemoto]:
    cfg = carregar_config("anp_vendas_arquivos")
    pasta = RAIZ / carregar_config("anp_vendas")["destino"]
    arquivos = [ArquivoRemoto(
        url=f"{cfg['url_base']}/{cfg['uf_mensal']}",
        destino=pasta / "uf_mensal" / cfg["uf_mensal"].split("/")[-1],
        periodo="1990-",
    )]
    for caminho in cfg["municipio_anual"]:
        arquivos.append(ArquivoRemoto(
            url=f"{cfg['url_base']}/{caminho}",
            destino=pasta / "municipio_anual" / caminho.split("/")[-1],
            periodo="1990-",
        ))
    return arquivos


def executar() -> dict[str, dict[str, int]]:
    """Baixa os três grupos e devolve a contagem de status de cada um."""
    grupos = {
        "anp_precos_mensal": lista_precos_mensais(),
        "anp_postos": lista_postos(),
        "anp_vendas": lista_vendas(),
    }
    resumo: dict[str, dict[str, int]] = {}
    for fonte, arquivos in grupos.items():
        log.info("== %s: %d arquivo(s)", fonte, len(arquivos))
        contagem: dict[str, int] = {}
        for arq in arquivos:
            status = baixar(arq)
            if status in ("baixado", "nao_publicado", "erro"):
                registrar_manifesto(arq, status, fonte=fonte)
            contagem[status] = contagem.get(status, 0) + 1
            time.sleep(1)
        resumo[fonte] = contagem
    return resumo
