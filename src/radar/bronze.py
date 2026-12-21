"""Camada bronze: guarda cada arquivo da CVM exatamente como veio, com data e hash.

Nunca sobrescreve. Um arquivo só é gravado de novo se o conteúdo mudou, e a versão
anterior continua guardada. Isso importa porque a CVM publica só a última versão de cada
balanço: sem o bronze, uma revisão feita depois apaga o número que era público antes.

Antes de entrar no bronze, cada zip é conferido: precisa abrir, passar no teste de
integridade e conter o CSV principal do conjunto. Uma página de erro ou um download
cortado nunca vira "a versão mais nova".
"""
from __future__ import annotations

import datetime as dt
import hashlib
import shutil
import time
import urllib.error
import urllib.request
import zipfile
from pathlib import Path

import pandas as pd

from . import config

COLUNAS = ["conjunto", "ano", "arquivo", "sha256", "bytes", "baixado_em", "origem"]
FORMATO_INSTANTE = "%Y-%m-%dT%H%M%SZ"


class ArquivoInvalido(Exception):
    """O arquivo baixado não é um zip íntegro da CVM no formato esperado."""


def sha256(caminho: Path) -> str:
    h = hashlib.sha256()
    with open(caminho, "rb") as f:
        for bloco in iter(lambda: f.read(1 << 20), b""):
            h.update(bloco)
    return h.hexdigest()


def instante(texto: str) -> dt.datetime:
    """Converte '2025-04-30T120000Z' ou '2025-04-30' em data e hora UTC.

    Uma data sem hora vale até o fim do dia: um download feito no próprio dia da decisão
    conta como disponível naquela data.
    """
    texto = str(texto)
    if len(texto) == 10:
        dia = dt.datetime.strptime(texto, "%Y-%m-%d").replace(tzinfo=dt.timezone.utc)
        return dia + dt.timedelta(days=1) - dt.timedelta(microseconds=1)
    return dt.datetime.strptime(texto, FORMATO_INSTANTE).replace(tzinfo=dt.timezone.utc)


def validar_zip(caminho: Path, conjunto: str, ano: int) -> None:
    """Levanta ArquivoInvalido se o zip estiver cortado, corrompido ou sem o CSV principal."""
    esperado = f"{conjunto}_cia_aberta_{ano}.csv"
    try:
        with zipfile.ZipFile(caminho) as zf:
            ruim = zf.testzip()
            nomes = set(zf.namelist())
    except (zipfile.BadZipFile, OSError) as e:
        raise ArquivoInvalido(f"{caminho.name}: não é um zip válido ({e})") from e
    if ruim is not None:
        raise ArquivoInvalido(f"{caminho.name}: arquivo interno corrompido ({ruim})")
    if esperado not in nomes:
        raise ArquivoInvalido(f"{caminho.name}: falta {esperado}")


def manifesto(raiz: Path) -> pd.DataFrame:
    caminho = raiz / "manifesto.csv"
    if not caminho.exists():
        return pd.DataFrame(columns=COLUNAS)
    return pd.read_csv(caminho, dtype=str).astype({"ano": int, "bytes": int})


def registrar(raiz: Path, conjunto: str, ano: int, arquivo: Path, origem: str, quando: str | None = None) -> str:
    """Guarda `arquivo` no bronze se for novo. Devolve 'novo' ou 'igual'."""
    validar_zip(arquivo, conjunto, ano)
    sha = sha256(arquivo)
    man = manifesto(raiz)
    anteriores = man[(man.conjunto == conjunto) & (man.ano == ano)].sort_values("baixado_em")
    if len(anteriores) and anteriores.iloc[-1].sha256 == sha:
        return "igual"
    quando = quando or dt.datetime.now(dt.timezone.utc).strftime(FORMATO_INSTANTE)
    destino = raiz / conjunto / str(ano) / f"{quando}_{sha[:12]}.zip"
    destino.parent.mkdir(parents=True, exist_ok=True)
    shutil.copyfile(arquivo, destino)
    linha = {"conjunto": conjunto, "ano": ano, "arquivo": destino.relative_to(raiz).as_posix(), "sha256": sha,
             "bytes": destino.stat().st_size, "baixado_em": quando, "origem": origem}
    man = pd.concat([man, pd.DataFrame([linha])], ignore_index=True)
    man = man.sort_values(["conjunto", "ano", "baixado_em"]).reset_index(drop=True)
    tmp = raiz / "manifesto.csv.tmp"
    man.to_csv(tmp, index=False)
    tmp.replace(raiz / "manifesto.csv")
    return "novo"


