"""Linha de comando: python -m radar <etapa>.

Etapas: baixar, silver, gold, avaliar, lista, tudo.
"""
from __future__ import annotations

import argparse
import sys
import time
from pathlib import Path

from . import avaliacao, bronze, config, gold, lista, qualidade, silver


def main(argv: list[str] | None = None) -> None:
    ap = argparse.ArgumentParser(prog="radar", description="Radar de crédito de empresas abertas (dados da CVM).")
    ap.add_argument("etapa", choices=["baixar", "silver", "gold", "avaliar", "lista", "tudo"])
    ap.add_argument("--dados", help="pasta de dados (padrão: ./dados ou $RADAR_DADOS)")
    ap.add_argument("--importar", type=Path, help="registrar no bronze zips da CVM já baixados nesta pasta, sem baixar")
    ap.add_argument("--conjuntos", nargs="+", default=["dfp", "ipe"], choices=["dfp", "ipe"])
    ap.add_argument("--anos", nargs="+", type=int, help="anos a baixar (padrão: todos os publicados)")
    a = ap.parse_args(argv)
    sys.stdout.reconfigure(encoding="utf-8")
    p = config.pastas(a.dados)
    relatorios = Path.cwd() / "relatorios"
    relatorios.mkdir(exist_ok=True)
    t0 = time.time()

    if a.etapa in ("baixar", "tudo"):
        p["bronze"].mkdir(parents=True, exist_ok=True)
        if a.importar:
            print("bronze (importando):", bronze.importar_pasta(p["bronze"], a.importar))
        else:
            for conj in a.conjuntos:
                for ano in a.anos or config.anos(conj):
                    print(f"bronze {conj} {ano}:", bronze.baixar(p["bronze"], conj, ano))
    if a.etapa in ("silver", "tudo"):
        print("silver:")
        s = silver.construir(a.dados)
        qualidade.garantir(qualidade.checar_silver(s))
    if a.etapa in ("gold", "tudo"):
        T = gold.construir(silver.ler(a.dados), a.dados)
        qualidade.garantir(qualidade.checar_gold(T))
        print(f"gold: {len(T)} empresa-anos, {int(T.y.sum())} pedidos, anos {T.D.min()}–{T.D.max()}")
    if a.etapa in ("avaliar", "tudo"):
        r = avaliacao.construir(gold.ler(a.dados), a.dados, relatorios)
        for m in r["metodos"].values():
            print(f"  {m['nome']:<20} {m['pegos']:>2} de {r['eventos_teste']} ({100 * m['recall']:.0f}%)")
    if a.etapa in ("lista", "tudo"):
        L = lista.construir(gold.ler(a.dados), a.dados, relatorios)
        print(f"lista {int(L.D.iloc[0])}: {int(L.na_lista.sum())} de {len(L)} empresas para revisar")
    print(f"pronto em {time.time() - t0:.0f} s")


if __name__ == "__main__":
    main()
