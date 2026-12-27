"""O arquivo SQLite, que é ao mesmo tempo o banco e a fila."""

import os
import sqlite3
from pathlib import Path

DADOS = Path(os.environ.get("PAPELADA_DADOS", Path(__file__).parents[2] / "dados"))

# Dinheiro em centavos inteiros e datas em AAAA-MM-DD, para somar e ordenar sem surpresa.
TABELA = """
CREATE TABLE IF NOT EXISTS documentos (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    nome TEXT NOT NULL,
    arquivo TEXT NOT NULL,
    status TEXT NOT NULL DEFAULT 'na_fila'
        CHECK (status IN ('na_fila', 'processando', 'lido', 'revisar', 'falhou')),
    tentativas INTEGER NOT NULL DEFAULT 0,
    motivos TEXT NOT NULL DEFAULT '[]',
    texto TEXT,
    tipo TEXT,
    empresa TEXT,
    mes_referencia TEXT,
    data_emissao TEXT,
    vencimento TEXT,
    valor_bruto INTEGER,
    desconto INTEGER,
    valor_total INTEGER,
    enviado_em TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%SZ', 'now')),
    processado_em TEXT,
    antes_da_correcao TEXT
)
"""


def conectar(pasta: Path = DADOS) -> sqlite3.Connection:
    (pasta / "arquivos").mkdir(parents=True, exist_ok=True)
    # Cada comando é gravado na hora. O timeout é a espera quando outro processo está gravando.
    # A API usa threads: cada requisição tem a sua conexão, mas ela pode mudar de thread no caminho.
    banco = sqlite3.connect(pasta / "papelada.db", timeout=5, autocommit=True, check_same_thread=False)
    banco.row_factory = sqlite3.Row
    # WAL deixa a API ler enquanto o worker grava.
    banco.execute("PRAGMA journal_mode = WAL")
    banco.execute(TABELA)
    _atualizar_tabela(banco)
    return banco


def _atualizar_tabela(banco: sqlite3.Connection) -> None:
    """Acrescenta a coluna que os bancos criados antes da correção não têm."""
    if any(coluna["name"] == "antes_da_correcao" for coluna in banco.execute("PRAGMA table_info(documentos)")):
        return
    try:
        banco.execute("ALTER TABLE documentos ADD COLUMN antes_da_correcao TEXT")
    except sqlite3.OperationalError as erro:
        if "duplicate column" not in str(erro):  # a API e o worker podem abrir o banco ao mesmo tempo
            raise
