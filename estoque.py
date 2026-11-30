"""
Módulo de Controle de Estoque
Gerencia a visualização e filtragem dos produtos em estoque
"""

from ui_compat import tk, ttk, configurar_tabelas
from database import conectar
import datetime
import logging
from api_client import api_habilitada, estoque_categorias, estoque_estatisticas, estoque_lista

logger = logging.getLogger(__name__)


def montar_filtros_estoque_sql(tipo_visualizacao, categoria):
    parametros = []
    filtros_sql = []

    if tipo_visualizacao == "baixo":
        filtros_sql.append("quantidade <= estoque_minimo")

    if categoria != "Todas":
        filtros_sql.append("categoria = ?")
        parametros.append(categoria)

    if filtros_sql:
        clausula_where = f"WHERE {' AND '.join(filtros_sql)}"
    else:
        clausula_where = ""

    return clausula_where, parametros


def tela_estoque():
    """Cria e exibe a tela de controle de estoque com filtros e estatísticas"""
    logger.info("Tela de estoque aberta")
    
    # Criar janela principal do estoque
    janela_estoque = tk.Toplevel()
    configurar_tabelas()
    janela_estoque.title("Controle de Estoque")
    janela_estoque.geometry("1050x740")

    # Frame superior com título e filtros
    frame_superior = tk.Frame(janela_estoque)
    frame_superior.pack(pady=10, padx=10, fill=tk.X)

    tk.Label(frame_superior, text="Controle de Estoque", font=("Segoe UI", 20, "bold")).pack(side=tk.LEFT, padx=10)

    # Variáveis para filtros
    tipo_filtro = tk.StringVar(value="todos")
    categoria_filtro = tk.StringVar(value="Todas")

    # Combobox de categoria dinâmico
    def atualizar_categorias():
        if api_habilitada():
            cats = estoque_categorias()
        else:
            conexao_banco = conectar()
            cursor_banco = conexao_banco.cursor()
            cursor_banco.execute("SELECT DISTINCT categoria FROM produtos WHERE categoria IS NOT NULL AND categoria != ''")
            cats = sorted([row[0] for row in cursor_banco.fetchall()])
            conexao_banco.close()
        lista_categorias = ["Todas"] + cats
        combo_categoria['values'] = lista_categorias
        logger.debug("Categorias carregadas: %s", len(cats))
        if categoria_filtro.get() not in lista_categorias:
            categoria_filtro.set("Todas")

    estilo = ttk.Style(janela_estoque)
    estilo.configure("Categoria.TCombobox", font=("Segoe UI", 18), padding=8)
    janela_estoque.option_add("*TCombobox*Listbox.font", ("Segoe UI", 18))
    tk.Label(frame_superior, text="Categoria:", font=("Segoe UI", 18)).pack(side=tk.LEFT, padx=5)
    combo_categoria = ttk.Combobox(
        frame_superior,
        state="readonly",
        textvariable=categoria_filtro,
        width=12,
        style="Categoria.TCombobox",
    )
    combo_categoria.pack(side=tk.LEFT, padx=5)
    atualizar_categorias()

    def carregar_lista_produtos():
        atualizar_categorias()
        """Carrega os produtos do banco de dados conforme o filtro selecionado"""
        # Limpar itens anteriores da tabela
        for item_tabela in tabela_produtos.get_children():
            tabela_produtos.delete(item_tabela)
        
        # Buscar produtos conforme filtro de categoria e tipo
        categoria = categoria_filtro.get()
        tipo_visualizacao = tipo_filtro.get()
        if api_habilitada():
            itens_api = estoque_lista(tipo_visualizacao, categoria)
            lista_produtos = [
                (
                    item["id"],
                    item["nome"],
                    item["categoria"],
                    item["quantidade"],
                    item["estoque_minimo"],
                    item["preco_venda"],
                    item["validade"],
                )
                for item in itens_api
            ]
        else:
            # Conectar ao banco de dados
            conexao_banco = conectar()
            cursor_banco = conexao_banco.cursor()
            where_sql, parametros = montar_filtros_estoque_sql(tipo_visualizacao, categoria)
            consulta = f"""
                SELECT id, nome, categoria, quantidade, estoque_minimo, preco_venda, validade
                FROM produtos
                {where_sql}
                ORDER BY id ASC
            """
            cursor_banco.execute(consulta, parametros)
            lista_produtos = cursor_banco.fetchall()
            conexao_banco.close()
        logger.info(
            "Lista de estoque carregada: tipo='%s', categoria='%s', registros=%s",
            tipo_visualizacao,
            categoria,
            len(lista_produtos),
        )

        # Preencher tabela com os produtos
        if lista_produtos:
            for produto_info in lista_produtos:
                id_produto, nome_produto, categoria_produto, quantidade_atual, quantidade_minima, preco_produto, data_validade = produto_info

                # Definir cor de destaque para estoque baixo
                cor_destaque = "estoque_baixo" if quantidade_atual <= quantidade_minima else "estoque_normal"

                # Formatar quantidade com unidade para carnes, frios, padaria e hortifruti
                if categoria_produto and categoria_produto.lower() in ["carnes", "frios", "padaria", "hortifruti", 'frutas', 'verduras', 'legumes']:
                    quantidade_exibicao = f"{quantidade_atual:.0f} kg"
                    quantidade_minima_exibicao = f"{quantidade_minima:.0f} kg"
                else:
                    quantidade_exibicao = str(quantidade_atual)
                    quantidade_minima_exibicao = str(quantidade_minima)

                # Formatar data para formato brasileiro (MM/YYYY)
                if data_validade:
                    try:
                        partes_data = data_validade.split('-')
                        data_formatada = f"{partes_data[1]}/{partes_data[0]}"
                    except Exception as exc:
                        logger.warning("Falha ao formatar validade '%s': %s", data_validade, exc)
                        data_formatada = data_validade
                else:
                    data_formatada = ""

                # Inserir produto na tabela
                tabela_produtos.insert("", tk.END,
                    values=(id_produto, nome_produto, categoria_produto, quantidade_exibicao, quantidade_minima_exibicao,
                            f"R$ {preco_produto:.2f}", data_formatada),
                    tags=(cor_destaque,))
        else:
            tabela_produtos.insert( "", tk.END, values=("", "Nenhum produto encontrado", "", "", "", "", ""),)

    # Botões de filtro (radio buttons)
    tk.Radiobutton(frame_superior, text="Todos os Produtos", variable=tipo_filtro, value="todos", font=("Segoe UI", 16),
                   command=carregar_lista_produtos).pack(side=tk.LEFT, padx=5)
    tk.Radiobutton(frame_superior, text="Apenas Estoque Baixo", variable=tipo_filtro, value="baixo", font=("Segoe UI", 16),
                   command=carregar_lista_produtos).pack(side=tk.LEFT, padx=5)
    combo_categoria.bind("<<ComboboxSelected>>", lambda e: carregar_lista_produtos())

    # Frame para conter a tabela de produtos
    frame_tabela = tk.Frame(janela_estoque)
    frame_tabela.pack(pady=10, padx=10, fill=tk.BOTH, expand=True)

    # Barra de rolagem vertical
    barra_rolagem = tk.Scrollbar(frame_tabela)
    barra_rolagem.pack(side=tk.RIGHT, fill=tk.Y)

    # Definir colunas da tabela
    colunas_tabela = ("Id", "Nome", "Categoria", "Quantidade", "Estoque Mín.", "Preço", "Validade")
    tabela_produtos = ttk.Treeview(frame_tabela, columns=colunas_tabela, show="headings", 
                                   yscrollcommand=barra_rolagem.set)
    barra_rolagem.config(command=tabela_produtos.yview)

    # Configurar cabeçalhos das colunas
    tabela_produtos.heading("Id", text="ID")
    tabela_produtos.heading("Nome", text="Nome do Produto")
    tabela_produtos.heading("Categoria", text="Categoria")
    tabela_produtos.heading("Quantidade", text="Qtd.")
    tabela_produtos.heading("Estoque Mín.", text="Mín.")
    tabela_produtos.heading("Preço", text="Preço")
    tabela_produtos.heading("Validade", text="Validade")

    # Configurar largura das colunas
    tabela_produtos.column("Id", width=60, minwidth=60, anchor=tk.CENTER, stretch=False)
    tabela_produtos.column("Nome", width=320, minwidth=220, anchor=tk.CENTER, stretch=True)
    tabela_produtos.column("Categoria", width=140,  anchor=tk.CENTER, stretch=False)
    tabela_produtos.column("Quantidade", width=100, minwidth=150, anchor=tk.CENTER, stretch=False)
    tabela_produtos.column("Estoque Mín.", width=100, minwidth=150, anchor=tk.CENTER, stretch=False)
    tabela_produtos.column("Preço", width=110, minwidth=150, anchor=tk.CENTER, stretch=False)
    tabela_produtos.column("Validade", width=110, minwidth=150, anchor=tk.CENTER, stretch=False)

    # Configurar cores para destacar produtos
    tabela_produtos.tag_configure("estoque_baixo", background="#ffcccc")  # Vermelho claro para estoque baixo
    tabela_produtos.tag_configure("estoque_normal", background="#ffffff")  # Branco para estoque normal

    tabela_produtos.pack(fill=tk.BOTH, expand=True)

    # Frame inferior para estatísticas
    frame_informacoes = tk.Frame(janela_estoque)
    frame_informacoes.pack(pady=10, padx=10, fill=tk.X)

    rotulo_estatisticas = tk.Label(frame_informacoes, text="", font=("Segoe UI", 16))
    rotulo_estatisticas.pack()

    def atualizar_estatisticas():
        """Atualiza as estatísticas exibidas na parte inferior da tela"""
        if api_habilitada():
            dados = estoque_estatisticas()
            total_produtos = dados["total_produtos"]
            produtos_estoque_baixo = dados["estoque_baixo"]
            total_itens_estoque = dados["total_itens"]
        else:
            conexao_banco = conectar()
            cursor_banco = conexao_banco.cursor()
            
            # Total de produtos cadastrados
            cursor_banco.execute("SELECT COUNT(*) FROM produtos")
            total_produtos = cursor_banco.fetchone()[0]
            
            # Produtos com estoque baixo
            cursor_banco.execute("SELECT COUNT(*) FROM produtos WHERE quantidade <= estoque_minimo")
            produtos_estoque_baixo = cursor_banco.fetchone()[0]
            
            # Total de itens em estoque (soma de todas as quantidades)
            cursor_banco.execute("SELECT SUM(quantidade) FROM produtos")
            total_itens_estoque = cursor_banco.fetchone()[0] or 0
            conexao_banco.close()
        logger.debug(
            "Estatisticas estoque: total_produtos=%s, estoque_baixo=%s, total_itens=%s",
            total_produtos,
            produtos_estoque_baixo,
            total_itens_estoque,
        )
        
        # Atualizar texto do rótulo
        rotulo_estatisticas.config(
            text=f"Total de produtos: {total_produtos} | "
                 f"Produtos com estoque baixo: {produtos_estoque_baixo} | "
                 f"Total de itens em estoque: {total_itens_estoque}"
        )

    # Carregar dados iniciais
    carregar_lista_produtos()
    atualizar_estatisticas()
    return janela_estoque
