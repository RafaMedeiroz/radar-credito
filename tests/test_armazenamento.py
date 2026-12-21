"""Armazenamento durável, com um release do GitHub falso em memória (sem rede)."""
import shutil

import pytest
from cvm_falso import zip_ipe

from radar import armazenamento as arm
from radar import bronze


class ReleaseFalso(arm.ReleaseGitHub):
    def __init__(self):
        super().__init__("dono/repo", "dados-bronze")
        self.arquivos: dict[str, bytes] = {}

    def ativos(self):
        return {n: {"name": n, "id": i} for i, n in enumerate(self.arquivos)}

    def baixar(self, ativo, destino):
        destino.parent.mkdir(parents=True, exist_ok=True)
        destino.write_bytes(self.arquivos[ativo["name"]])

    def enviar(self, origem, nome, substituir=False):
        if nome in self.arquivos and not substituir:
            raise arm.ErroArmazenamento("já existe")
        self.arquivos[nome] = origem.read_bytes()


def _bronze(tmp_path, nome, versoes):
    raiz = tmp_path / nome
    raiz.mkdir()
    for i, quando in enumerate(versoes):
        z = zip_ipe(tmp_path / f"{nome}{i}.zip", 2024, [("A", "Alfa", "Fato Relevante", f"v{i}", "2024-05-01")])
        bronze.registrar(raiz, "ipe", 2024, z, "t", quando=quando)
    return raiz


def test_nomes_dos_ativos():
    rel = "dfp/2023/2024-04-01T000000Z_abc.zip"
    assert arm.nome_ativo(rel) == "dfp__2023__2024-04-01T000000Z_abc.zip"
    assert arm.caminho_relativo(arm.nome_ativo(rel)) == rel


def test_ida_e_volta(tmp_path):
    remoto = ReleaseFalso()
    origem = _bronze(tmp_path, "maquina1", ["2024-05-01T000000Z", "2024-06-01T000000Z"])
    assert arm.enviar_bronze(origem, remoto, log=lambda *_: None) == 2
    assert arm.enviar_bronze(origem, remoto, log=lambda *_: None) == 0       # nada novo

    destino = tmp_path / "maquina2"
    assert arm.receber_bronze(destino, remoto, log=lambda *_: None) == 2
    assert bronze.manifesto(destino).equals(bronze.manifesto(origem))
    for a in bronze.manifesto(origem).arquivo:
        assert (destino / a).read_bytes() == (origem / a).read_bytes()


def test_receber_une_com_o_que_ja_existe_localmente(tmp_path):
    remoto = ReleaseFalso()
    arm.enviar_bronze(_bronze(tmp_path, "antigo", ["2024-05-01T000000Z"]), remoto, log=lambda *_: None)
    local = _bronze(tmp_path, "local", ["2024-07-01T000000Z"])     # ex.: o cache antigo do Actions
    arm.receber_bronze(local, remoto, log=lambda *_: None)
    assert len(bronze.manifesto(local)) == 2
    assert arm.enviar_bronze(local, remoto, log=lambda *_: None) == 1


def test_recusa_manifesto_que_perdeu_versoes(tmp_path):
    remoto = ReleaseFalso()
    arm.enviar_bronze(_bronze(tmp_path, "a", ["2024-05-01T000000Z", "2024-06-01T000000Z"]), remoto,
                      log=lambda *_: None)
    menor = _bronze(tmp_path, "b", ["2024-07-01T000000Z"])
    with pytest.raises(arm.ErroArmazenamento, match="perdeu"):
        arm.enviar_bronze(menor, remoto, log=lambda *_: None)


def test_recusa_arquivo_com_hash_errado(tmp_path):
    remoto = ReleaseFalso()
    origem = _bronze(tmp_path, "a", ["2024-05-01T000000Z"])
    arm.enviar_bronze(origem, remoto, log=lambda *_: None)
    nome = next(n for n in remoto.arquivos if n.endswith(".zip"))
    remoto.arquivos[nome] = b"outra coisa"
    with pytest.raises(arm.ErroArmazenamento, match="SHA-256"):
        arm.receber_bronze(tmp_path / "c", remoto, log=lambda *_: None)


def test_produto(tmp_path):
    remoto = ReleaseFalso()
    prod = tmp_path / "produto"
    prod.mkdir()
    for nome in ("lista_2026.parquet", "tabela_pontos_2026.csv", "historico.parquet", "avaliacao.json", "x.tmp"):
        (prod / nome).write_text(nome)
    assert arm.enviar_produto(prod, remoto, log=lambda *_: None) == 4
    assert arm.enviar_produto(prod, remoto, log=lambda *_: None) == 4     # substitui sem erro
    shutil.rmtree(prod)
    assert arm.receber_produto(prod, remoto) == 4
    assert (prod / "avaliacao.json").read_text() == "avaliacao.json"


def test_remoto_exige_repositorio(monkeypatch):
    monkeypatch.delenv("RADAR_REPO", raising=False)
    monkeypatch.delenv("GITHUB_REPOSITORY", raising=False)
    with pytest.raises(arm.ErroArmazenamento):
        arm.remoto("dados-bronze")
    monkeypatch.setenv("GITHUB_REPOSITORY", "dono/repo")
    assert arm.remoto("dados-bronze").repo == "dono/repo"
