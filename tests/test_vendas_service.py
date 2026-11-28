import sqlite3
from datetime import datetime
from typing import Any, cast

import pytest

import database
import api_server
import relatorios_data
from database import normalizar_nome_produto
from vendas_service import (
    ChaveIdempotenciaEmConflito,
    EstoqueInsuficiente,
    PrecoAlterado,
    contar_vendas,
    detalhes_venda,
    listar_vendas,
    registrar_venda,
)


def preparar_banco(tmp_path, monkeypatch, quantidade=10):
    caminho = tmp_path / "lucrovision-teste.db"
    monkeypatch.setenv("LUCROVISOR_DB_PATH", str(caminho))
    database.criar_tabelas()
    conexao = sqlite3.connect(caminho)
    conexao.execute(
        """
        INSERT INTO produtos
            (nome, categoria, preco_custo, preco_venda, quantidade, estoque_minimo, validade)
        VALUES ('Café', 'Mercearia', 1.25, 2.50, ?, 1, '2027-12')
        """,
        (quantidade,),
    )
    conexao.commit()
    conexao.close()
    return caminho


def test_normalizar_nome_produto_aplica_capitalize():
    assert normalizar_nome_produto("  coca-cola  ") == "Coca-cola"
    assert normalizar_nome_produto("REFRIGERANTE   COLA") == "Refrigerante cola"


def test_venda_grava_operador_pagamento_precos_e_atualiza_estoque(tmp_path, monkeypatch):
    caminho = preparar_banco(tmp_path, monkeypatch)

    resultado = registrar_venda(
        [{"id": 1, "quantidade": 2}, {"id": 1, "quantidade": 1}],
        operador="caixa01",
        forma_pagamento="Pix",
        chave_idempotencia="venda-unica",
    )

    assert resultado["total"] == 7.5
    assert resultado["repetida"] is False
    detalhe = detalhes_venda(resultado["id"])
    assert detalhe is not None
    detalhe = cast(dict[str, Any], detalhe)
    assert detalhe["operador"] == "caixa01"
    assert detalhe["forma_pagamento"] == "Pix"
    assert [item["preco_unitario"] for item in detalhe["itens"]] == [2.5, 2.5]

    conexao = sqlite3.connect(caminho)
    assert conexao.execute("SELECT quantidade FROM produtos WHERE id = 1").fetchone()[0] == 7
    conexao.execute(
        "UPDATE produtos SET preco_venda = 9, preco_custo = 7, categoria = 'Bebidas' WHERE id = 1"
    )
    conexao.commit()
    conexao.close()

    detalhe_apos_alterar_produto = detalhes_venda(resultado["id"])
    assert detalhe_apos_alterar_produto is not None
    detalhe_apos_alterar_produto = cast(dict[str, Any], detalhe_apos_alterar_produto)
    assert detalhe_apos_alterar_produto["itens"][0]["preco_unitario"] == 2.5
    assert detalhe_apos_alterar_produto["itens"][0]["custo_unitario"] == 1.25

    monkeypatch.setattr(relatorios_data, "api_habilitada", lambda: False)
    relatorio = relatorios_data.obter_dados_relatorios()
    mes_atual = datetime.now().strftime("%Y-%m")
    assert (mes_atual, "Café", 3.75) in relatorio["mensais_produtos"]
    ano_atual = datetime.now().strftime("%Y")
    assert (ano_atual, "Mercearia", 3.75) in relatorio["anuais_categorias"]


def test_venda_insuficiente_em_linhas_repetidas_nao_altera_nada(tmp_path, monkeypatch):
    caminho = preparar_banco(tmp_path, monkeypatch, quantidade=5)

    with pytest.raises(EstoqueInsuficiente):
        registrar_venda(
            [{"id": 1, "quantidade": 3}, {"id": 1, "quantidade": 3}],
            operador="caixa01",
            forma_pagamento="Dinheiro",
            chave_idempotencia="estoque-insuficiente",
        )

    conexao = sqlite3.connect(caminho)
    assert conexao.execute("SELECT quantidade FROM produtos WHERE id = 1").fetchone()[0] == 5
    assert conexao.execute("SELECT COUNT(*) FROM vendas_cabecalho").fetchone()[0] == 0
    assert conexao.execute("SELECT COUNT(*) FROM itens_venda").fetchone()[0] == 0
    conexao.close()


