from concurrent.futures import ThreadPoolExecutor
from io import BytesIO

import pytest

from papelada.banco import fila
from papelada.banco.conexao import conectar
from papelada.processamento.conferencia import Motivo
from papelada.processamento.extracao import ModeloIndisponivel
from papelada.processamento.leitura import ArquivoInvalido
from papelada.processamento.processamento import Resultado
from papelada.worker import worker

CAMPOS = {
    "tipo": "boleto",
    "empresa": "Empresa Exemplo",
    "mes_referencia": None,
    "data_emissao": "31/02/2026",
    "vencimento": "05/03/2026",
    "valor_bruto": None,
    "desconto": 0,
    "valor_total": 1223.11,
}


@pytest.fixture
def pasta(tmp_path):
    return tmp_path / "dados"


@pytest.fixture
def banco(pasta):
    banco = conectar(pasta)
    yield banco
    banco.close()


@pytest.fixture
def enviar(banco, pasta):
    def enviar(nome="conta.pdf"):
        return fila.enviar(banco, nome, BytesIO(b"%PDF-1.7 teste"), pasta)

    return enviar


def buscar(banco, id_):
    return dict(banco.execute("SELECT * FROM documentos WHERE id = ?", (id_,)).fetchone())


def test_dois_arquivos_com_o_mesmo_nome(banco, enviar, pasta):
    enviar(), enviar()
    assert len(list((pasta / "arquivos").iterdir())) == 2


def test_ordem_de_chegada_com_as_repeticoes_no_fim(banco, enviar):
    primeiro, segundo = enviar(), enviar()
    assert fila.pegar_proximo(banco)["id"] == primeiro
    fila.falhar(banco, primeiro, "erro")
    assert fila.pegar_proximo(banco)["id"] == segundo
    assert fila.pegar_proximo(banco)["id"] == primeiro
    assert fila.pegar_proximo(banco) is None


def test_ninguem_pega_o_mesmo_documento(enviar, pasta):
    ids = [enviar() for _ in range(40)]

    def pegar_todos(_):
        banco = conectar(pasta)
        pegos = []
        while (documento := fila.pegar_proximo(banco)) is not None:
            pegos.append(documento["id"])
        banco.close()
        return pegos

    with ThreadPoolExecutor(4) as executor:
        pegos = [id_ for lista in executor.map(pegar_todos, range(4)) for id_ in lista]
    assert sorted(pegos) == ids


def test_resultado_gravado_em_centavos_e_datas_iso(banco, enviar):
    id_ = enviar()
    fila.concluir(banco, id_, Resultado("texto", CAMPOS, [Motivo("data inválida")]))
    documento = buscar(banco, id_)
    assert documento["status"] == "revisar"
    assert (documento["valor_total"], documento["valor_bruto"], documento["desconto"]) == (122311, None, 0)
    assert (documento["vencimento"], documento["data_emissao"]) == ("2026-03-05", None)
    assert fila.ler_motivos(documento["motivos"]) == [Motivo("data inválida")]


def test_resultado_apaga_o_motivo_da_falha_anterior(banco, enviar):
    id_ = enviar()
    fila.falhar(banco, id_, "erro passageiro")
    fila.concluir(banco, id_, Resultado("texto", CAMPOS))
    assert (buscar(banco, id_)["status"], buscar(banco, id_)["motivos"]) == ("lido", "[]")


def test_worker_desiste_depois_de_tres_tentativas(banco, enviar, pasta, monkeypatch):
    monkeypatch.setattr(worker, "processar", lambda _: 1 / 0)
    id_ = enviar()
    status = []
    for _ in range(3):
        worker.processar_proximo(banco, pasta)
        status.append(buscar(banco, id_)["status"])
    assert status == ["na_fila", "na_fila", "falhou"]


def test_arquivo_invalido_falha_na_primeira(banco, enviar, pasta, monkeypatch):
    def processar(_):
        raise ArquivoInvalido

    monkeypatch.setattr(worker, "processar", processar)
    id_ = enviar()
    worker.processar_proximo(banco, pasta)
    assert (buscar(banco, id_)["status"], buscar(banco, id_)["tentativas"]) == ("falhou", 1)


@pytest.mark.parametrize("erro", [ModeloIndisponivel, KeyboardInterrupt])
def test_interrupcao_sem_culpa_do_documento_nao_gasta_tentativa(banco, enviar, pasta, monkeypatch, erro):
    def processar(_):
        raise erro

    monkeypatch.setattr(worker, "processar", processar)
    id_ = enviar()
    try:
        assert worker.processar_proximo(banco, pasta) is False
    except KeyboardInterrupt:
        assert erro is KeyboardInterrupt
    assert (buscar(banco, id_)["status"], buscar(banco, id_)["tentativas"]) == ("na_fila", 0)


def test_documento_que_derruba_o_worker_nao_volta_para_sempre(banco, enviar):
    id_ = enviar()
    status = []
    for _ in range(3):
        fila.pegar_proximo(banco)
        fila.recuperar_interrompidos(banco)
        status.append(buscar(banco, id_)["status"])
    assert status == ["na_fila", "na_fila", "falhou"]


def test_so_um_worker_por_vez(pasta):
    trava = worker.travar(pasta)
    with pytest.raises(worker.JaExisteWorker):
        worker.travar(pasta)
    trava.close()
    worker.travar(pasta).close()
