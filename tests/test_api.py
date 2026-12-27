import io

import cv2
import numpy as np
import pypdfium2
import pytest
from fastapi.testclient import TestClient

from papelada.api import app as api
from papelada.banco import fila
from papelada.banco.conexao import conectar
from papelada.processamento.conferencia import Motivo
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
    fila.concluir(banco, id_, Resultado("texto lido", CAMPOS, [Motivo("um motivo", ["valor_total"])]))
    documento = cliente.get(f"/api/documentos/{id_}").json()
    assert (documento["texto"], documento["valor_total"], documento["motivos"]) == (
        "texto lido", 122311, [{"texto": "um motivo", "campos": ["valor_total"]}],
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


def test_cada_pagina_do_pdf_vira_uma_imagem(cliente):
    arquivo = io.BytesIO()
    with pypdfium2.PdfDocument.new() as pdf:
        pdf.new_page(595, 842).close()
        pdf.new_page(842, 595).close()
        pdf.save(arquivo)
    endereco = f"/api/documentos/{enviar(cliente, conteudo=arquivo.getvalue()).json()['id']}/paginas"
    resposta = cliente.get(f"{endereco}/2")
    altura, largura = cv2.imdecode(np.frombuffer(resposta.content, np.uint8), cv2.IMREAD_COLOR).shape[:2]
    assert (resposta.headers["content-type"], largura > altura) == ("image/jpeg", True)
    assert [cliente.get(f"{endereco}/{n}").status_code for n in (0, 1, 3)] == [404, 200, 404]


def test_pdf_que_nao_abre_fica_sem_medidas_e_sem_imagem(cliente):
    id_ = enviar(cliente).json()["id"]
    assert cliente.get(f"/api/documentos/{id_}").json()["proporcao"] is None
    assert cliente.get(f"/api/documentos/{id_}/paginas/1").status_code == 404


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


def test_marcar_como_conferido_e_desfazer(cliente, banco):
    id_ = enviar(cliente).json()["id"]
    endereco = f"/api/documentos/{id_}/conferido"
    assert cliente.put(endereco).json()["status"] == "na_fila"  # ainda não foi lido

    fila.concluir(banco, id_, Resultado("texto", CAMPOS, [Motivo("empresa não aparece no texto", ["empresa"])]))
    marcado = cliente.put(endereco).json()
    assert (marcado["status"], marcado["motivos"][0]["campos"]) == ("lido", ["empresa"])
    assert ";conferido;não;" in cliente.get("/api/documentos.csv").text
    assert cliente.delete(endereco).json()["status"] == "revisar"


CORRECAO = {
    "tipo": "boleto", "empresa": "Escola", "mes_referencia": "03/2026", "data_emissao": None,
    "vencimento": "2026-03-06", "valor_bruto": None, "desconto": None, "valor_total": 21631,
}


def test_corrigir_vai_para_a_planilha_e_desfazer_devolve_o_que_o_modelo_leu(cliente, banco):
    id_ = enviar(cliente).json()["id"]
    fila.concluir(banco, id_, Resultado("texto", CAMPOS, [Motivo("valor errado", ["valor_total"])]))
    antes = cliente.get(f"/api/documentos/{id_}").json()

    cliente.put(f"/api/documentos/{id_}/campos", json={**CORRECAO, "valor_total": 1})
    corrigido = cliente.put(f"/api/documentos/{id_}/campos", json=CORRECAO).json()
    assert {campo: corrigido[campo] for campo in CORRECAO} == CORRECAO
    assert (corrigido["status"], corrigido["corrigido"]) == ("lido", True)
    planilha = cliente.get("/api/documentos.csv").text
    assert "06/03/2026;;;216,31;conferido;sim;valor errado" in planilha

    cliente.delete(f"/api/documentos/{id_}/conferido")
    assert cliente.get(f"/api/documentos/{id_}").json() == antes


def test_salvar_sem_mudar_nada_conta_como_conferido_e_nao_como_alterado(cliente, banco):
    id_ = enviar(cliente).json()["id"]
    fila.concluir(banco, id_, Resultado("texto", CAMPOS, [Motivo("um motivo")]))
    lido = cliente.get(f"/api/documentos/{id_}").json()
    iguais = {campo: lido[campo] for campo in CORRECAO}

    # Direto, e depois de mudar e voltar ao que o modelo leu.
    for campos in (iguais, CORRECAO, iguais):
        salvo = cliente.put(f"/api/documentos/{id_}/campos", json=campos).json()
        assert (salvo["status"], salvo["corrigido"]) == ("lido", campos != iguais)
    assert ";conferido;não;um motivo" in cliente.get("/api/documentos.csv").text


def test_nao_corrige_antes_de_ler(cliente):
    id_ = enviar(cliente).json()["id"]
    assert cliente.put(f"/api/documentos/{id_}/campos", json=CORRECAO).status_code == 409


@pytest.mark.parametrize("campo, valor", [
    ("tipo", "nota"), ("empresa", ""), ("vencimento", "2026-02-31"), ("mes_referencia", "13/2026"), ("valor_total", -1),
])
def test_recusa_correcao_invalida(cliente, banco, campo, valor):
    id_ = enviar(cliente).json()["id"]
    fila.concluir(banco, id_, Resultado("texto", CAMPOS))
    assert cliente.put(f"/api/documentos/{id_}/campos", json={**CORRECAO, campo: valor}).status_code == 422


def test_banco_criado_antes_da_correcao_ganha_a_coluna(cliente, banco, pasta):
    id_ = enviar(cliente).json()["id"]
    banco.execute("ALTER TABLE documentos DROP COLUMN antes_da_correcao")
    assert cliente.get(f"/api/documentos/{id_}").json()["corrigido"] is False


def test_documento_antigo_guardou_so_a_frase(cliente, banco):
    id_ = enviar(cliente).json()["id"]
    banco.execute("""UPDATE documentos SET status = 'revisar', motivos = '["empresa não aparece no texto"]'""")
    motivos = cliente.get(f"/api/documentos/{id_}").json()["motivos"]
    assert motivos == [{"texto": "empresa não aparece no texto", "campos": []}]
    assert "empresa não aparece no texto" in cliente.get("/api/documentos.csv").text


def test_desfazer_nao_marca_quem_nunca_precisou_de_revisao(cliente, banco):
    id_ = enviar(cliente).json()["id"]
    fila.concluir(banco, id_, Resultado("texto", CAMPOS))
    assert cliente.delete(f"/api/documentos/{id_}/conferido").json()["status"] == "lido"


@pytest.mark.parametrize("metodo, caminho", [("GET", ""), ("GET", "/arquivo"), ("DELETE", ""), ("PUT", "/conferido"), ("DELETE", "/conferido"), ("PUT", "/campos")])
def test_documento_que_nao_existe(cliente, metodo, caminho):
    corpo = CORRECAO if caminho == "/campos" else None
    assert cliente.request(metodo, f"/api/documentos/99{caminho}", json=corpo).status_code == 404


def test_csv_so_com_os_prontos_e_sem_formula(cliente, banco):
    id_ = enviar(cliente, "conta;1.pdf").json()["id"]
    enviar(cliente, "ainda na fila.pdf")
    fila.concluir(banco, id_, Resultado("texto", CAMPOS))
    linhas = cliente.get("/api/documentos.csv").content.decode("utf-8-sig").splitlines()
    assert linhas[1:] == ["\"conta;1.pdf\";boleto;'=PERIGO();;;05/03/2026;;;1223,11;lido;não;;"]


def test_csv_so_dos_pedidos_e_com_o_texto_de_outro(cliente, banco):
    ids = [enviar(cliente, f"{nome}.pdf").json()["id"] for nome in "abc"]
    outro = {**dict.fromkeys(CAMPOS), "tipo": "outro"}
    for id_ in ids:
        fila.concluir(banco, id_, Resultado("=aviso", outro))
    resposta = cliente.get("/api/documentos.csv", params={"id": [ids[0], ids[2], 99]})
    linhas = resposta.content.decode("utf-8-sig").splitlines()
    assert linhas[1:] == ["a.pdf;outro;;;;;;;;lido;não;;'=aviso", "c.pdf;outro;;;;;;;;lido;não;;'=aviso"]


def test_recusa_outro_endereco(cliente):
    assert cliente.get("/api/documentos", headers={"host": "site-malicioso.com"}).status_code == 400


def test_a_tela_abre_e_nao_esconde_a_api(cliente):
    assert "<title>Papelada</title>" in cliente.get("/").text
    tela = cliente.get("/tela.js")
    assert tela.status_code == 200
    assert tela.headers["cache-control"] == "no-cache"
    assert cliente.get("/tela.js", headers={"if-none-match": tela.headers["etag"]}).status_code == 304
    assert cliente.get("/api/documentos").json() == []