def test_erro_no_meio_da_baixa_reverte_toda_a_venda(tmp_path, monkeypatch):
    caminho = preparar_banco(tmp_path, monkeypatch)
    conexao = sqlite3.connect(caminho)
    conexao.execute(
        """
        INSERT INTO produtos
            (nome, categoria, preco_custo, preco_venda, quantidade, estoque_minimo, validade)
        VALUES ('Chá', 'Mercearia', 2, 4, 5, 1, '2027-12')
        """
    )
    conexao.execute(
        """
        CREATE TRIGGER falhar_baixa_segundo_produto
        BEFORE UPDATE OF quantidade ON produtos
        WHEN OLD.id = 2
        BEGIN
            SELECT RAISE(ABORT, 'falha simulada na baixa');
        END
        """
    )
    conexao.commit()
    conexao.close()

    with pytest.raises(sqlite3.IntegrityError):
        registrar_venda(
            [{"id": 1, "quantidade": 1}, {"id": 2, "quantidade": 1}],
            "caixa01",
            "Pix",
            "falha-no-meio",
        )

    conexao = sqlite3.connect(caminho)
    assert conexao.execute("SELECT quantidade FROM produtos WHERE id = 1").fetchone()[0] == 10
    assert conexao.execute("SELECT quantidade FROM produtos WHERE id = 2").fetchone()[0] == 5
    assert conexao.execute("SELECT COUNT(*) FROM vendas_cabecalho").fetchone()[0] == 0
    assert conexao.execute("SELECT COUNT(*) FROM itens_venda").fetchone()[0] == 0
    conexao.close()


def test_repetir_chave_idempotente_nao_duplica_venda_ou_baixa(tmp_path, monkeypatch):
    caminho = preparar_banco(tmp_path, monkeypatch)
    itens = [{"id": 1, "quantidade": 2}]
    primeira = registrar_venda(itens, "caixa01", "Dinheiro", "chave-retry")
    repetida = registrar_venda(itens, "caixa01", "Dinheiro", "chave-retry")

    assert repetida["id"] == primeira["id"]
    assert repetida["repetida"] is True
    with pytest.raises(ChaveIdempotenciaEmConflito):
        registrar_venda([{"id": 1, "quantidade": 1}], "caixa01", "Dinheiro", "chave-retry")

    conexao = sqlite3.connect(caminho)
    assert conexao.execute("SELECT quantidade FROM produtos WHERE id = 1").fetchone()[0] == 8
    assert conexao.execute("SELECT COUNT(*) FROM vendas_cabecalho").fetchone()[0] == 1
    conexao.close()


def test_venda_rejeita_preco_que_mudou_desde_a_selecao(tmp_path, monkeypatch):
    caminho = preparar_banco(tmp_path, monkeypatch)
    conexao = sqlite3.connect(caminho)
    conexao.execute("UPDATE produtos SET preco_venda = 3.00 WHERE id = 1")
    conexao.commit()
    conexao.close()

    with pytest.raises(PrecoAlterado):
        registrar_venda(
            [{"id": 1, "quantidade": 1, "preco_esperado": 2.50}],
            "caixa01",
            "Dinheiro",
            "preco-desatualizado",
        )

    conexao = sqlite3.connect(caminho)
    assert conexao.execute("SELECT quantidade FROM produtos WHERE id = 1").fetchone()[0] == 10
    assert conexao.execute("SELECT COUNT(*) FROM vendas_cabecalho").fetchone()[0] == 0
    conexao.close()


def test_migracao_importa_historico_legado_uma_unica_vez(tmp_path, monkeypatch):
    caminho = preparar_banco(tmp_path, monkeypatch)
    conexao = sqlite3.connect(caminho)
    conexao.execute(
        "INSERT INTO vendas (produto_id, quantidade, data_venda) VALUES (1, 2, '2024-05-12')"
    )
    conexao.commit()
    conexao.close()

    database.criar_tabelas()
    database.criar_tabelas()

    vendas = listar_vendas()
    assert len(vendas) == 1
    assert vendas[0]["operador"] == "Histórico legado"
    assert vendas[0]["total"] == 5
    detalhe = detalhes_venda(vendas[0]["id"])
    assert detalhe is not None
    detalhe = cast(dict[str, Any], detalhe)
    assert detalhe["data_venda"] == "2024-05-12"
    assert detalhe["itens"][0]["produto"] == "Café"
    assert detalhe["itens"][0]["preco_unitario"] == 2.5


