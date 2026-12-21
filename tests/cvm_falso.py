"""Zips falsos no formato dos arquivos da CVM (DFP e IPE), pequenos, para testes sem rede."""
from __future__ import annotations

import io
import zipfile
from dataclasses import dataclass, field
from pathlib import Path

import numpy as np

DEMONSTRACAO = {"1": "BPA", "2": "BPP", "3": "DRE"}
DESCRICAO = {"1.01": "Ativo Circulante", "3.01": "Receita de Venda de Bens e/ou Serviços",
             "3.06.02": "Despesas Financeiras"}
SAUDAVEL = {"1": 1000, "1.01": 500, "1.01.01": 200, "2.01": 200, "2.01.04": 50, "2.02.01": 100,
            "2.03": 600, "2.03.04": 100, "3.01": 800, "3.05": 150, "3.06.02": -30, "3.11": 90}
RUIM = {"1": 1000, "1.01": 150, "1.01.01": 5, "2.01": 600, "2.01.04": 400, "2.02.01": 300,
        "2.03": -200, "2.03.04": 0, "3.01": 400, "3.05": -50, "3.06.02": -120, "3.11": -180}
PARECER_LIMPO = ("Sem Ressalva", "Opinião sem ressalva sobre as demonstrações.")
PARECER_ALERTA = ("Com Ressalva", "Há incerteza relevante relacionada com a continuidade operacional da companhia.")


@dataclass
class Empresa:
    cnpj: str
    nome: str
    contas: dict[str, float]
    entregas: list[tuple[int, str]] = field(default_factory=lambda: [(1, "")])   # (versão, data); "" = março
    parecer: tuple[str, str] = PARECER_LIMPO
    so_individual: bool = False
    dre_trimestral: dict[str, float] | None = None   # linha duplicada da DRE com período de 3 meses


def _csv(cabecalho: list[str], linhas: list[list]) -> bytes:
    texto = ";".join(cabecalho) + "\n" + "".join(";".join(str(v) for v in linha) + "\n" for linha in linhas)
    return texto.encode("latin1")


def zip_dfp(destino: Path, ano: int, empresas: list[Empresa]) -> Path:
    fim, padrao = f"{ano}-12-31", f"{ano + 1}-03-20"
    arquivos = {}
    idx = [[e.cnpj, fim, v, e.nome, "123", data or padrao] for e in empresas for v, data in e.entregas]
    arquivos[f"dfp_cia_aberta_{ano}.csv"] = _csv(
        ["CNPJ_CIA", "DT_REFER", "VERSAO", "DENOM_CIA", "CD_CVM", "DT_RECEB"], idx)
    for dem in ("BPA", "BPP", "DRE"):
        cab = ["CNPJ_CIA", "DT_REFER", "VERSAO", "DENOM_CIA", "CD_CVM", "GRUPO_DFP", "MOEDA", "ESCALA_MOEDA",
               "ORDEM_EXERC"] + (["DT_INI_EXERC"] if dem == "DRE" else []) + [
               "DT_FIM_EXERC", "CD_CONTA", "DS_CONTA", "VL_CONTA", "ST_CONTA_FIXA"]
        for tipo in ("con", "ind"):
            linhas = []
            for e in empresas:
                if (tipo == "con") == e.so_individual:
                    continue
                versao = e.entregas[-1][0]
                grupos = [(f"{ano}-01-01", e.contas)]
                if dem == "DRE" and e.dre_trimestral:
                    grupos.insert(0, (f"{ano}-10-01", e.dre_trimestral))
                for inicio, contas in grupos:
                    for cd, valor in contas.items():
                        if DEMONSTRACAO[cd[0]] != dem:
                            continue
                        meio = [inicio] if dem == "DRE" else []
                        linhas.append([e.cnpj, fim, versao, e.nome, "123", "DF", "REAL", "MIL", "ÚLTIMO", *meio,
                                       fim, cd, DESCRICAO.get(cd, "Conta"), valor, "S"])
                for cd in e.contas:   # a coluna do exercício anterior, que deve ser ignorada
                    if DEMONSTRACAO[cd[0]] == dem:
                        meio = [f"{ano - 1}-01-01"] if dem == "DRE" else []
                        linhas.append([e.cnpj, fim, versao, e.nome, "123", "DF", "REAL", "MIL",
                                       "PENÚLTIMO", *meio, f"{ano - 1}-12-31", cd, "Conta", 1, "S"])
            arquivos[f"dfp_cia_aberta_{dem}_{tipo}_{ano}.csv"] = _csv(cab, linhas)
    arquivos[f"dfp_cia_aberta_parecer_{ano}.csv"] = _csv(
        ["CNPJ_CIA", "DT_REFER", "VERSAO", "TP_RELAT_AUD", "TP_PARECER_DECL", "TXT_PARECER_DECL"],
        [[e.cnpj, fim, e.entregas[-1][0], e.parecer[0], "Relatório do Auditor Independente", e.parecer[1]]
         for e in empresas])
    return _gravar(destino, arquivos)


