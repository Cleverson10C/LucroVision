import sqlite3
import os
import sys
import logging
from datetime import datetime, timedelta
import threading

NOME_APP = "LucroVisor"
NOME_BANCO = "comercio.db"
logger = logging.getLogger(__name__)
_parar_backup = threading.Event()


def _normalizar_categoria(categoria):
    if categoria is None:
        return ""
    categoria_limpa = " ".join(categoria.strip().split())
    return categoria_limpa.title()


def normalizar_nome_produto(nome):
    """Remove espaços extras e aplica capitalização de frase ao nome."""
    if nome is None:
        return ""
    return " ".join(str(nome).split()).capitalize()


def _obter_diretorio_dados():
    """
    Retorna um diretório persistente para armazenar dados do aplicativo.
    - Executável: usa %LOCALAPPDATA%\\LucroVisor
    - Script Python: usa o diretório do arquivo .py
    """
    if getattr(sys, "frozen", False):
        local_app_data = os.environ.get("LOCALAPPDATA")
        if local_app_data:
            diretorio = os.path.join(local_app_data, NOME_APP)
        else:
            diretorio = os.path.dirname(sys.executable)
    else:
        diretorio = os.path.dirname(os.path.abspath(__file__))

    os.makedirs(diretorio, exist_ok=True)
    logger.debug("Diretorio de dados resolvido: %s", diretorio)
    return diretorio


def _caminho_banco():
    caminho_personalizado = os.environ.get("LUCROVISOR_DB_PATH", "").strip()
    if caminho_personalizado:
        caminho_absoluto = os.path.abspath(caminho_personalizado)
        pasta_banco = os.path.dirname(caminho_absoluto)
        if pasta_banco:
            os.makedirs(pasta_banco, exist_ok=True)
        logger.info("Banco configurado por LUCROVISOR_DB_PATH: %s", caminho_absoluto)
        return caminho_absoluto
    caminho = os.path.join(_obter_diretorio_dados(), NOME_BANCO)
    logger.info("Banco configurado em caminho padrao: %s", caminho)
    return caminho

def conectar():
    """Conecta ao banco de dados SQLite da comercio"""
    caminho = _caminho_banco()
    logger.debug("Abrindo conexao SQLite em %s", caminho)
    conexao = sqlite3.connect(caminho, timeout=15)
    conexao.execute("PRAGMA busy_timeout = 15000")
    conexao.execute("PRAGMA foreign_keys = ON")
    return conexao