def test_migracao_normaliza_nomes_existentes_sem_colisao(tmp_path, monkeypatch):
    caminho = preparar_banco(tmp_path, monkeypatch)
    conexao = sqlite3.connect(caminho)
    conexao.execute("UPDATE produtos SET nome = 'coca-cola' WHERE id = 1")
    conexao.commit()
    conexao.close()

    database.criar_tabelas()

    conexao = sqlite3.connect(caminho)
    nome = conexao.execute("SELECT nome FROM produtos WHERE id = 1").fetchone()[0]
    conexao.close()
    assert nome == "Coca-cola"


def test_migracao_preserva_nomes_que_colidiriam_apos_capitalize(tmp_path, monkeypatch):
    caminho = preparar_banco(tmp_path, monkeypatch)
    conexao = sqlite3.connect(caminho)
    conexao.execute("UPDATE produtos SET nome = 'coca-cola' WHERE id = 1")
    conexao.execute(
        """
        INSERT INTO produtos
            (nome, categoria, preco_custo, preco_venda, quantidade, estoque_minimo, validade)
        VALUES ('COCA-COLA', 'Bebidas', 1, 2, 5, 1, '2027-12')
        """
    )
    conexao.commit()
    conexao.close()

    database.criar_tabelas()

    conexao = sqlite3.connect(caminho)
    nomes = [row[0] for row in conexao.execute("SELECT nome FROM produtos ORDER BY id")]
    conexao.close()
    assert nomes == ["coca-cola", "COCA-COLA"]


def test_api_padroniza_nome_de_produto(tmp_path, monkeypatch):
    caminho = preparar_banco(tmp_path, monkeypatch)
    payload = api_server.ProdutoIn(
        nome="  coca-cola  ",
        categoria=" bebidas ",
        codigo_barras=None,
        preco_custo=1.5,
        preco_venda=2.5,
        quantidade=4,
        estoque_minimo=1,
        validade="",
    )

    resposta = api_server.produto_salvar(payload, {"perfil": "admin"})

    assert resposta["resultado"] == "criado"
    conexao = sqlite3.connect(caminho)
    produto = conexao.execute("SELECT nome, categoria FROM produtos WHERE id = 2").fetchone()
    conexao.close()
    assert produto == ("Coca-cola", "Bebidas")


def test_api_registra_operador_autenticado_e_usa_mesmo_servico(tmp_path, monkeypatch):
    preparar_banco(tmp_path, monkeypatch)
    payload = api_server.VendaIn(
        itens=[api_server.VendaItemIn(id=1, quantidade=2)],
        forma_pagamento="Cartão de débito",
        chave_idempotencia="api-venda-01",
    )

    resposta = api_server.vendas_registrar(payload, {"usuario": "caixa-api", "perfil": "caixa"})

    assert resposta["total"] == 5
    venda = detalhes_venda(resposta["id"])
    assert venda is not None
    assert venda["operador"] == "caixa-api"
    assert venda["forma_pagamento"] == "Cartão de débito"
    historico = api_server.vendas_historico(limite=10, deslocamento=0, _usuario={"perfil": "admin"})
    assert historico["total"] == 1
    assert historico["vendas"][0]["id"] == resposta["id"]


def test_historico_pagina_sem_pular_registros(tmp_path, monkeypatch):
    preparar_banco(tmp_path, monkeypatch)
    for indice in range(3):
        registrar_venda(
            [{"id": 1, "quantidade": 1}],
            "caixa01",
            "Pix",
            f"pagina-{indice}",
        )

    assert contar_vendas() == 3
    primeira_pagina = listar_vendas(limite=2, deslocamento=0)
    segunda_pagina = listar_vendas(limite=2, deslocamento=2)
    assert [venda["id"] for venda in primeira_pagina] == [3, 2]
    assert [venda["id"] for venda in segunda_pagina] == [1]


def test_api_bloqueia_acesso_de_caixa_a_recursos_admin():
    from fastapi import HTTPException

    with pytest.raises(HTTPException) as erro:
        api_server._exigir_admin({"perfil": "caixa"})
    assert erro.value.status_code == 403