def zip_ipe(destino: Path, ano: int, comunicados: list[tuple[str, str, str, str, str]]) -> Path:
    """comunicados: (cnpj, nome, categoria, assunto, data_entrega)."""
    linhas = [[c, n, "123", d, cat, "", "", a, d, "1", ""] for c, n, cat, a, d in comunicados]
    cab = ["CNPJ_Companhia", "Nome_Companhia", "Codigo_CVM", "Data_Referencia", "Categoria", "Tipo", "Especie",
           "Assunto", "Data_Entrega", "Versao", "Link_Download"]
    return _gravar(destino, {f"ipe_cia_aberta_{ano}.csv": _csv(cab, linhas)})


def _gravar(destino: Path, arquivos: dict[str, bytes]) -> Path:
    destino.parent.mkdir(parents=True, exist_ok=True)
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as zf:
        for nome, conteudo in arquivos.items():
            zf.writestr(nome, conteudo)
    destino.write_bytes(buf.getvalue())
    return destino


def historico(pasta: Path, anos: range, n_empresas: int = 60, semente: int = 0) -> Path:
    """Vários anos de DFP e IPE em que as empresas de balanço ruim pedem recuperação mais vezes.

    Cada ano de referência A gera dfp_cia_aberta_A.zip; os pedidos saem no IPE do ano A+1,
    entre junho e dezembro, depois da decisão de 30/abr. Uma empresa pede no máximo uma vez.
    """
    rng = np.random.default_rng(semente)
    ja_pediu: set[str] = set()
    ipe: dict[int, list] = {a: [] for a in range(anos.start, anos.stop + 1)}
    for ano in anos:
        empresas = []
        for i in range(n_empresas):
            cnpj = f"{i:02d}.000.000/0001-00"
            ruim = (i % 5 == 0) or (i % 7 == 0 and ano % 2 == 0)
            base = RUIM if ruim else SAUDAVEL
            contas = {k: v * float(rng.uniform(0.8, 1.2)) for k, v in base.items()}
            contas["1"] = base["1"] * float(rng.uniform(0.5, 3))
            parecer = PARECER_ALERTA if ruim and rng.random() < 0.5 else PARECER_LIMPO
            empresas.append(Empresa(cnpj, f"Empresa {i:02d} S.A.", contas, parecer=parecer))
            if cnpj not in ja_pediu and rng.random() < (0.25 if ruim else 0.01):
                ja_pediu.add(cnpj)
                mes = int(rng.integers(6, 13))
                ipe[ano + 1].append((cnpj, f"Empresa {i:02d} S.A.", "Recuperação Judicial ou Extrajudicial",
                                     "Pedido de recuperação judicial", f"{ano + 1}-{mes:02d}-15"))
        zip_dfp(pasta / f"dfp_cia_aberta_{ano}.zip", ano, empresas)
    for ano, comunicados in ipe.items():
        comunicados.append(("99.000.000/0001-00", "Outra S.A.", "Fato Relevante", "Resultado", f"{ano}-02-01"))
        zip_ipe(pasta / f"ipe_cia_aberta_{ano}.zip", ano, comunicados)
    return pasta
