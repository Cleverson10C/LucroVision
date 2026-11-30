from ui_compat import tk
from tkinter import messagebox
from database import conectar, normalizar_nome_produto
import logging
from api_client import api_habilitada, salvar_produto as api_salvar_produto

logger = logging.getLogger(__name__)

def tela_cadastro():
    """Cria e exibe a tela de cadastro de produtos"""
    logger.info("Tela de cadastro de produto aberta")

    def normalizar_categoria(categoria_texto):
        """Padroniza categoria para evitar duplicidade por maiúscula/minúscula."""
        categoria_limpa = " ".join(categoria_texto.strip().split())
        return categoria_limpa.title()
    
    def converter_valor_monetario(valor_texto):
        """Converte string para float, aceitando vírgula ou ponto como separador decimal"""
        return float(valor_texto.replace(',', '.'))
    
    def converter_data_para_banco(data_texto):
        """Converte data de MM/YYYY para YYYY-MM (formato do banco)"""
        data_limpa = data_texto.strip()
        if not data_limpa:
            return ""
        
        # Aceitar tanto MM/YYYY quanto MM-YYYY
        if '/' in data_limpa:
            partes = data_limpa.split('/')
        elif '-' in data_limpa:
            partes = data_limpa.split('-')
        else:
            logger.warning("Formato de data invalido recebido: %s", data_limpa)
            raise ValueError("Formato de data inválido")
        
        if len(partes) != 2:
            logger.warning("Data com partes invalidas: %s", data_limpa)
            raise ValueError("Data deve ter mês e ano")
        
        mes, ano = partes
        
        # Validar valores
        if len(mes) != 2 or len(ano) != 4:
            logger.warning("Data fora do padrao MM/YYYY: %s", data_limpa)
            raise ValueError("Data deve estar no formato MM/YYYY")
        
        mes_int = int(mes)
        ano_int = int(ano)
        
        if mes_int < 1 or mes_int > 12:
            logger.warning("Mes invalido na data: %s", data_limpa)
            raise ValueError("Mês inválido (1-12)")
        if ano_int < 2000 or ano_int > 2100:
            logger.warning("Ano invalido na data: %s", data_limpa)
            raise ValueError("Ano inválido")
        
        # Retornar no formato YYYY-MM (sem dia)
        return f"{ano}-{mes}"
    
    def salvar_produto():
        """Valida e salva o produto no banco de dados"""
        try:
            # Converter valores monetários com tratamento de vírgula
            preco_custo_produto = converter_valor_monetario(campo_preco_custo.get())
            preco_venda_produto = converter_valor_monetario(campo_preco_venda.get())
            categoria_digitada = campo_categoria.get().strip().lower()
            usa_peso = categoria_digitada in {"carnes", "frios", "padaria", "hortifruti", "frutas", "verduras", "legumes"}
            converter_quantidade = (lambda texto: float(texto.replace(",", "."))) if usa_peso else int
            quantidade_produto = converter_quantidade(campo_quantidade.get().strip())
            estoque_minimo_produto = converter_quantidade(campo_estoque_minimo.get().strip())
            
            # Validações de campos obrigatórios
            nome_produto = normalizar_nome_produto(campo_nome.get())
            if not nome_produto:
                logger.warning("Cadastro de produto falhou: nome obrigatorio vazio")
                messagebox.showerror("Erro", "O nome do produto é obrigatório!")
                return
            
            # Validações de valores
            if preco_custo_produto <= 0 or preco_venda_produto <= 0:
                logger.warning("Cadastro de produto falhou: preco invalido para '%s'", nome_produto)
                messagebox.showerror("Erro", "Os preços devem ser maiores que zero!")
                return
            
            if quantidade_produto < 0 or estoque_minimo_produto < 0:
                logger.warning("Cadastro de produto falhou: quantidade negativa para '%s'", nome_produto)
                messagebox.showerror("Erro", "As quantidades não podem ser negativas!")
                return
            
            # Converter e validar data
            try:
                data_validade_convertida = converter_data_para_banco(campo_validade.get())
            except ValueError as erro_data:
                logger.warning("Cadastro de produto falhou: validade invalida para '%s' (%s)", nome_produto, erro_data)
                messagebox.showerror("Erro", f"Data de validade inválida: {str(erro_data)}\nUse o formato MM/YYYY (ex: 12/2026)")
                return
            
            # Preparar dados para inserção
            categoria_produto = normalizar_categoria(campo_categoria.get())
            codigo_barras_informado = campo_codigo_barras.get().strip()
            # Em SQLite, UNIQUE permite vários NULL, mas não permite vários "".
            # Por isso, quando o campo está vazio, salvamos como NULL.
            codigo_barras_produto = codigo_barras_informado if codigo_barras_informado else None
            dados_produto = (
                nome_produto,
                codigo_barras_produto,
                categoria_produto,
                preco_custo_produto,
                preco_venda_produto,
                quantidade_produto,
                estoque_minimo_produto,
                data_validade_convertida
            )

            if api_habilitada():
                payload = {
                    "nome": nome_produto,
                    "codigo_barras": codigo_barras_produto,
                    "categoria": categoria_produto,
                    "preco_custo": preco_custo_produto,
                    "preco_venda": preco_venda_produto,
                    "quantidade": quantidade_produto,
                    "estoque_minimo": estoque_minimo_produto,
                    "validade": data_validade_convertida,
                }
                logger.info("Enviando cadastro/atualizacao de produto '%s' para API", nome_produto)
                resposta = api_salvar_produto(payload)
                if resposta.get("resultado") == "atualizado":
                    messagebox.showinfo("Sucesso", f"Produto atualizado! Categoria definida como '{categoria_produto}'. Quantidade somada ao estoque. Preço de venda e custo ajustados pela média ponderada.")
                else:
                    messagebox.showinfo("Sucesso", "Produto cadastrado com sucesso!")
            else:
                # Inserir ou atualizar no banco de dados
                conexao_banco = conectar()
                cursor_banco = conexao_banco.cursor()

                try:
                    logger.info("Tentando inserir produto '%s' (categoria='%s')", nome_produto, categoria_produto)
                    cursor_banco.execute("""
                        INSERT INTO produtos (nome, codigo_barras, categoria, preco_custo, preco_venda, quantidade, estoque_minimo, validade)
                        VALUES (?, ?, ?, ?, ?, ?, ?, ?)
                    """, dados_produto)
                    logger.info("Produto '%s' cadastrado com sucesso", nome_produto)
                    messagebox.showinfo("Sucesso", "Produto cadastrado com sucesso!")
                except Exception as e:
                    if "UNIQUE constraint failed: produtos.codigo_barras" in str(e):
                        logger.warning("Cadastro de produto falhou: codigo de barras duplicado para '%s'", nome_produto)
                        messagebox.showerror("Erro", "Código de barras já cadastrado para outro produto.")
                    elif "UNIQUE constraint failed" in str(e):
                        # Buscar dados atuais do produto
                        cursor_banco.execute("SELECT quantidade, preco_venda, preco_custo FROM produtos WHERE nome=?", (nome_produto,))
                        atual = cursor_banco.fetchone()
                        qtd_atual = atual[0] if atual else 0
                        preco_venda_atual = atual[1] if atual else 0.0
                        preco_custo_atual = atual[2] if atual else 0.0
                        # Calcular preço médio ponderado
                        novo_preco_venda = ((qtd_atual * preco_venda_atual) + (quantidade_produto * preco_venda_produto)) / (qtd_atual + quantidade_produto)
                        novo_preco_custo = ((qtd_atual * preco_custo_atual) + (quantidade_produto * preco_custo_produto)) / (qtd_atual + quantidade_produto)
                        # Atualiza o produto existente e a categoria
                        cursor_banco.execute("""
                            UPDATE produtos
                            SET categoria=?,
                                codigo_barras=COALESCE(?, codigo_barras),
                                preco_custo=?,
                                preco_venda=?,
                                quantidade=quantidade+?,
                                estoque_minimo=?,
                                validade=?
                            WHERE nome=?
                        """, (
                            categoria_produto,
                            codigo_barras_produto,
                            novo_preco_custo,
                            novo_preco_venda,
                            quantidade_produto,
                            estoque_minimo_produto,
                            data_validade_convertida,
                            nome_produto
                        ))
                        logger.info("Produto '%s' atualizado por media ponderada e soma de estoque", nome_produto)
                        messagebox.showinfo("Sucesso", f"Produto atualizado! Categoria definida como '{categoria_produto}'. Quantidade somada ao estoque. Preço de venda e custo ajustados pela média ponderada.")
                    else:
                        logger.exception("Erro inesperado ao salvar produto '%s': %s", nome_produto, e)
                        messagebox.showerror("Erro", f"Erro ao cadastrar produto: {str(e)}")
                conexao_banco.commit()
                conexao_banco.close()
            janela_cadastro.destroy()
            
        except ValueError:
            logger.warning("Cadastro de produto falhou: valores numericos invalidos")
            messagebox.showerror("Erro", "Valores numéricos inválidos! Verifique os campos de preço e quantidade.")
    janela_cadastro = tk.Toplevel()
    janela_cadastro.title("Cadastro de Produto")
    janela_cadastro.geometry("920x700")
    janela_cadastro.minsize(760, 700)
    janela_cadastro.configure(bg="#f0f0f0")

    frame_cabecalho = tk.Frame(janela_cadastro, bg="#f0f0f0")
    frame_cabecalho.pack(fill=tk.X, padx=32, pady=(22, 12))
    tk.Label(
        frame_cabecalho,
        text="CATÁLOGO DE PRODUTOS",
        font=("Segoe UI", 12, "bold"),
        bg="#f0f0f0",
        fg="#2563eb",
    ).pack(anchor=tk.W)
    tk.Label(
        frame_cabecalho,
        text="Cadastro de produto",
        font=("Segoe UI", 25, "bold"),
        bg="#f0f0f0",
        fg="#1f2937",
    ).pack(anchor=tk.W, pady=(2, 2))
    tk.Label(
        frame_cabecalho,
        text="Preencha os dados do produto e do estoque inicial.",
        font=("Segoe UI", 13),
        bg="#f0f0f0",
        fg="#64748b",
    ).pack(anchor=tk.W)

    frame_formulario = tk.Frame(janela_cadastro, bg="#FFFFFF", corner_radius=18)
    frame_formulario.pack(fill=tk.BOTH, expand=True, padx=32, pady=8)
    frame_formulario.grid_columnconfigure(0, weight=1, uniform="campos")
    frame_formulario.grid_columnconfigure(1, weight=1, uniform="campos")
    
    # Definir campos do formulário
    campos_formulario = [
        ("Nome do produto", "campo_nome", 0, 0, 2, "Ex.: Arroz tipo 1"),
        ("Categoria", "campo_categoria", 2, 0, 1, "Ex.: Mercearia ou Carnes"),
        ("Código de barras", "campo_codigo_barras", 2, 1, 1, "Opcional: digite ou leia o código"),
        ("Preço de custo (R$)", "campo_preco_custo", 4, 0, 1, "Ex.: 18,50"),
        ("Preço de venda (R$)", "campo_preco_venda", 4, 1, 1, "Ex.: 24,90"),
        ("Quantidade inicial", "campo_quantidade", 6, 0, 1, "Ex.: 10 unidades ou 0,350 kg"),
        ("Estoque mínimo", "campo_estoque_minimo", 6, 1, 1, "Ex.: 2 unidades ou 0,500 kg"),
        ("Validade (MM/AAAA)", "campo_validade", 8, 0, 1, "Opcional: 12/2027"),
    ]

    # Criar campos de entrada
    campos_entrada = {}
    labels_campos = {}
    for rotulo_campo, nome_variavel, linha, coluna, coluna_span, placeholder in campos_formulario:
        labels_campos[nome_variavel] = tk.Label(
            frame_formulario,
            text=rotulo_campo,
            font=("Segoe UI", 13, "bold"),
            bg="#FFFFFF",
            fg="#334155",
        )
        labels_campos[nome_variavel].grid(
            row=linha,
            column=coluna,
            columnspan=coluna_span,
            sticky=tk.W,
            padx=(24, 14),
            pady=(14, 4),
        )
        campos_entrada[nome_variavel] = tk.Entry(
            frame_formulario,
            width=360,
            height=42,
            font=("Segoe UI", 14),
            placeholder_text=placeholder,
        )
        campos_entrada[nome_variavel].grid(
            row=linha + 1,
            column=coluna,
            columnspan=coluna_span,
            sticky="ew",
            padx=(24, 14),
            pady=(0, 4),
        )

    
    # Atribuir campos a variáveis específicas
    campo_nome = campos_entrada["campo_nome"]
    campo_categoria = campos_entrada["campo_categoria"]
    campo_codigo_barras = campos_entrada["campo_codigo_barras"]
    campo_preco_custo = campos_entrada["campo_preco_custo"]
    campo_preco_venda = campos_entrada["campo_preco_venda"]
    campo_quantidade = campos_entrada["campo_quantidade"]
    campo_estoque_minimo = campos_entrada["campo_estoque_minimo"]
    campo_validade = campos_entrada["campo_validade"]

    # Label de exemplo para categorias em kg
    label_kg_exemplo = tk.Label(
        frame_formulario,
        text="Informe o peso em quilogramas (ex.: 0,350).",
        font=("Segoe UI", 12, "italic"),
        bg="#FFFFFF",
        fg="#64748b",
    )
    label_kg_exemplo.grid(row=9, column=1, sticky=tk.W, padx=(14, 24), pady=(0, 4))
    label_kg_exemplo.grid_remove()

    def ao_mudar_categoria(event): 
        categoria = campo_categoria.get().strip().lower()
        categorias_kg = ["carnes", "frios", "padaria", "hortifruti"]
        if categoria in categorias_kg:
            label_kg_exemplo.grid()
            labels_campos["campo_quantidade"].configure(text="Peso inicial (kg)")
        else:
            label_kg_exemplo.grid_remove()
            labels_campos["campo_quantidade"].configure(text="Quantidade inicial")

    campo_categoria.bind("<FocusOut>", ao_mudar_categoria)
    campo_categoria.bind("<KeyRelease>", ao_mudar_categoria)

    frame_acoes = tk.Frame(janela_cadastro, bg="#f0f0f0")
    frame_acoes.pack(fill=tk.X, padx=32, pady=(10, 22))
    tk.Button(
        frame_acoes,
        text="Cancelar",
        command=janela_cadastro.destroy,
        bg="#e2e8f0",
        fg="#334155",
        font=("Segoe UI", 15, "bold"),
        width=180,
        height=52,
        corner_radius=12,
        hover_color="#cbd5e1",
    ).pack(side=tk.RIGHT, padx=(10, 0))
    tk.Button(
        frame_acoes,
        text="Salvar produto",
        command=salvar_produto,
        bg="#15803d",
        fg="white",
        font=("Segoe UI", 15, "bold"),
        width=200,
        height=52,
        corner_radius=12,
        hover_color="#166534",
    ).pack(side=tk.RIGHT)
    return janela_cadastro
