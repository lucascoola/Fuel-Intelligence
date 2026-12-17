"""
Ingestão da Série Histórica de Preços de Combustíveis da ANP.

O que este módulo faz
---------------------
1. Monta a lista de arquivos semestrais (ex.: ca-2019-01.csv, ca-2022-02.zip).
2. Baixa cada arquivo para data/raw/anp/precos/semestral/, sem alterar o conteúdo.
3. Pula arquivos que já existem (o script pode ser rodado de novo sem baixar tudo).
4. Registra cada download em um manifesto (CSV) com tamanho, hash SHA-256 e data,
   para provar de onde veio cada arquivo e detectar se a ANP republicou algo.

Fonte oficial:
https://www.gov.br/anp/pt-br/centrais-de-conteudo/dados-abertos/serie-historica-de-precos-de-combustiveis
"""

from __future__ import annotations

import csv
import hashlib
import logging
import time
from dataclasses import dataclass
from datetime import date, datetime
from pathlib import Path

import requests
import yaml

log = logging.getLogger(__name__)

# Raiz do projeto: este arquivo está em src/fuel_intel/ingestion/, então subimos 3 níveis.
RAIZ = Path(__file__).resolve().parents[3]
CONFIG = RAIZ / "config" / "sources.yaml"
MANIFESTO = RAIZ / "data" / "raw" / "manifesto_downloads.csv"

# Alguns portais recusam requisições sem User-Agent. Usamos um nome genérico e honesto.
HEADERS = {"User-Agent": "fuel-intelligence-data-pipeline/0.1 (projeto de estudo)"}

# A partir deste ano a ANP passou a publicar os arquivos semestrais compactados em .zip.
ANO_INICIO_ZIP = 2022


@dataclass
class ArquivoRemoto:
    """Um arquivo a baixar: de onde vem (url) e para onde vai (destino)."""

    url: str
    destino: Path
    periodo: str  # ex.: "2019-01" = 1º semestre de 2019


def carregar_config(chave: str) -> dict:
    """Lê uma fonte do catálogo config/sources.yaml."""
    with open(CONFIG, encoding="utf-8") as f:
        return yaml.safe_load(f)[chave]


def semestres(ano_inicio: int, ano_fim: int, hoje: date | None = None) -> list[tuple[int, int]]:
    """
    Lista (ano, semestre) do ano_inicio até o ano_fim, ignorando semestres
    que ainda não terminaram (a ANP só publica o arquivo depois).
    """
    hoje = hoje or date.today()
    resultado = []
    for ano in range(ano_inicio, ano_fim + 1):
        for sem in (1, 2):
            # O 1º semestre termina em 30/06; o 2º, em 31/12.
            fim_do_semestre = date(ano, 6, 30) if sem == 1 else date(ano, 12, 31)
            if fim_do_semestre < hoje:
                resultado.append((ano, sem))
    return resultado


# Séries semestrais: chave no sources.yaml -> (prefixo do arquivo, usa .zip a partir de 2022?)
SERIES_SEMESTRAIS = {
    "anp_precos_semestral": ("ca", True),   # combustíveis automotivos
    "anp_glp_semestral": ("glp", False),    # GLP P13 (sempre .csv)
}


def montar_lista(ano_inicio: int, ano_fim: int, chave: str = "anp_precos_semestral") -> list[ArquivoRemoto]:
    """Gera a URL e o caminho de destino de cada arquivo semestral da série 'chave'."""
    cfg = carregar_config(chave)
    prefixo, usa_zip = SERIES_SEMESTRAIS[chave]
    pasta = RAIZ / cfg["destino"]
    arquivos = []
    excecoes = cfg.get("excecoes", {})
    for ano, sem in semestres(ano_inicio, ano_fim):
        periodo = f"{ano}-{sem:02d}"
        ext = "zip" if usa_zip and ano >= ANO_INICIO_ZIP else "csv"
        nome = f"{prefixo}-{periodo}.{ext}"      # nome local: sempre padronizado
        nome_remoto = excecoes.get(periodo, nome)  # nome no portal: às vezes diferente
        arquivos.append(
            ArquivoRemoto(url=f"{cfg['url_base']}/{nome_remoto}", destino=pasta / nome, periodo=periodo)
        )
    return arquivos