def baixar(raiz: Path, conjunto: str, ano: int, timeout: int = 300, tentativas: int = 3,
           espera: float = 10.0) -> str:
    """Baixa um arquivo da CVM, confere e registra. Devolve 'novo', 'igual' ou 'ausente'.

    Falhas de rede e arquivos inválidos são tentados de novo até `tentativas` vezes, com
    espera crescente. Se todas falharem, o erro sobe e o pipeline para: é melhor parar do
    que registrar um arquivo errado.
    """
    url = config.URL[conjunto].format(ano=ano)
    tmp = raiz / ".tmp" / f"{conjunto}_{ano}.zip"
    tmp.parent.mkdir(parents=True, exist_ok=True)
    req = urllib.request.Request(url, headers={"User-Agent": "radar-credito"})
    try:
        for tentativa in range(1, tentativas + 1):
            try:
                with urllib.request.urlopen(req, timeout=timeout) as resposta, open(tmp, "wb") as f:
                    shutil.copyfileobj(resposta, f)
                return registrar(raiz, conjunto, ano, tmp, origem=url)
            except urllib.error.HTTPError as e:
                if e.code == 404:
                    return "ausente"
                if tentativa == tentativas or e.code < 500:
                    raise
            except (urllib.error.URLError, TimeoutError, ConnectionError, ArquivoInvalido):
                if tentativa == tentativas:
                    raise
            time.sleep(espera * tentativa)
    finally:
        tmp.unlink(missing_ok=True)
    raise AssertionError("inalcançável")


def importar_pasta(raiz: Path, pasta: Path) -> dict[str, int]:
    """Registra zips já baixados (nome original da CVM), usando a data do arquivo como data do download."""
    contagem = {"novo": 0, "igual": 0}
    for conjunto in config.URL:
        for arq in sorted(Path(pasta).glob(f"{conjunto}_cia_aberta_*.zip")):
            ano = int(arq.stem.rsplit("_", 1)[1])
            quando = dt.datetime.fromtimestamp(arq.stat().st_mtime, dt.timezone.utc).strftime(FORMATO_INSTANTE)
            contagem[registrar(raiz, conjunto, ano, arq, origem=f"importado:{arq.name}", quando=quando)] += 1
    return contagem


def versoes(raiz: Path, conjunto: str, ate: str | None = None) -> pd.DataFrame:
    """Linhas do manifesto de um conjunto, só as baixadas até `ate` (data ou instante), em ordem."""
    man = manifesto(raiz)
    man = man[man.conjunto == conjunto].copy()
    man["instante"] = man.baixado_em.map(instante)
    if ate:
        man = man[man.instante <= instante(ate)]
    return man.sort_values(["ano", "instante"])


def mais_recentes(raiz: Path, conjunto: str, ate: str | None = None) -> list[tuple[int, Path, str]]:
    """Para cada ano, o arquivo mais recente (ou o mais recente baixado até a data `ate`)."""
    ultimos = versoes(raiz, conjunto, ate).groupby("ano").tail(1)
    return [(int(r.ano), raiz / r.arquivo, r.sha256) for r in ultimos.itertuples()]


def na_data(raiz: Path, conjunto: str, ano: int, data: str) -> tuple[Path, str, str] | None:
    """O arquivo de `ano` que era o mais recente baixado até `data` (arquivo, sha256, baixado_em)."""
    v = versoes(raiz, conjunto, data)
    v = v[v.ano == ano]
    if v.empty:
        return None
    r = v.iloc[-1]
    return raiz / r.arquivo, r.sha256, r.baixado_em
