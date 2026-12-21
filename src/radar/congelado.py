"""Modelo congelado: grava a lista de um ano antes do resultado e confere depois.

O período de 2021 a 2025 já foi usado para ajustar regras, então o resultado dele é uma
estimativa otimista. A medida limpa é fora da amostra: congelar o modelo e a lista de 30/abr
de um ano, registrar num commit (e numa tag datada) e só conferir quando a janela de 12 meses
fechar.

`congelar` grava em `modelos/`:
- scorecard_{D}.json: cortes, pesos e coeficientes, o bastante para pontuar sem treinar;
- lista_{D}.csv: posição, pontos e nível de cada empresa;
- registro_{D}.json: data de geração, anos de treino, versões das bibliotecas e SHA-256
  dos dois arquivos acima e do painel gold usado.

`conferir` lê a lista congelada e o painel gold atual e conta quantos pedidos dos 12 meses
seguintes estavam na lista, sem treinar nada.
"""
from __future__ import annotations

import datetime as dt
import json
from importlib import metadata
from pathlib import Path

import pandas as pd

from . import bronze, config
from .avaliacao import preencher
from .lista import gerar
from .scorecard import Scorecard

BIBLIOTECAS = ("numpy", "pandas", "pyarrow", "scikit-learn")


def _versao(pacote: str) -> str | None:
    try:
        return metadata.version(pacote)
    except metadata.PackageNotFoundError:
        return None


def congelar(painel: pd.DataFrame, pasta: Path, D: int | None = None, caminho_painel: Path | None = None,
             agora: dt.datetime | None = None) -> dict:
    """Treina o scorecard para o ano D, grava modelo, lista e registro. Não sobrescreve um congelamento."""
    pasta = Path(pasta)
    pasta.mkdir(parents=True, exist_ok=True)
    D = int(D or painel.D.max())
    arq_modelo, arq_lista, arq_registro = (pasta / f"scorecard_{D}.json", pasta / f"lista_{D}.csv",
                                           pasta / f"registro_{D}.json")
    if arq_registro.exists():
        raise FileExistsError(f"{arq_registro} já existe: um modelo congelado não é refeito")
    treino = painel[(painel.D < D) & painel.janela_fechada]
    sc = Scorecard().fit(preencher(treino, treino)[0])
    lista, _, _ = gerar(painel, D, modelo=sc)
    sc.salvar(arq_modelo)
    cols = ["posicao", "cnpj", "nome", "pontos", "nivel", "na_lista", "no_empate", "dados_ausentes"]
    lista[cols].to_csv(arq_lista, index=False)
    registro = {
        "ano_decisao": D, "data_decisao": config.data_decisao(D),
        "gerado_em": (agora or dt.datetime.now(dt.UTC)).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "anos_treino": sorted(int(a) for a in treino.D.unique()),
        "empresas": len(lista), "na_lista": int(lista.na_lista.sum()),
        "conferir_a_partir_de": config.data_decisao(D + 1),
        "bibliotecas": {b: _versao(b) for b in BIBLIOTECAS},
        "sha256": {arq_modelo.name: bronze.sha256(arq_modelo), arq_lista.name: bronze.sha256(arq_lista)},
    }
    if caminho_painel and Path(caminho_painel).exists():
        registro["sha256"]["painel_gold"] = bronze.sha256(Path(caminho_painel))
    arq_registro.write_text(json.dumps(registro, indent=1, ensure_ascii=False), encoding="utf-8")
    return registro


def conferir(painel: pd.DataFrame, pasta: Path, D: int, hoje: dt.date | None = None) -> dict:
    """Compara a lista congelada de D com os pedidos que aconteceram depois (painel gold atual)."""
    pasta = Path(pasta)
    registro = json.loads((pasta / f"registro_{D}.json").read_text(encoding="utf-8"))
    for nome, sha in registro["sha256"].items():
        if nome != "painel_gold" and bronze.sha256(pasta / nome) != sha:
            raise ValueError(f"{nome} foi alterado depois do congelamento")
    lista = pd.read_csv(pasta / f"lista_{D}.csv", dtype={"cnpj": str})
    atual = painel[painel.D == D].set_index("cnpj")
    lista["y"] = atual.y.reindex(lista.cnpj).fillna(0).astype(int).values
    lista["data_evento"] = atual.data_evento.reindex(lista.cnpj).values
    fora = atual[(atual.y == 1) & ~atual.index.isin(lista.cnpj)]
    hoje_s = (hoje or dt.date.today()).isoformat()
    ev = lista[lista.y == 1]
    k = int(lista.na_lista.sum())
    congelado_em = registro["gerado_em"][:10]
    depois = ev[ev.data_evento.astype(str) > congelado_em]
    return {
        "ano_decisao": D, "janela_fechada": registro["conferir_a_partir_de"] <= hoje_s,
        "conferido_em": hoje_s, "empresas": len(lista), "na_lista": k,
        "pedidos": int(len(ev)), "pegos": int(ev.na_lista.sum()),
        "congelado_em": congelado_em,
        "pedidos_depois_do_congelamento": int(len(depois)), "pegos_depois_do_congelamento": int(depois.na_lista.sum()),
        "esperado_no_sorteio": round(len(ev) * k / max(len(lista), 1), 2),
        "pedidos_fora_do_universo_congelado": int(len(fora)),
        "eventos": [{"cnpj": r.cnpj, "nome": r.nome, "data_evento": r.data_evento, "posicao": int(r.posicao),
                     "na_lista": bool(r.na_lista)} for r in ev.sort_values("posicao").itertuples()],
    }


def relatorio_md(res: dict) -> str:
    estado = "janela de 12 meses fechada" if res["janela_fechada"] else "PARCIAL: a janela de 12 meses ainda não fechou"
    linhas = [f"# Resultado fora da amostra da lista de 30/04/{res['ano_decisao']}", "",
              f"Conferido em {res['conferido_em']} ({estado}). Modelo e lista congelados em "
              f"`modelos/`, sem nenhum treino depois.", "",
              f"- Pedidos de recuperação entre as {res['empresas']} empresas da lista: **{res['pedidos']}**",
              f"- Pedidos depois do congelamento ({res['congelado_em']}), que ninguém podia conhecer: "
              f"**{res['pegos_depois_do_congelamento']} de {res['pedidos_depois_do_congelamento']}** na lista",
              f"- Pedidos que estavam entre as {res['na_lista']} de risco alto: **{res['pegos']}** "
              f"(um sorteio pegaria cerca de {res['esperado_no_sorteio']})",
              "- Pedidos de empresas que não estavam no universo congelado: "
              f"{res['pedidos_fora_do_universo_congelado']}",
              "", "| Empresa | Pedido em | Posição | Na lista |", "|---|---|---|---|"]
    for e in res["eventos"]:
        linhas.append(f"| {e['nome']} | {e['data_evento']} | {e['posicao']} | {'sim' if e['na_lista'] else 'não'} |")
    return "\n".join(linhas) + "\n"
