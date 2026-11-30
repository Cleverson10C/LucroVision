"""
Módulo de Registro de Vendas
Permite registrar vendas de produtos e atualiza o estoque automaticamente
"""

from ui_compat import tk, ttk, configurar_tabelas
from tkinter import messagebox
from database import conectar
import uuid
import logging
from typing import Any
from decimal import Decimal, ROUND_HALF_UP
from api_client import (
    api_habilitada,
    produto_por_codigo,
    produtos_disponiveis,
    registrar_venda as api_registrar_venda,
)
from vendas_service import registrar_venda as registrar_venda_local

logger = logging.getLogger(__name__)

def tela_vendas(ao_fechar=None):
    """Cria e exibe a tela de registro de vendas"""
    logger.info("Tela de vendas aberta")
    
    janela_vendas = tk.Toplevel()
    configurar_tabelas()
    janela_vendas.title("Registrar Venda")
    janela_vendas.geometry("1280x820")
    try:
        janela_vendas.state("zoomed")
    except tk.TclError:
        janela_vendas.after(100, lambda: janela_vendas.attributes("-zoomed", True))
    janela_vendas.configure(bg="#f0f0f0")

    def fechar_janela():
        janela_vendas.destroy()
        if ao_fechar is not None:
            ao_fechar()

    janela_vendas.protocol("WM_DELETE_WINDOW", fechar_janela)
    
    # A lista de produtos fica em uma janela separada, aberta sob demanda.
    janela_vendas.grid_columnconfigure(0, weight=1)
    janela_vendas.grid_rowconfigure(0, weight=1)
    janela_produtos: list[Any] = [None]
    tabela_produtos_ref: list[Any] = [None]
    
    # Frame de informações do produto selecionado
    frame_info = tk.LabelFrame(janela_vendas, text="Informações da Venda", 
                                   font=("Segoe UI", 25, "bold"), bg="white", padx=15, pady=15)
    frame_info.grid(row=0, column=0, pady=(20, 5), padx=20, sticky="nsew")
    for coluna in range(5):
        frame_info.grid_columnconfigure(coluna, weight=1 if coluna in (1, 3) else 0)

    # Variáveis para armazenar informações
    produto_selecionado = {"id": None, "nome": "", "preco": 0.0, "estoque": 0, "categoria": "", "codigo_barras": ""}
    itens_venda = []  # Lista de itens da venda
    chave_venda = [uuid.uuid4().hex]

    tk.Label(frame_info, text="Produto:", bg="white", font=("Segoe UI", 16, "bold")).grid(row=0, column=0, sticky=tk.W, pady=8)
    label_produto_selecionado = tk.Label(frame_info, text="Nenhum produto selecionado", bg="white", font=("Segoe UI", 16))
    label_produto_selecionado.grid(row=0, column=1, sticky=tk.W, padx=10, pady=5)

    tk.Label(frame_info, text="Preço unitário:", bg="white", font=("Segoe UI", 16, "bold")).grid(row=1, column=0, sticky=tk.W, pady=8)
    label_preco = tk.Label(frame_info, text="R$ 0,00", bg="white", font=("Segoe UI", 16))
    label_preco.grid(row=1, column=1, sticky=tk.W, padx=10, pady=5)

    # Campo de quantidade (padrão)
    tk.Label(frame_info, text="Quantidade:", bg="white", font=("Segoe UI", 16, "bold")).grid(row=3, column=0, sticky=tk.W, pady=8)
    campo_quantidade = tk.Entry(frame_info, width=140, height=38, font=("Segoe UI", 16))
    campo_quantidade.grid(row=3, column=1, sticky=tk.W, padx=10, pady=5)
    campo_quantidade.insert(0, "1")
    # Campo especial para carnes e frios
    campo_kg = tk.Entry(frame_info, width=140, height=38, font=("Segoe UI", 16))
    campo_kg.grid(row=3, column=1, sticky=tk.W, padx=10, pady=5)
    campo_kg.insert(0, "0,100")
    campo_kg.grid_remove()  # Esconde por padrão
    label_kg = tk.Label(frame_info, text="(Ex: 0,350 para 350g)", bg="white", font=("Segoe UI", 14, "italic"))
    label_kg.grid(row=3, column=2, sticky=tk.W, padx=5)
    label_kg.grid_remove()

    tk.Label(frame_info, text="Pagamento:", bg="white", font=("Segoe UI", 16, "bold")).grid(
        row=4, column=0, sticky=tk.W, pady=5
    )
    campo_pagamento = ttk.Combobox(
        frame_info,
        values=("Dinheiro", "Pix", "Cartão de débito", "Cartão de crédito", "Outro"),
        state="readonly",
        font=("Segoe UI", 16),
        width=24,
    )
    campo_pagamento.grid(row=4, column=1, sticky=tk.W, padx=10, pady=5)
    campo_pagamento.set("Dinheiro")
    # Botões de ajuste para kg
    def ajustar_kg(delta):
        try:
            valor = campo_kg.get().replace(",", ".")
            valor_float = float(valor)
            novo_valor = max(0.1, round(valor_float + delta, 3))
            campo_kg.delete(0, tk.END)
            campo_kg.insert(0, f"{novo_valor:.3f}".replace(".", ","))
            calcular_total()
        except Exception as exc:
            logger.warning("Valor de kg invalido no ajuste: %s", exc)
            campo_kg.delete(0, tk.END)
            campo_kg.insert(0, "0,100")
            calcular_total()

    
    # Treeview para itens da venda com Scrollbar
    colunas_venda = ("Nome", "Preço Unitário", "Quantidade", "Subtotal", "Código de barras")
    scrollbar_venda = tk.Scrollbar(frame_info)
    scrollbar_venda.grid(row=5, column=6, sticky="ns", pady=(10, 0))
    estilo_venda = ttk.Style()
    estilo_venda.configure("Venda.Treeview", font=("Segoe UI", 16), rowheight=44)
    estilo_venda.configure("Venda.Treeview.Heading", font=("Segoe UI", 15, "bold"))
    tabela_venda = ttk.Treeview(
        frame_info, columns=colunas_venda, show="headings", height=7,
        yscrollcommand=scrollbar_venda.set, style="Venda.Treeview",
    )
    tabela_venda.grid(row=5, column=0, columnspan=6, sticky="ew", pady=(10, 0))
    scrollbar_venda.config(command=tabela_venda.yview)
    tabela_venda.heading("Nome", text="Produto")
    tabela_venda.heading("Preço Unitário", text="Preço Unitário")
    tabela_venda.heading("Quantidade", text="Quantidade")
    tabela_venda.heading("Subtotal", text="Subtotal")
    tabela_venda.heading("Código de barras", text="Código de barras")
    tabela_venda.column("Nome", width=320, minwidth=220, anchor=tk.CENTER, stretch=True)
    tabela_venda.column("Preço Unitário", width=180, minwidth=150, anchor=tk.CENTER, stretch=True)
    tabela_venda.column("Quantidade", width=160, minwidth=130, anchor=tk.CENTER, stretch=True)
    tabela_venda.column("Subtotal", width=180, minwidth=150, anchor=tk.CENTER, stretch=True)
    tabela_venda.column("Código de barras", width=240, minwidth=180, anchor=tk.CENTER, stretch=True)

    # Função para adicionar item à venda
    def adicionar_item_venda():
        if not produto_selecionado["id"]:
            logger.warning("Tentativa de adicionar item sem produto selecionado")
            messagebox.showerror("Erro", "Selecione um produto para adicionar!")
            return
        try:
            if campo_kg.winfo_ismapped():
                quantidade = float(campo_kg.get().replace(",", "."))
            else:
                quantidade = int(campo_quantidade.get())
            if quantidade <= 0:
                logger.warning("Tentativa de adicionar item com quantidade invalida: %s", quantidade)
                messagebox.showerror("Erro", "A quantidade deve ser maior que zero!")
                return
            subtotal = float(
                (Decimal(str(produto_selecionado["preco"])) * Decimal(str(quantidade))).quantize(
                    Decimal("0.01"), rounding=ROUND_HALF_UP
                )
            )
            # Adiciona na lista e na tabela
            item = {
                "id": produto_selecionado["id"],
                "nome": produto_selecionado["nome"],
                "preco": produto_selecionado["preco"],
                "quantidade": quantidade,
                "subtotal": subtotal,
                "codigo_barras": produto_selecionado["codigo_barras"],
            }
            itens_venda.append(item)
            tabela_venda.insert(
                "",
                tk.END,
                iid=str(len(itens_venda) - 1),
                values=(
                    item["nome"],
                    f"R$ {item['preco']:.2f}",
                    item["quantidade"],
                    f"R$ {item['subtotal']:.2f}",
                    item["codigo_barras"],
                ),
            )
            atualizar_total_venda()
            logger.info(
                "Item adicionado a venda: produto_id=%s, nome='%s', quantidade=%s, subtotal=%.2f",
                item["id"],
                item["nome"],
                item["quantidade"],
                item["subtotal"],
            )
        except Exception as e:
            logger.exception("Erro ao adicionar item na venda: %s", e)
            messagebox.showerror("Erro", f"Erro ao adicionar item: {e}")

    # Função para atualizar o total geral da venda
    def atualizar_total_venda():
        total = sum(item["subtotal"] for item in itens_venda)
        total_formatado = f"R$ {total:,.2f}".replace(",", "X").replace(".", ",").replace("X", ".")
        label_total.config(text=total_formatado)

    def remover_item_venda():
        selecao = tabela_venda.selection()
        if not selecao:
            messagebox.showinfo("Remover item", "Selecione na lista o produto que deseja remover.")
            return

        indice = int(selecao[0])
        item_removido = itens_venda.pop(indice)
        tabela_venda.delete(*tabela_venda.get_children())
        for novo_indice, item in enumerate(itens_venda):
            tabela_venda.insert(
                "",
                tk.END,
                iid=str(novo_indice),
                values=(
                    item["nome"],
                    f"R$ {item['preco']:.2f}",
                    item["quantidade"],
                    f"R$ {item['subtotal']:.2f}",
                    item["codigo_barras"],
                ),
            )
        atualizar_total_venda()
        logger.info(
            "Item removido da venda: produto_id=%s, nome='%s'",
            item_removido["id"],
            item_removido["nome"],
        )

    def remover_com_tecla_delete(evento):
        if tabela_venda.selection():
            remover_item_venda()
            return "break"

    # Botão para adicionar item à venda
    botao_add_item = tk.Button(frame_info, text="Adicionar à Venda", command=adicionar_item_venda,
                               bg="#2980b9", fg="white", font=("Segoe UI", 14, "bold"),
                               width=210, height=44, corner_radius=12)
    botao_add_item.grid(row=3, column=4, padx=10, pady=5)

    def carregar_produtos(texto_filtro=""):
        """Carrega os produtos disponíveis no estoque"""
        tabela_produtos = tabela_produtos_ref[0]
        if tabela_produtos is None or not tabela_produtos.winfo_exists():
            return
        # Limpar itens anteriores da tabela
        for item_tabela in tabela_produtos.get_children():
            tabela_produtos.delete(item_tabela)

        if api_habilitada():
            api_itens = produtos_disponiveis(texto_filtro)
            lista_produtos_disponiveis = [
                (
                    item["id"],
                    item["nome"],
                    item["categoria"],
                    item["quantidade"],
                    item["preco_venda"],
                    item["codigo_barras"],
                )
                for item in api_itens
            ]
        else:
            conexao_banco = conectar()
            cursor_banco = conexao_banco.cursor()
            
            # Buscar com filtro ou todos os produtos
            if texto_filtro:
                cursor_banco.execute("""
                    SELECT id, nome, categoria, quantidade, preco_venda, codigo_barras
                    FROM produtos 
                    WHERE quantidade > 0 AND nome LIKE ?
                    ORDER BY nome ASC
                """, (f"%{texto_filtro}%",))
            else:
                cursor_banco.execute("""
                    SELECT id, nome, categoria, quantidade, preco_venda, codigo_barras
                    FROM produtos 
                    WHERE quantidade > 0
                    ORDER BY nome ASC
                """)
            
            lista_produtos_disponiveis = cursor_banco.fetchall()
            conexao_banco.close()
        logger.info(
            "Produtos disponiveis carregados para venda: filtro='%s', registros=%s",
            texto_filtro,
            len(lista_produtos_disponiveis),
        )
        
        # Preencher tabela com produtos
        for dados_produto in lista_produtos_disponiveis:
            id_produto, nome_produto, categoria_produto, quantidade_estoque, preco_unitario, codigo_barras = dados_produto
            preco_formatado = f"R$ {float(preco_unitario):.2f}"
            tabela_produtos.insert(
                "",
                tk.END,
                values=(
                    id_produto,
                    nome_produto,
                    categoria_produto,
                    quantidade_estoque,
                    preco_formatado,
                    codigo_barras,
                ),
            )
    
    def aplicar_produto_selecionado(id_produto, nome_produto, categoria_produto, quantidade_estoque, preco_unitario, codigo_barras):
        produto_selecionado["id"] = id_produto
        produto_selecionado["nome"] = nome_produto
        produto_selecionado["estoque"] = quantidade_estoque
        produto_selecionado["preco"] = float(preco_unitario)
        produto_selecionado["categoria"] = categoria_produto
        produto_selecionado["codigo_barras"] = codigo_barras

        # Atualizar labels com as informações
        label_produto_selecionado.config(text=produto_selecionado["nome"])
        label_preco.config(text=f"R$ {produto_selecionado['preco']:.2f}")
        categorias_kg = ["carnes", "frios", "padaria", "hortifruti", "frutas", "verduras", "legumes"]
        if (categoria_produto or "").lower() in categorias_kg:
            campo_quantidade.grid_remove()
            campo_kg.grid()
            label_kg.config(text="(Ex: 0,350 para 350g. Digite o peso em kg)")
            label_kg.grid()
        else:
            campo_quantidade.grid()
            campo_kg.grid_remove()
            label_kg.grid_remove()
        calcular_total()

    def ao_selecionar_produto(evento):
        """Atualiza as informações quando um produto é selecionado"""
        tabela_produtos = tabela_produtos_ref[0]
        item_selecionado = tabela_produtos.selection()
        if item_selecionado:
            dados_item = tabela_produtos.item(item_selecionado[0])
            valores_produto = dados_item['values']
            preco_texto = valores_produto[4].replace("R$ ", "").replace(",", ".")
            aplicar_produto_selecionado(
                valores_produto[0],
                valores_produto[1],
                valores_produto[2],
                valores_produto[3],
                preco_texto,
                valores_produto[5],
            )
    

    # ====== CRIAÇÃO DO LABEL TOTAL =====
    tk.Label(frame_info, text="Total da Compra:", bg="white", font=("Segoe UI", 17, "bold")).grid(row=6, column=0, sticky=tk.W, pady=10)
    label_total = tk.Label(frame_info, text="R$ 0,00", bg="white", font=("Segoe UI", 19, "bold"), fg="#15803d")
    label_total.grid(row=6, column=1, sticky=tk.W, padx=10, pady=10)
    botao_remover_item = tk.Button(
        frame_info,
        text="Remover item selecionado",
        command=remover_item_venda,
        bg="#aa2121",
        fg="white",
        font=("Segoe UI", 13, "bold"),
        width=220,
        height=44,
        corner_radius=12,
    )
    botao_remover_item.grid(row=6, column=4, padx=10, pady=10, sticky=tk.E)
    tabela_venda.bind("<Delete>", remover_com_tecla_delete)

    def calcular_total():
        try:
            if campo_kg.winfo_ismapped():
                quantidade_digitada = float(campo_kg.get().replace(",", "."))
            else:
                quantidade_digitada = int(campo_quantidade.get())
            valor_total = produto_selecionado["preco"] * quantidade_digitada
            # Formatar para padrão brasileiro (R$ 1.234,56)
            total_formatado = f"R$ {valor_total:,.2f}".replace(",", "X").replace(".", ",").replace("X", ".")
            # Mostra o total do item selecionado, não o total geral
            logger.debug("Total item calculado: %s", total_formatado)
        except Exception as exc:
            logger.warning("Nao foi possivel calcular total do item: %s", exc)
    
    def buscar_produto(evento=None):
        """Busca produtos conforme o texto digitado"""
        campo_busca = campo_busca_ref[0]
        texto_digitado = campo_busca.get()
        carregar_produtos(texto_digitado)

    def buscar_por_codigo(evento=None):
        campo_codigo_barras = campo_codigo_barras_ref[0]
        codigo = campo_codigo_barras.get().strip()
        if not codigo:
            return
        logger.info("Busca de produto por codigo de barras iniciada")
        if api_habilitada():
            item = produto_por_codigo(codigo)
            resultado = None
            if item:
                resultado = (
                    item["id"],
                    item["nome"],
                    item["categoria"],
                    item["quantidade"],
                    item["preco_venda"],
                    item["codigo_barras"],
                )
        else:
            conexao_banco = conectar()
            cursor_banco = conexao_banco.cursor()
            cursor_banco.execute("""
                SELECT id, nome, categoria, quantidade, preco_venda, codigo_barras
                FROM produtos 
                WHERE codigo_barras = ?
            """, (codigo,))
            resultado = cursor_banco.fetchone()
            conexao_banco.close()

        if not resultado:
            logger.warning("Codigo de barras nao encontrado")
            messagebox.showerror("Erro", "Código de barras não encontrado.")
            campo_codigo_barras.delete(0, tk.END)
            campo_codigo_barras.focus_set()
            return

        id_produto, nome_produto, categoria_produto, quantidade_estoque, preco_unitario, codigo_barras = resultado
        aplicar_produto_selecionado(
            id_produto,
            nome_produto,
            categoria_produto,
            quantidade_estoque,
            preco_unitario,
            codigo_barras,
        )

        categorias_kg = ["carnes", "frios", "padaria", "hortifruti"]
        if (categoria_produto or "").lower() in categorias_kg:
            campo_kg.focus_set()
        else:
            campo_quantidade.delete(0, tk.END)
            campo_quantidade.insert(0, "1")
            adicionar_item_venda()

        campo_codigo_barras.delete(0, tk.END)
        campo_codigo_barras.focus_set()
    

    def registrar_venda():
        """Registra a venda no banco de dados e atualiza o estoque para todos os itens da venda"""
        if not itens_venda:
            logger.warning("Tentativa de registrar venda sem itens")
            messagebox.showerror("Erro", "Adicione pelo menos um item à venda!")
            return

        try:
            logger.info("Iniciando registro de venda com %s item(ns)", len(itens_venda))
            total_geral = round(sum(i["subtotal"] for i in itens_venda), 2)
            pagamento = campo_pagamento.get()
            usuario_confirmou = messagebox.askyesno(
                "Confirmar Venda",
                f"Itens: {len(itens_venda)}\nPagamento: {pagamento}\nTotal: R$ {total_geral:.2f}\n\nConfirmar venda?")
            if not usuario_confirmou:
                logger.info("Registro de venda cancelado pelo usuario")
                return

            if api_habilitada():
                payload_itens = [
                    {
                        "id": item["id"],
                        "quantidade": item["quantidade"],
                        "preco_esperado": item["preco"],
                    }
                    for item in itens_venda
                ]
                resposta = api_registrar_venda(payload_itens, pagamento, chave_venda[0])
            else:
                from login import usuario_atual

                resposta = registrar_venda_local(
                    [
                        {
                            "id": item["id"],
                            "quantidade": item["quantidade"],
                            "preco_esperado": item["preco"],
                        }
                        for item in itens_venda
                    ],
                    operador=usuario_atual(),
                    forma_pagamento=pagamento,
                    chave_idempotencia=chave_venda[0],
                )
            total_geral = resposta.get("total", total_geral)

            logger.info("Venda registrada com sucesso. Itens=%s, total=%.2f", len(itens_venda), total_geral)
            messagebox.showinfo("Sucesso", f"Venda registrada com sucesso!\nTotal: R$ {total_geral:.2f}")
            # Limpar seleção e itens
            produto_selecionado["id"] = None
            produto_selecionado["nome"] = ""
            produto_selecionado["preco"] = 0.0
            produto_selecionado["estoque"] = 0
            produto_selecionado["codigo_barras"] = ""
            itens_venda.clear()
            chave_venda[0] = uuid.uuid4().hex
            for i in tabela_venda.get_children():
                tabela_venda.delete(i)
            atualizar_total_venda()
            label_produto_selecionado.config(text="Nenhum produto selecionado")
            label_preco.config(text="R$ 0,00")
            campo_quantidade.delete(0, tk.END)
            campo_quantidade.insert(0, "1")
            campo_kg.delete(0, tk.END)
            campo_kg.insert(0, "0,100")
            carregar_produtos()
        except Exception as erro_exception:
            logger.exception("Erro ao registrar venda: %s", erro_exception)
            detalhe_erro = str(erro_exception)
            resposta_http = getattr(erro_exception, "response", None)
            if resposta_http is not None:
                try:
                    detalhe_erro = resposta_http.json().get("detail", detalhe_erro)
                except (ValueError, AttributeError):
                    pass
            messagebox.showerror("Erro", f"Não foi possível concluir a venda: {detalhe_erro}")
    
    campo_busca_ref: list[Any] = [None]
    campo_codigo_barras_ref: list[Any] = [None]

    def abrir_selecao_produtos():
        if janela_produtos[0] is not None and janela_produtos[0].winfo_exists():
            janela_produtos[0].lift()
            janela_produtos[0].focus_force()
            return

        popup = tk.Toplevel(janela_vendas)
        janela_produtos[0] = popup
        popup.title("Selecionar Produto")
        popup.geometry("850x250")
        popup.transient(janela_vendas)
        popup.configure(bg="white")
        popup.grid_columnconfigure(0, weight=1, uniform="campos_busca")
        popup.grid_columnconfigure(1, weight=1, uniform="campos_busca")
        popup.grid_rowconfigure(2, weight=1)

        tk.Label(popup, text="Buscar produto:", bg="white", font=("Segoe UI", 14, "bold")).grid(
            row=0, column=0, sticky=tk.W, padx=10, pady=(16, 4)
        )
        campo_busca = tk.Entry(popup, font=("Segoe UI", 14))
        campo_busca.grid(row=1, column=0, sticky="ew", padx=10, pady=(0, 8))
        campo_busca_ref[0] = campo_busca

        tk.Label(popup, text="Código de barras:", bg="white", font=("Segoe UI", 14, "bold")).grid(
            row=0, column=1, sticky=tk.W, padx=10, pady=(16, 4)
        )
        campo_codigo_barras = tk.Entry(popup, font=("Segoe UI", 14))
        campo_codigo_barras.grid(row=1, column=1, sticky="ew", padx=10, pady=(0, 8))
        campo_codigo_barras_ref[0] = campo_codigo_barras

        frame_lista = tk.Frame(popup, bg="white")
        frame_lista.grid(row=2, column=0, columnspan=2, sticky="nsew", padx=18, pady=(0, 18))
        frame_lista.grid_columnconfigure(0, weight=1)
        frame_lista.grid_rowconfigure(0, weight=1)
        scrollbar_produtos = tk.Scrollbar(frame_lista)
        scrollbar_produtos.grid(row=0, column=1, sticky="ns")
        colunas_produtos = ("ID", "Nome", "Categoria", "Estoque", "Preço", "Código de barras")
        tabela_produtos = ttk.Treeview(
            frame_lista, columns=colunas_produtos, show="headings", height=15,
            yscrollcommand=scrollbar_produtos.set,
            displaycolumns=("ID", "Nome", "Categoria", "Preço", "Código de barras"),
        )
        tabela_produtos_ref[0] = tabela_produtos
        scrollbar_produtos.config(command=tabela_produtos.yview)
        for coluna, titulo in (("ID", "ID"), ("Nome", "Nome do Produto"), ("Categoria", "Categoria"),
                               ("Estoque", "Estoque"), ("Preço", "Preço Unit."),
                               ("Código de barras", "Código de barras")):
            tabela_produtos.heading(
                coluna,
                text=titulo,
                anchor=tk.CENTER,
            )
        tabela_produtos.column("ID", width=55, anchor=tk.CENTER, stretch=False)
        tabela_produtos.column("Nome", width=320, anchor=tk.CENTER, stretch=True)
        tabela_produtos.column("Categoria", width=150, anchor=tk.CENTER, stretch=False)
        tabela_produtos.column("Estoque", width=100, anchor=tk.CENTER, stretch=False)
        tabela_produtos.column("Preço", width=120, anchor=tk.CENTER, stretch=False)
        tabela_produtos.column("Código de barras", width=170, anchor=tk.CENTER, stretch=False)
        tabela_produtos.grid(row=0, column=0, sticky="nsew")
        tabela_produtos.bind("<<TreeviewSelect>>", ao_selecionar_produto)
        campo_busca.bind("<KeyRelease>", buscar_produto)
        campo_codigo_barras.bind("<Return>", buscar_por_codigo)
        popup.protocol("WM_DELETE_WINDOW", lambda: (janela_produtos.__setitem__(0, None), popup.destroy()))
        carregar_produtos()
        campo_busca.focus_set()

    tk.Button(
        frame_info, text="Buscar produto", command=abrir_selecao_produtos,
        bg="#0f52e2", fg="white", font=("Segoe UI", 15, "bold"),
        width=210, height=44, corner_radius=12,
    ).grid(row=0, column=4, padx=10, pady=8, sticky=tk.E)

    # Vincular eventos aos componentes
    campo_quantidade.bind('<KeyRelease>', lambda evento: calcular_total())
    campo_kg.bind('<KeyRelease>', lambda evento: calcular_total())

    # Botões
    frame_botoes = tk.Frame(janela_vendas, bg="#f0f0f0")
    frame_botoes.grid(row=1, column=0, pady=(5, 18), padx=20)

    botao_registrar = tk.Button(frame_botoes, text="Registrar venda", command=registrar_venda,
                                bg="#21c65e", fg="white", font=("Segoe UI", 18, "bold"),
                                width=280, height=64, corner_radius=16)
    botao_registrar.pack(side=tk.LEFT, padx=10)

    botao_cancelar = tk.Button(frame_botoes, text="Cancelar", command=fechar_janela,
                               bg="#aa2121", fg="white", font=("Segoe UI", 18, "bold"),
                               width=280, height=64, corner_radius=16)
    botao_cancelar.pack(side=tk.LEFT, padx=10)

    return janela_vendas
