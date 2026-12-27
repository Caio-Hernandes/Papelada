import io

import pypdfium2
import pytest
from fastapi.testclient import TestClient

from papelada.api import app as api
from papelada.banco import fila
from papelada.banco.conexao import conectar
from papelada.processamento.processamento import Resultado

PDF = b"%PDF-1.7 teste"
CAMPOS = {
    "tipo": "boleto",
    "empresa": "=PERIGO()",
    "mes_referencia": None,
    "data_emissao": None,
    "vencimento": "05/03/2026",
    "valor_bruto": None,
    "desconto": None,
    "valor_total": 1223.11,
}


@pytest.fixture
def pasta(tmp_path):
    return tmp_path / "dados"


@pytest.fixture
def cliente(pasta):
    api.app.dependency_overrides[api.pasta_de_dados] = lambda: pasta
    yield TestClient(api.app, base_url="http://localhost")
    api.app.dependency_overrides.clear()


@pytest.fixture
def banco(pasta):
    banco = conectar(pasta)
    yield banco
    banco.close()


def enviar(cliente, nome="conta.pdf", conteudo=PDF):
    return cliente.post("/api/documentos", files={"arquivo": (nome, conteudo)})


def test_envio_entra_na_fila_e_aparece_na_lista(cliente):
    resposta = enviar(cliente)
    assert (resposta.status_code, resposta.json()["status"]) == (201, "na_fila")
    assert [d["nome"] for d in cliente.get("/api/documentos").json()] == ["conta.pdf"]


def test_recusa_arquivo_que_so_tem_nome_de_pdf(cliente, pasta):
    assert enviar(cliente, "virus.pdf", b"MZ programa").status_code == 415
    assert cliente.get("/api/documentos").json() == []
    assert list((pasta / "arquivos").iterdir()) == []


def test_recusa_arquivo_grande(cliente, monkeypatch):
    monkeypatch.setattr(api, "TAMANHO_MAXIMO", 5)
    assert enviar(cliente).status_code == 413


def test_detalhe_traz_o_texto_e_os_valores_em_centavos(cliente, banco):
    id_ = enviar(cliente).json()["id"]
    fila.concluir(banco, id_, Resultado("texto lido", CAMPOS, ["um motivo"]))
    documento = cliente.get(f"/api/documentos/{id_}").json()
    assert (documento["texto"], documento["valor_total"], documento["motivos"]) == (
        "texto lido", 122311, ["um motivo"],
    )
    assert "texto" not in cliente.get("/api/documentos").json()[0]


def test_abre_o_arquivo_original_no_navegador(cliente):
    id_ = enviar(cliente, "conta de água.pdf").json()["id"]
    resposta = cliente.get(f"/api/documentos/{id_}/arquivo")
    assert (resposta.content, resposta.headers["content-type"]) == (PDF, "application/pdf")
    assert resposta.headers["content-disposition"].startswith("inline")


@pytest.mark.parametrize("largura, altura, proporcao", [(595, 842, 0.7067), (612, 792, 0.7727), (842, 595, 1.4151)])
def test_detalhe_mede_o_pdf(cliente, largura, altura, proporcao):
    arquivo = io.BytesIO()
    with pypdfium2.PdfDocument.new() as pdf:
        pdf.new_page(largura, altura).close()
        pdf.new_page(595, 842).close()
        pdf.save(arquivo)
    id_ = enviar(cliente, conteudo=arquivo.getvalue()).json()["id"]
    documento = cliente.get(f"/api/documentos/{id_}").json()
    assert (documento["proporcao"], documento["paginas"]) == (proporcao, 2)


def test_pdf_que_nao_abre_fica_sem_medidas(cliente):
    id_ = enviar(cliente).json()["id"]
    assert cliente.get(f"/api/documentos/{id_}").json()["proporcao"] is None


def test_excluir_apaga_o_registro_e_o_arquivo(cliente, pasta):
    id_ = enviar(cliente).json()["id"]
    assert cliente.delete(f"/api/documentos/{id_}").status_code == 204
    assert cliente.get(f"/api/documentos/{id_}").status_code == 404
    assert list((pasta / "arquivos").iterdir()) == []


def test_nao_exclui_enquanto_o_worker_esta_lendo(cliente, banco, pasta):
    id_ = enviar(cliente).json()["id"]
    fila.pegar_proximo(banco)
    assert cliente.delete(f"/api/documentos/{id_}").status_code == 409
    assert len(list((pasta / "arquivos").iterdir())) == 1
    # A recusa não pode deixar o banco travado.
    fila.falhar(banco, id_, "erro", definitivo=True)
    assert cliente.delete(f"/api/documentos/{id_}").status_code == 204


@pytest.mark.parametrize("metodo, caminho", [("GET", ""), ("GET", "/arquivo"), ("DELETE", "")])
def test_documento_que_nao_existe(cliente, metodo, caminho):
    assert cliente.request(metodo, f"/api/documentos/99{caminho}").status_code == 404


def test_csv_so_com_os_prontos_e_sem_formula(cliente, banco):
    id_ = enviar(cliente, "conta;1.pdf").json()["id"]
    enviar(cliente, "ainda na fila.pdf")
    fila.concluir(banco, id_, Resultado("texto", CAMPOS))
    linhas = cliente.get("/api/documentos.csv").content.decode("utf-8-sig").splitlines()
    assert linhas[1:] == ["\"conta;1.pdf\";boleto;'=PERIGO();;;05/03/2026;;;1223,11;lido;;"]


def test_csv_so_dos_pedidos_e_com_o_texto_de_outro(cliente, banco):
    ids = [enviar(cliente, f"{nome}.pdf").json()["id"] for nome in "abc"]
    outro = {**dict.fromkeys(CAMPOS), "tipo": "outro"}
    for id_ in ids:
        fila.concluir(banco, id_, Resultado("=aviso", outro))
    resposta = cliente.get("/api/documentos.csv", params={"id": [ids[0], ids[2], 99]})
    linhas = resposta.content.decode("utf-8-sig").splitlines()
    assert linhas[1:] == ["a.pdf;outro;;;;;;;;lido;;'=aviso", "c.pdf;outro;;;;;;;;lido;;'=aviso"]


def test_recusa_outro_endereco(cliente):
    assert cliente.get("/api/documentos", headers={"host": "site-malicioso.com"}).status_code == 400


def test_a_tela_abre_e_nao_esconde_a_api(cliente):
    assert "<title>Papelada</title>" in cliente.get("/").text
    tela = cliente.get("/tela.js")
    assert tela.status_code == 200
    assert tela.headers["cache-control"] == "no-cache"
    assert cliente.get("/tela.js", headers={"if-none-match": tela.headers["etag"]}).status_code == 304
    assert cliente.get("/api/documentos").json() == []
