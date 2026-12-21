"""Linha de comando: python -m radar <etapa>.

Etapas do pipeline: baixar, silver, gold, avaliar, lista; `processar` roda de silver a lista
e `tudo` roda de baixar a lista.
Armazenamento durável (releases do GitHub): receber, enviar.
Modelo congelado: congelar, conferir.
"""
from __future__ import annotations

import argparse
import json
import sys
import time
from pathlib import Path

from . import armazenamento, avaliacao, bronze, config, congelado, gold, lista, qualidade, silver

ETAPAS = ["baixar", "silver", "gold", "avaliar", "lista", "processar", "tudo",
          "receber", "enviar", "congelar", "conferir"]


def _argumentos(argv: list[str] | None) -> argparse.Namespace:
    ap = argparse.ArgumentParser(prog="radar", description="Radar de crédito de empresas abertas (dados da CVM).")
    ap.add_argument("etapa", choices=ETAPAS)
    ap.add_argument("--dados", help="pasta de dados (padrão: ./dados ou $RADAR_DADOS)")
    ap.add_argument("--relatorios", type=Path, default=Path("relatorios"),
                    help="pasta dos relatórios gerados (padrão: ./relatorios)")
    ap.add_argument("--modelos", type=Path, default=Path("modelos"),
                    help="pasta dos modelos congelados (padrão: ./modelos)")
    ap.add_argument("--importar", type=Path, help="registrar no bronze zips da CVM já baixados nesta pasta, sem baixar")
    ap.add_argument("--conjuntos", nargs="+", default=["dfp", "ipe"], choices=["dfp", "ipe"])
    ap.add_argument("--anos", nargs="+", type=int, help="anos a baixar (padrão: todos os publicados)")
    ap.add_argument("--ate", help="silver como se rodasse nesta data (AAAA-MM-DD): ignora downloads posteriores")
    ap.add_argument("--ano", type=int, help="ano da decisão para congelar ou conferir (padrão: o mais recente)")
    ap.add_argument("--repo", help="repositório dono/nome dos releases de dados (padrão: $GITHUB_REPOSITORY)")
    ap.add_argument("--sem-produto", action="store_true", help="em `enviar`, envia só o bronze")
    return ap.parse_args(argv)


def main(argv: list[str] | None = None) -> None:
    args = _argumentos(argv)
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
    pastas = config.pastas(args.dados)
    etapa = args.etapa
    inicio = time.time()

    if etapa == "receber":
        armazenamento.receber_bronze(pastas["bronze"], armazenamento.remoto(armazenamento.TAG_BRONZE, args.repo))
    if etapa in ("baixar", "tudo"):
        pastas["bronze"].mkdir(parents=True, exist_ok=True)
        if args.importar:
            print("bronze (importando):", bronze.importar_pasta(pastas["bronze"], args.importar))
        else:
            for conjunto in args.conjuntos:
                for ano in args.anos or config.anos(conjunto):
                    print(f"bronze {conjunto} {ano}:", bronze.baixar(pastas["bronze"], conjunto, ano))
    if etapa in ("silver", "processar", "tudo"):
        print("silver:")
        tabelas = silver.construir(args.dados, ate=args.ate)
        qualidade.garantir(qualidade.checar_silver(tabelas))
    if etapa in ("gold", "processar", "tudo"):
        painel = gold.construir(silver.ler(args.dados), args.dados)
        qualidade.garantir(qualidade.checar_gold(painel))
        print(f"gold: {len(painel)} empresa-anos, {int(painel.y.sum())} pedidos, "
              f"anos {painel.D.min()}–{painel.D.max()}")
    if etapa in ("avaliar", "processar", "tudo"):
        args.relatorios.mkdir(parents=True, exist_ok=True)
        res = avaliacao.construir(gold.ler(args.dados), args.dados, args.relatorios)
        for m in res["metodos"].values():
            print(f"  {m['nome']:<20} {m['pegos']:>2} de {res['eventos_teste']} ({100 * m['recall']:.0f}%)")
    if etapa in ("lista", "processar", "tudo"):
        args.relatorios.mkdir(parents=True, exist_ok=True)
        tabela = lista.construir(gold.ler(args.dados), args.dados, args.relatorios)
        print(f"lista {int(tabela.D.iloc[0])}: {int(tabela.na_lista.sum())} de {len(tabela)} empresas para revisar")
    if etapa == "enviar":
        armazenamento.enviar_bronze(pastas["bronze"], armazenamento.remoto(armazenamento.TAG_BRONZE, args.repo))
        if not args.sem_produto:
            armazenamento.enviar_produto(pastas["produto"], armazenamento.remoto(armazenamento.TAG_PRODUTO, args.repo))
    if etapa == "congelar":
        reg = congelado.congelar(gold.ler(args.dados), args.modelos, args.ano,
                                 caminho_painel=pastas["gold"] / "painel.parquet")
        print(json.dumps(reg, indent=1, ensure_ascii=False))
    if etapa == "conferir":
        ano = args.ano or max(int(p.stem.split("_")[1]) for p in args.modelos.glob("registro_*.json"))
        res = congelado.conferir(gold.ler(args.dados), args.modelos, ano)
        args.relatorios.mkdir(parents=True, exist_ok=True)
        (args.relatorios / f"fora_da_amostra_{ano}.md").write_text(congelado.relatorio_md(res), encoding="utf-8")
        print(f"lista {ano}: {res['pegos']} de {res['pedidos']} pedidos estavam na lista "
              f"({'janela fechada' if res['janela_fechada'] else 'parcial'})")
    print(f"pronto em {time.time() - inicio:.0f} s")


if __name__ == "__main__":
    main()
