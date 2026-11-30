"""Consulta administrativa do histórico de vendas concluídas."""

import logging
from tkinter import messagebox
from typing import Any, cast

from ui_compat import tk, ttk, configurar_tabelas
from api_client import api_habilitada, detalhes_venda as api_detalhes_venda, historico_vendas as api_historico_vendas
from vendas_service import contar_vendas, detalhes_venda, listar_vendas

logger = logging.getLogger(__name__)


def _moeda(valor):
    return f"R$ {float(valor or 0):,.2f}".replace(",", "X").replace(".", ",").replace("X", ".")


def tela_historico():
    janela = tk.Toplevel()
    configurar_tabelas()
    janela.title("Histórico de vendas")
    janela.geometry("1100x680")
    try:
        janela.state("zoomed")
    except tk.TclError:
        janela.after(100, lambda: janela.attributes("-zoomed", True))
    janela.configure(bg="#f0f0f0")

    tk.Label(
        janela,
        text="Histórico de vendas",
        font=("Segoe UI", 24, "bold"),
        bg="#f0f0f0",
        fg="#1f2937",
    ).pack(anchor=tk.W, padx=24, pady=(18, 4))
    tk.Label(
        janela,
        text="Registros antigos aparecem como ‘Histórico legado’; operador e pagamento não eram salvos e preços/custos são estimados pelo cadastro atual.",
        font=("Segoe UI", 12),
        bg="#f0f0f0",
        fg="#475569",
    ).pack(anchor=tk.W, padx=24, pady=(0, 12))

    frame_lista = tk.Frame(janela, bg="#f0f0f0")
    frame_lista.pack(fill=tk.BOTH, expand=True, padx=24, pady=8)
    colunas = ("Data", "Operador", "Pagamento", "Itens", "Total", "Status")
    tabela = ttk.Treeview(frame_lista, columns=colunas, show="headings", height=16)
    scrollbar = tk.Scrollbar(frame_lista, command=tabela.yview)
    tabela.configure(yscrollcommand=scrollbar.set)
    tabela.pack(side=tk.LEFT, fill=tk.BOTH, expand=True)
    scrollbar.pack(side=tk.RIGHT, fill=tk.Y)

    for coluna in colunas:
        tabela.heading(coluna, text=coluna, anchor=tk.CENTER)
    tabela.column("Data", width=180, anchor=tk.CENTER, stretch=True)
    tabela.column("Operador", width=200, anchor=tk.CENTER, stretch=True)
    tabela.column("Pagamento", width=190, anchor=tk.CENTER, stretch=True)
    tabela.column("Itens", width=90, anchor=tk.CENTER, stretch=True)
    tabela.column("Total", width=140, anchor=tk.CENTER, stretch=True)
    tabela.column("Status", width=120, anchor=tk.CENTER, stretch=True)

    pagina = [0]
    por_pagina = 100
    total_registros = [0]

    def carregar_vendas(delta=0):
        pagina[0] = max(0, pagina[0] + delta)
        try:
            deslocamento = pagina[0] * por_pagina
            if api_habilitada():
                resultado = api_historico_vendas(por_pagina, deslocamento)
                registros = resultado.get("vendas", [])
                total_registros[0] = resultado.get("total", 0)
            else:
                registros = listar_vendas(por_pagina, deslocamento)
                total_registros[0] = contar_vendas()
            if not registros and pagina[0] > 0:
                pagina[0] -= 1
                return carregar_vendas()
            tabela.delete(*tabela.get_children())
            for venda in registros:
                tabela.insert(
                    "",
                    tk.END,
                    iid=str(venda["id"]),
                    values=(
                        venda["data_venda"],
                        venda["operador"],
                        venda["forma_pagamento"],
                        venda["quantidade_itens"],
                        _moeda(venda["total"]),
                        venda["status"],
                    ),
                )
            inicio = deslocamento + 1 if total_registros[0] else 0
            fim = min(deslocamento + len(registros), total_registros[0])
            label_pagina.config(text=f"Exibindo {inicio}–{fim} de {total_registros[0]} venda(s)")
            botao_anterior.configure(state=tk.NORMAL if pagina[0] > 0 else tk.DISABLED)
            botao_proxima.configure(
                state=tk.NORMAL if deslocamento + len(registros) < total_registros[0] else tk.DISABLED
            )
        except Exception as erro:
            logger.exception("Falha ao carregar histórico de vendas")
            messagebox.showerror("Erro", f"Não foi possível carregar o histórico: {erro}", parent=janela)

    def ver_detalhes(evento=None):
        selecao = tabela.selection()
        if not selecao:
            messagebox.showinfo("Detalhes da venda", "Selecione uma venda para ver os itens.", parent=janela)
            return
        try:
            venda = cast(
                dict[str, Any] | None,
                api_detalhes_venda(int(selecao[0]))
                if api_habilitada()
                else detalhes_venda(int(selecao[0])),
            )
            if not venda:
                messagebox.showerror("Venda não encontrada", "Atualize o histórico e tente novamente.", parent=janela)
                return
            detalhe = tk.Toplevel(janela)
            detalhe.title(f"Venda #{venda['id']}")
            detalhe.geometry("1100x520")
            detalhe.configure(bg="#f0f0f0")
            tk.Label(
                detalhe,
                text=f"Venda #{venda['id']}  •  {venda['data_venda']}  •  {venda['operador']}  •  {venda['forma_pagamento']}",
                font=("Segoe UI", 16, "bold"),
                bg="#f0f0f0",
            ).pack(anchor=tk.W, padx=18, pady=16)

            colunas_itens = ("ID produto", "Produto", "Categoria", "Quantidade", "Preço unitário", "Custo unitário", "Subtotal")
            itens = ttk.Treeview(detalhe, columns=colunas_itens, show="headings", height=12)
            for coluna in colunas_itens:
                itens.heading(coluna, text=coluna, anchor=tk.CENTER)
            itens.column("ID produto", width=85, anchor=tk.CENTER, stretch=True)
            itens.column("Produto", width=300, anchor=tk.CENTER, stretch=True)
            itens.column("Categoria", width=150, anchor=tk.CENTER, stretch=True)
            itens.column("Quantidade", width=110, anchor=tk.CENTER, stretch=True)
            itens.column("Preço unitário", width=140, anchor=tk.CENTER, stretch=True)
            itens.column("Custo unitário", width=140, anchor=tk.CENTER, stretch=True)
            itens.column("Subtotal", width=140, anchor=tk.CENTER, stretch=True)
            itens.pack(fill=tk.BOTH, expand=True, padx=18, pady=8)
            for item in venda["itens"]:
                itens.insert(
                    "",
                    tk.END,
                    values=(
                        item["produto_id"],
                        item["produto"],
                        item["categoria"],
                        item["quantidade"],
                        _moeda(item["preco_unitario"]),
                        _moeda(item["custo_unitario"]),
                        _moeda(item["subtotal"]),
                    ),
                )
            tk.Label(
                detalhe,
                text=f"Total da venda: {_moeda(venda['total'])}",
                font=("Segoe UI", 18, "bold"),
                bg="#f0f0f0",
                fg="#15803d",
            ).pack(anchor=tk.E, padx=24, pady=14)
        except Exception as erro:
            logger.exception("Falha ao abrir detalhes da venda")
            messagebox.showerror("Erro", f"Não foi possível abrir os detalhes: {erro}", parent=janela)

    tabela.bind("<Double-1>", ver_detalhes)
    frame_botoes = tk.Frame(janela, bg="#f0f0f0")
    frame_botoes.pack(pady=(4, 18))
    label_pagina = tk.Label(frame_botoes, text="", font=("Segoe UI", 12), bg="#f0f0f0")
    label_pagina.pack(side=tk.LEFT, padx=8)
    botao_anterior = tk.Button(
        frame_botoes,
        text="Anterior",
        command=lambda: carregar_vendas(-1),
        bg="#475569",
        fg="white",
        font=("Segoe UI", 12, "bold"),
        width=110,
        height=44,
        corner_radius=10,
    )
    botao_anterior.pack(side=tk.LEFT, padx=5)
    botao_proxima = tk.Button(
        frame_botoes,
        text="Próxima",
        command=lambda: carregar_vendas(1),
        bg="#475569",
        fg="white",
        font=("Segoe UI", 12, "bold"),
        width=110,
        height=44,
        corner_radius=10,
    )
    botao_proxima.pack(side=tk.LEFT, padx=5)
    tk.Button(
        frame_botoes,
        text="Ver itens da venda",
        command=ver_detalhes,
        bg="#2563eb",
        fg="white",
        font=("Segoe UI", 14, "bold"),
        width=220,
        height=48,
        corner_radius=12,
    ).pack(side=tk.LEFT, padx=8)
    tk.Button(
        frame_botoes,
        text="Atualizar histórico",
        command=carregar_vendas,
        bg="#0f766e",
        fg="white",
        font=("Segoe UI", 14, "bold"),
        width=220,
        height=48,
        corner_radius=12,
    ).pack(side=tk.LEFT, padx=8)
    tk.Button(
        frame_botoes,
        text="Fechar",
        command=janela.destroy,
        bg="#475569",
        fg="white",
        font=("Segoe UI", 14, "bold"),
        width=150,
        height=48,
        corner_radius=12,
    ).pack(side=tk.LEFT, padx=8)

    carregar_vendas()
    return janela