def _migrar_historico_vendas_legado(cursor_banco):
    """Importa cada linha do histórico antigo como uma venda legada de um item."""
    cursor_banco.execute(
        """
        SELECT v.id, v.produto_id, v.quantidade, v.data_venda,
               p.nome, p.categoria, p.preco_venda, p.preco_custo
        FROM vendas v
        LEFT JOIN produtos p ON p.id = v.produto_id
        WHERE NOT EXISTS (
            SELECT 1 FROM vendas_cabecalho h WHERE h.legado_venda_id = v.id
        )
        ORDER BY v.id
        """
    )
    registros_legados = cursor_banco.fetchall()

    for venda_legada_id, produto_id, quantidade, data_venda, nome, categoria, preco, custo in registros_legados:
        quantidade = float(quantidade or 0)
        preco = float(preco or 0)
        custo = float(custo or 0)
        subtotal = round(preco * quantidade, 2)
        cursor_banco.execute(
            """
            INSERT INTO vendas_cabecalho
                (data_venda, operador, forma_pagamento, total, status, legado_venda_id)
            VALUES (?, 'Histórico legado', 'Não informado', ?, 'concluida', ?)
            """,
            (data_venda or "", subtotal, venda_legada_id),
        )
        venda_id = cursor_banco.lastrowid
        cursor_banco.execute(
            """
            INSERT INTO itens_venda
                (venda_id, produto_id, nome_produto, categoria_produto, quantidade,
                 preco_unitario, custo_unitario, subtotal)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                venda_id,
                produto_id,
                nome or (f"Produto #{produto_id}" if produto_id else "Produto removido"),
                categoria or "",
                quantidade,
                preco,
                custo,
                subtotal,
            ),
        )
    if registros_legados:
        logger.info("Histórico de vendas legado migrado: %s linha(s)", len(registros_legados))


def _normalizar_nomes_produtos(cursor_banco):
    """Padroniza nomes sem causar colisões na restrição UNIQUE existente."""
    cursor_banco.execute("SELECT id, nome FROM produtos ORDER BY id")
    produtos = cursor_banco.fetchall()
    nomes_normalizados = [(produto_id, nome, normalizar_nome_produto(nome)) for produto_id, nome in produtos]
    ocorrencias = {}
    for _produto_id, _nome, nome_normalizado in nomes_normalizados:
        chave = nome_normalizado.casefold()
        ocorrencias[chave] = ocorrencias.get(chave, 0) + 1

    atualizados = 0
    for produto_id, nome_original, nome_normalizado in nomes_normalizados:
        if nome_original == nome_normalizado:
            continue
        if ocorrencias[nome_normalizado.casefold()] > 1:
            logger.warning(
                "Nome do produto id=%s não normalizado por colisão com outro produto: '%s'",
                produto_id,
                nome_original,
            )
            continue
        cursor_banco.execute("UPDATE produtos SET nome = ? WHERE id = ?", (nome_normalizado, produto_id))
        atualizados += 1
    if atualizados:
        logger.info("Nomes de produtos normalizados: %s", atualizados)


def criar_backup():
    """Cria snapshot consistente do banco sem copiar arquivos SQLite a quente."""
    origem = _caminho_banco()
    if not os.path.isfile(origem):
        return None
    pasta_backups = os.path.join(os.path.dirname(origem), "backups")
    os.makedirs(pasta_backups, exist_ok=True)
    nome = f"comercio-{datetime.now().strftime('%Y%m%d-%H%M%S-%f')}.sqlite3"
    destino = os.path.join(pasta_backups, nome)
    with sqlite3.connect(origem) as banco_origem, sqlite3.connect(destino) as banco_destino:
        banco_origem.backup(banco_destino)
    limite = datetime.now() - timedelta(days=30)
    for arquivo in os.listdir(pasta_backups):
        caminho = os.path.join(pasta_backups, arquivo)
        if arquivo.startswith("comercio-") and arquivo.endswith(".sqlite3"):
            try:
                data_backup = arquivo[9:-8]
                try:
                    instante = datetime.strptime(data_backup, "%Y%m%d-%H%M%S-%f")
                except ValueError:
                    instante = datetime.strptime(data_backup, "%Y%m%d-%H%M%S")
                if instante < limite:
                    os.remove(caminho)
            except (ValueError, OSError):
                logger.warning("Não foi possível verificar backup antigo %s", caminho)
    logger.info("Backup SQLite criado: %s", destino)
    return destino


def iniciar_backups_automaticos():
    """Faz backup ao iniciar e depois a cada 24 horas, mantendo 30 dias."""
    def rotina():
        while not _parar_backup.is_set():
            try:
                criar_backup()
            except Exception:
                logger.exception("Falha ao criar backup automático do banco")
            if _parar_backup.wait(24 * 60 * 60):
                break

    thread = threading.Thread(target=rotina, name="lucrovision-backup", daemon=True)
    thread.start()
    return thread

def criar_tabelas():
    """Cria todas as tabelas necessárias no banco de dados"""
    logger.info("Iniciando criacao/validacao de tabelas e migracoes")
    conexao_banco = None
    try:
        conexao_banco = conectar()
        cursor_banco = conexao_banco.cursor()

        # Tabela de controle de acesso do sistema
        cursor_banco.execute("""
        CREATE TABLE IF NOT EXISTS funcionarios (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            usuario TEXT UNIQUE,
            senha TEXT,
            perfil TEXT NOT NULL DEFAULT 'caixa'
        )""")
        colunas_funcionarios = {linha[1] for linha in cursor_banco.execute("PRAGMA table_info(funcionarios)")}
        if "perfil" not in colunas_funcionarios:
            cursor_banco.execute("ALTER TABLE funcionarios ADD COLUMN perfil TEXT NOT NULL DEFAULT 'caixa'")
        cursor_banco.execute("SELECT COUNT(*) FROM funcionarios WHERE perfil = 'admin'")
        if cursor_banco.fetchone()[0] == 0:
            cursor_banco.execute("SELECT id FROM funcionarios ORDER BY id LIMIT 1")
            primeiro_usuario = cursor_banco.fetchone()
            if primeiro_usuario:
                cursor_banco.execute("UPDATE funcionarios SET perfil = 'admin' WHERE id = ?", primeiro_usuario)

        # Tabela de produtos em estoque
        cursor_banco.execute("""
        CREATE TABLE IF NOT EXISTS produtos (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            nome TEXT UNIQUE,
            codigo_barras TEXT UNIQUE,
            categoria TEXT,
            preco_custo REAL,
            preco_venda REAL,
            quantidade REAL,
            estoque_minimo REAL,
            validade TEXT
        )""")

        # Tabela de vendas realizadas
        cursor_banco.execute("""
        CREATE TABLE IF NOT EXISTS vendas (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            produto_id INTEGER,
            quantidade REAL,
            data_venda TEXT,
            FOREIGN KEY(produto_id) REFERENCES produtos(id)
        )""")

        # Histórico estruturado: um cabeçalho por operação e linhas com preços
        # congelados no momento da venda. A tabela antiga é preservada para migração.
        cursor_banco.execute("""
        CREATE TABLE IF NOT EXISTS vendas_cabecalho (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            data_venda TEXT NOT NULL,
            operador TEXT NOT NULL,
            forma_pagamento TEXT NOT NULL,
            total REAL NOT NULL,
            status TEXT NOT NULL DEFAULT 'concluida',
            chave_idempotencia TEXT UNIQUE,
            payload_hash TEXT,
            legado_venda_id INTEGER UNIQUE,
            criado_em TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
        )""")
        colunas_venda = {linha[1] for linha in cursor_banco.execute("PRAGMA table_info(vendas_cabecalho)")}
        if "payload_hash" not in colunas_venda:
            cursor_banco.execute("ALTER TABLE vendas_cabecalho ADD COLUMN payload_hash TEXT")
        cursor_banco.execute("""
        CREATE TABLE IF NOT EXISTS itens_venda (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            venda_id INTEGER NOT NULL REFERENCES vendas_cabecalho(id),
            produto_id INTEGER,
            nome_produto TEXT NOT NULL,
            categoria_produto TEXT NOT NULL DEFAULT '',
            quantidade REAL NOT NULL,
            preco_unitario REAL NOT NULL,
            custo_unitario REAL NOT NULL,
            subtotal REAL NOT NULL
        )""")
        colunas_item_venda = {linha[1] for linha in cursor_banco.execute("PRAGMA table_info(itens_venda)")}
        if "categoria_produto" not in colunas_item_venda:
            cursor_banco.execute("ALTER TABLE itens_venda ADD COLUMN categoria_produto TEXT NOT NULL DEFAULT ''")
        cursor_banco.execute(
            "CREATE INDEX IF NOT EXISTS idx_vendas_cabecalho_data ON vendas_cabecalho(data_venda)"
        )
        cursor_banco.execute("CREATE INDEX IF NOT EXISTS idx_itens_venda_venda ON itens_venda(venda_id)")

        # Migração de dados legados:
        # registros antigos podem ter codigo_barras vazio ("").
        # Com UNIQUE, isso causa conflito em novos cadastros sem código.
        cursor_banco.execute("""
        UPDATE produtos
        SET codigo_barras = NULL
        WHERE TRIM(COALESCE(codigo_barras, '')) = ''
        """)
        logger.info("Migracao codigo_barras vazio -> NULL: %s registros", cursor_banco.rowcount)

        # Migração de categorias:
        # padroniza capitalização e remove espaços extras para evitar duplicidade visual.
        cursor_banco.execute("SELECT id, categoria FROM produtos")
        categorias_atualizadas = 0
        for produto_id, categoria in cursor_banco.fetchall():
            categoria_padronizada = _normalizar_categoria(categoria)
            if (categoria or "") != categoria_padronizada:
                cursor_banco.execute(
                    "UPDATE produtos SET categoria = ? WHERE id = ?",
                    (categoria_padronizada, produto_id),
                )
                categorias_atualizadas += 1

        _normalizar_nomes_produtos(cursor_banco)
        _migrar_historico_vendas_legado(cursor_banco)

        conexao_banco.commit()
        logger.info("Criacao de tabelas finalizada. Categorias atualizadas: %s", categorias_atualizadas)
    except Exception:
        logger.exception("Erro ao criar tabelas/migrar dados")
        raise
    finally:
        if conexao_banco is not None:
            conexao_banco.close()
