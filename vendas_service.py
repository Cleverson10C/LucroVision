"""Regras transacionais e consultas do histórico de vendas."""

import hashlib
import json
from datetime import datetime
from decimal import Decimal, InvalidOperation, ROUND_HALF_UP
from typing import Any

from database import conectar


class VendaInvalida(ValueError):
    """Dados da venda inválidos."""


class ProdutoNaoEncontrado(VendaInvalida):
    """Um dos produtos não existe mais no catálogo."""


class EstoqueInsuficiente(VendaInvalida):
    """O estoque mudou ou não cobre a quantidade solicitada."""


class ChaveIdempotenciaEmConflito(VendaInvalida):
    """A mesma chave foi enviada com conteúdo diferente."""


class PrecoAlterado(VendaInvalida):
    """O preço do produto mudou desde que o caixa o selecionou."""


def _decimal_positivo(valor, campo):
    try:
        numero = Decimal(str(valor))
    except (InvalidOperation, ValueError, TypeError):
        raise VendaInvalida(f"{campo} inválido.")
    if not numero.is_finite() or numero <= 0:
        raise VendaInvalida(f"{campo} deve ser maior que zero.")
    return numero


def registrar_venda(itens, operador, forma_pagamento, chave_idempotencia):
    """Registra uma venda completa e baixa o estoque em uma única transação."""
    if not isinstance(itens, list) or not itens:
        raise VendaInvalida("A venda precisa conter pelo menos um item.")
    chave = str(chave_idempotencia or "").strip()
    if not chave or len(chave) > 128:
        raise VendaInvalida("Chave de venda inválida.")

    linhas = []
    quantidades_por_produto = {}
    for item in itens:
        if not isinstance(item, dict):
            raise VendaInvalida("Item da venda inválido.")
        try:
            produto_id = int(item["id"])
        except (KeyError, TypeError, ValueError):
            raise VendaInvalida("Identificador de produto inválido.")
        quantidade = _decimal_positivo(item.get("quantidade"), "Quantidade")
        preco_esperado = item.get("preco_esperado")
        if preco_esperado is not None:
            preco_esperado = _decimal_positivo(preco_esperado, "Preço exibido")
        linhas.append((produto_id, quantidade, preco_esperado))
        quantidades_por_produto[produto_id] = quantidades_por_produto.get(produto_id, Decimal("0")) + quantidade

    operador = str(operador or "").strip() or "Desconhecido"
    forma_pagamento = str(forma_pagamento or "").strip() or "Não informado"
    formas_validas = {"Dinheiro", "Pix", "Cartão de débito", "Cartão de crédito", "Outro", "Não informado"}
    if forma_pagamento not in formas_validas:
        raise VendaInvalida("Forma de pagamento inválida.")
    conteudo = json.dumps(
        {
            "itens": [
                (produto_id, str(quantidade), str(preco_esperado) if preco_esperado is not None else None)
                for produto_id, quantidade, preco_esperado in linhas
            ],
            "operador": operador,
            "forma_pagamento": forma_pagamento,
        },
        ensure_ascii=False,
        separators=(",", ":"),
    )
    payload_hash = hashlib.sha256(conteudo.encode("utf-8")).hexdigest()
    conexao = conectar()
    try:
        conexao.execute("BEGIN IMMEDIATE")
        cursor = conexao.cursor()

        cursor.execute(
            "SELECT id, data_venda, total, payload_hash FROM vendas_cabecalho WHERE chave_idempotencia = ?",
            (chave,),
        )
        existente = cursor.fetchone()
        if existente:
            if existente[3] != payload_hash:
                raise ChaveIdempotenciaEmConflito(
                    "Esta tentativa de venda já foi usada com outros itens ou dados."
                )
            conexao.commit()
            return {"id": existente[0], "data_venda": existente[1], "total": existente[2], "repetida": True}

        produtos = {}
        for produto_id, quantidade_total in quantidades_por_produto.items():
            cursor.execute(
                "SELECT nome, categoria, quantidade, preco_venda, preco_custo FROM produtos WHERE id = ?",
                (produto_id,),
            )
            produto = cursor.fetchone()
            if not produto:
                raise ProdutoNaoEncontrado(f"Produto {produto_id} não encontrado.")
            nome, categoria, estoque, preco, custo = produto
            if Decimal(str(estoque or 0)) < quantidade_total:
                raise EstoqueInsuficiente(
                    f"Estoque insuficiente para {nome}. Disponível: {estoque or 0}."
                )
            produtos[produto_id] = (
                nome,
                categoria or "",
                float(estoque),
                Decimal(str(preco)),
                Decimal(str(custo)),
            )

        for produto_id, _quantidade, preco_esperado in linhas:
            if preco_esperado is None:
                continue
            preco_atual = produtos[produto_id][3].quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)
            if preco_esperado.quantize(Decimal("0.01"), rounding=ROUND_HALF_UP) != preco_atual:
                raise PrecoAlterado(
                    f"O preço de {produtos[produto_id][0]} mudou para R$ {preco_atual:.2f}. "
                    "Remova o item, selecione o produto atualizado e adicione-o novamente."
                )

        agora = datetime.now().isoformat(sep=" ", timespec="seconds")
        valores_linhas = []
        total = Decimal("0.00")
        for produto_id, quantidade, _preco_esperado in linhas:
            nome, categoria, _estoque, preco, custo = produtos[produto_id]
            subtotal = (preco * quantidade).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)
            total += subtotal
            valores_linhas.append(
                (produto_id, nome, categoria, float(quantidade), float(preco), float(custo), float(subtotal))
            )
        total = total.quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)

        cursor.execute(
            """
            INSERT INTO vendas_cabecalho
                (data_venda, operador, forma_pagamento, total, status, chave_idempotencia, payload_hash)
            VALUES (?, ?, ?, ?, 'concluida', ?, ?)
            """,
            (agora, operador, forma_pagamento, float(total), chave, payload_hash),
        )
        venda_id = cursor.lastrowid

        for produto_id, nome, categoria, quantidade, preco, custo, subtotal in valores_linhas:
            cursor.execute(
                """
                INSERT INTO itens_venda
                    (venda_id, produto_id, nome_produto, categoria_produto, quantidade,
                     preco_unitario, custo_unitario, subtotal)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (venda_id, produto_id, nome, categoria, quantidade, preco, custo, subtotal),
            )

        for produto_id, quantidade in quantidades_por_produto.items():
            cursor.execute(
                "UPDATE produtos SET quantidade = ROUND(quantidade - ?, 3) WHERE id = ? AND quantidade >= ?",
                (float(quantidade), produto_id, float(quantidade)),
            )
            if cursor.rowcount != 1:
                raise EstoqueInsuficiente("O estoque foi alterado por outra operação. Atualize a venda e tente novamente.")

        conexao.commit()
        return {"id": venda_id, "data_venda": agora, "total": float(total), "repetida": False}
    except Exception:
        conexao.rollback()
        raise
    finally:
        conexao.close()


def listar_vendas(limite=100, deslocamento=0):
    limite = max(1, min(int(limite), 500))
    deslocamento = max(0, int(deslocamento))
    conexao = conectar()
    try:
        cursor = conexao.cursor()
        cursor.execute(
            """
            SELECT h.id, h.data_venda, h.operador, h.forma_pagamento, h.total, h.status,
                   COUNT(i.id) AS quantidade_itens
            FROM vendas_cabecalho h
            LEFT JOIN itens_venda i ON i.venda_id = h.id
            GROUP BY h.id
            ORDER BY h.id DESC
            LIMIT ? OFFSET ?
            """,
            (limite, deslocamento),
        )
        colunas = ("id", "data_venda", "operador", "forma_pagamento", "total", "status", "quantidade_itens")
        return [dict(zip(colunas, linha)) for linha in cursor.fetchall()]
    finally:
        conexao.close()


def contar_vendas():
    conexao = conectar()
    try:
        return conexao.execute("SELECT COUNT(*) FROM vendas_cabecalho").fetchone()[0]
    finally:
        conexao.close()


def detalhes_venda(venda_id):
    conexao = conectar()
    try:
        cursor = conexao.cursor()
        cursor.execute(
            """
            SELECT id, data_venda, operador, forma_pagamento, total, status
            FROM vendas_cabecalho WHERE id = ?
            """,
            (int(venda_id),),
        )
        linha = cursor.fetchone()
        if not linha:
            return None
        venda: dict[str, Any] = dict(
            zip(("id", "data_venda", "operador", "forma_pagamento", "total", "status"), linha)
        )
        cursor.execute(
            """
            SELECT produto_id, nome_produto, categoria_produto, quantidade, preco_unitario, custo_unitario, subtotal
            FROM itens_venda WHERE venda_id = ? ORDER BY id
            """,
            (int(venda_id),),
        )
        venda["itens"] = [
            dict(zip(("produto_id", "produto", "categoria", "quantidade", "preco_unitario", "custo_unitario", "subtotal"), item))
            for item in cursor.fetchall()
        ]
        return venda
    finally:
        conexao.close()