def sha256(caminho: Path) -> str:
    """Hash do arquivo: a 'impressão digital' que muda se um único byte mudar."""
    h = hashlib.sha256()
    with open(caminho, "rb") as f:
        for bloco in iter(lambda: f.read(1024 * 1024), b""):
            h.update(bloco)
    return h.hexdigest()


def registrar_manifesto(arq: ArquivoRemoto, status: str, fonte: str = "anp_precos_semestral") -> None:
    """Acrescenta uma linha ao manifesto de downloads."""
    MANIFESTO.parent.mkdir(parents=True, exist_ok=True)
    novo = not MANIFESTO.exists()
    existe = arq.destino.exists()
    with open(MANIFESTO, "a", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        if novo:
            w.writerow(["fonte", "periodo", "arquivo", "url", "status", "bytes", "sha256", "registrado_em"])
        w.writerow([
            fonte,
            arq.periodo,
            arq.destino.relative_to(RAIZ).as_posix(),
            arq.url,
            status,
            arq.destino.stat().st_size if existe else "",
            sha256(arq.destino) if existe else "",
            datetime.now().isoformat(timespec="seconds"),
        ])


def baixar(arq: ArquivoRemoto, tentativas: int = 5, forcar: bool = False) -> str:
    """
    Baixa um arquivo com segurança. Retorna o status: 'baixado', 'ja_existia',
    'nao_publicado' (404) ou 'erro'.

    Detalhes que evitam dor de cabeça:
    - stream=True: o arquivo vai para o disco em blocos, sem ocupar a memória inteira.
    - grava primeiro em .part e só renomeia no fim: um download interrompido
      nunca deixa um arquivo pela metade com o nome final.
    - tenta de novo com espera crescente (2 s, 4 s, 8 s...) quando a rede falha
      ou quando o portal responde com erro temporário (5xx).
    """
    if arq.destino.exists() and not forcar:
        log.info("Já existe, pulando: %s", arq.destino.name)
        return "ja_existia"

    # Se o .zip já foi descompactado na mesma pasta (ca-2023-01.csv no lugar de ca-2023-01.zip),
    # consideramos o arquivo presente, para não baixar e duplicar o mesmo período.
    descompactado = arq.destino.with_suffix(".csv")
    if arq.destino.suffix == ".zip" and descompactado.exists() and not forcar:
        log.info("Já existe descompactado, pulando: %s", descompactado.name)
        return "ja_existia"

    arq.destino.parent.mkdir(parents=True, exist_ok=True)
    temporario = arq.destino.with_suffix(arq.destino.suffix + ".part")

    for tentativa in range(1, tentativas + 1):
        try:
            with requests.get(arq.url, headers=HEADERS, stream=True, timeout=(15, 300)) as r:
                if r.status_code == 404:
                    log.warning("Não publicado (404): %s", arq.url)
                    return "nao_publicado"
                r.raise_for_status()
                with open(temporario, "wb") as f:
                    for bloco in r.iter_content(chunk_size=1024 * 1024):
                        f.write(bloco)
            temporario.replace(arq.destino)
            log.info("Baixado: %s (%.1f MB)", arq.destino.name, arq.destino.stat().st_size / 1e6)
            return "baixado"
        except requests.RequestException as e:
            espera = 2**tentativa
            log.warning("Falha na tentativa %d/%d (%s). Nova tentativa em %d s.", tentativa, tentativas, e, espera)
            time.sleep(espera)

    temporario.unlink(missing_ok=True)
    log.error("Desisti de baixar: %s", arq.url)
    return "erro"


def executar(ano_inicio: int, ano_fim: int, forcar: bool = False) -> dict[str, int]:
    """Baixa todos os semestres do intervalo (automotivos e GLP) e devolve a contagem por status."""
    contagem: dict[str, int] = {}
    for chave in SERIES_SEMESTRAIS:
        for arq in montar_lista(ano_inicio, ano_fim, chave):
            status = baixar(arq, forcar=forcar)
            if status in ("baixado", "nao_publicado", "erro"):
                registrar_manifesto(arq, status, fonte=chave)
            contagem[status] = contagem.get(status, 0) + 1
            if status != "ja_existia":
                time.sleep(1)  # pausa de cortesia entre downloads para não sobrecarregar o portal
    return contagem
