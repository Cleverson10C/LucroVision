from ui_compat import tk
import logging
from relatorios_data import obter_dados_relatorios

logger = logging.getLogger(__name__)


def _formatar_reais(valor):
    return f"R$ {valor:,.2f}".replace(",", "X").replace(".", ",").replace("X", ".")


def _adicionar_linha(lista, texto, tipo="normal"):
    lista.insert(tk.END, texto)
    indice = tk.END
    estilos = {
        "periodo": {"background": "#E8EEF7", "foreground": "#172B4D"},
        "total": {"background": "#E8F3EA", "foreground": "#166534"},
        "normal": {"background": "#FFFFFF", "foreground": "#1F2937"},
        "vazio": {"background": "#FFFFFF", "foreground": "#64748B"},
    }
    lista.itemconfigure(indice, **estilos[tipo])


def tela_relatorios():
    """Cria e exibe a tela de relatórios de lucratividade."""
    logger.info("Tela de relatorios aberta")
    janela_relatorios = tk.Toplevel()
    janela_relatorios.title("Relatórios de Lucratividade")
    janela_relatorios.geometry("900x750")
    janela_relatorios.minsize(900, 600)
    janela_relatorios.configure(bg="#F0F2F5")
    for coluna in range(2):
        janela_relatorios.grid_columnconfigure(coluna, weight=1, uniform="paineis")
    janela_relatorios.grid_rowconfigure(1, weight=1)

    cabecalho = tk.Frame(janela_relatorios, bg="white", corner_radius=14)
    cabecalho.grid(row=0, column=0, columnspan=2, sticky="ew", padx=20, pady=(20, 12))
    tk.Label(
        cabecalho,
        text="Relatórios de Lucratividade",
        font=("Segoe UI", 24, "bold"),
        bg="white",
        fg="#172B4D",
    ).pack(anchor=tk.W, padx=20, pady=(14, 2))
    tk.Label(
        cabecalho,
        text="Acompanhe os lucros por produto, categoria e período.",
        font=("Segoe UI", 15),
        bg="white",
        fg="#64748B",
    ).pack(anchor=tk.W, padx=20, pady=(0, 14))

    area_relatorios = tk.Frame(janela_relatorios, bg="#F0F2F5")
    area_relatorios.grid(row=1, column=0, columnspan=2, sticky="nsew", padx=20, pady=(0, 20))
    for coluna in range(2):
        area_relatorios.grid_columnconfigure(coluna, weight=1, uniform="paineis")
    area_relatorios.grid_rowconfigure(0, weight=1)

    def criar_painel(parent, coluna, titulo, descricao):
        painel = tk.Frame(parent, bg="white", corner_radius=14)
        painel.grid(row=0, column=coluna, sticky="nsew", padx=(0, 8) if coluna == 0 else (8, 0))
        painel.grid_columnconfigure(0, weight=1)
        painel.grid_rowconfigure(2, weight=1)
        tk.Label(painel, text=titulo, font=("Segoe UI", 20, "bold"), bg="white", fg="#172B4D").grid(
            row=0, column=0, sticky=tk.W, padx=18, pady=(16, 2)
        )
        tk.Label(painel, text=descricao, font=("Segoe UI", 14), bg="white", fg="#64748B").grid(
            row=1, column=0, sticky=tk.W, padx=18, pady=(0, 10)
        )
        frame_lista = tk.Frame(painel, bg="white")
        frame_lista.grid(row=2, column=0, sticky="nsew", padx=14, pady=(0, 14))
        frame_lista.grid_columnconfigure(0, weight=1)
        frame_lista.grid_rowconfigure(0, weight=1)
        scrollbar = tk.Scrollbar(frame_lista)
        scrollbar.grid(row=0, column=1, sticky="ns")
        lista = tk.Listbox(
            frame_lista,
            font=("Segoe UI", 16),
            background="#FFFFFF",
            foreground="#1F2937",
            selectbackground="#C7DBF8",
            selectforeground="#172B4D",
            activestyle="none",
            borderwidth=0,
            highlightthickness=0,
            yscrollcommand=scrollbar.set,
        )
        lista.grid(row=0, column=0, sticky="nsew")
        scrollbar.config(command=lista.yview)
        return lista

    lista_lucros_mensais = criar_painel(
        area_relatorios, 0, "Lucro Mensal", "Lucro por produto, agrupado por mês"
    )
    lista_lucros_anuais = criar_painel(
        area_relatorios, 1, "Lucro Anual", "Lucro por categoria, agrupado por ano"
    )

    try:
        dados_relatorio = obter_dados_relatorios()
        resultados_mensais_produtos = dados_relatorio["mensais_produtos"]
        resultados_totais_mensais = dados_relatorio["mensais_totais"]
        resultados_anuais_categorias = dados_relatorio["anuais_categorias"]
        resultados_totais_anuais = dados_relatorio["anuais_totais"]
        logger.info(
            "Relatorio mensal carregado: produtos_mes=%s, totais_mes=%s",
            len(resultados_mensais_produtos),
            len(resultados_totais_mensais),
        )

        totais_por_mes = {mes: lucro for mes, lucro in resultados_totais_mensais}
        mes_anterior = None
        mes_anterior_formatado = ""
        for mes_ano, nome_produto, lucro_produto in resultados_mensais_produtos:
            ano, mes = mes_ano.split("-")
            mes_formatado = f"{mes}/{ano}"
            if mes_ano != mes_anterior:
                if mes_anterior is not None:
                    _adicionar_linha(
                        lista_lucros_mensais,
                        f"TOTAL {mes_anterior_formatado}   {_formatar_reais(totais_por_mes[mes_anterior])}",
                        "total",
                    )
                    _adicionar_linha(lista_lucros_mensais, "")
                _adicionar_linha(lista_lucros_mensais, f"▾  {mes_formatado}", "periodo")
                mes_anterior = mes_ano
                mes_anterior_formatado = mes_formatado
            _adicionar_linha(
                lista_lucros_mensais,
                f"    {nome_produto}   {_formatar_reais(lucro_produto)}",
            )

        if mes_anterior is not None:
            _adicionar_linha(
                lista_lucros_mensais,
                f"TOTAL {mes_anterior_formatado}   {_formatar_reais(totais_por_mes[mes_anterior])}",
                "total",
            )
        elif not resultados_totais_mensais:
            _adicionar_linha(lista_lucros_mensais, "Nenhum lucro mensal registrado.", "vazio")
        else:
            for mes_ano, total in resultados_totais_mensais:
                ano, mes = mes_ano.split("-")
                _adicionar_linha(lista_lucros_mensais, f"▾  {mes}/{ano}", "periodo")
                _adicionar_linha(lista_lucros_mensais, f"TOTAL {mes}/{ano}   {_formatar_reais(total)}", "total")

        logger.info(
            "Relatorio anual carregado: categorias_ano=%s, totais_ano=%s",
            len(resultados_anuais_categorias),
            len(resultados_totais_anuais),
        )
        totais_por_ano = {ano: lucro for ano, lucro in resultados_totais_anuais}
        ano_anterior = None
        for ano, categoria, lucro_categoria in resultados_anuais_categorias:
            if ano != ano_anterior:
                if ano_anterior is not None:
                    _adicionar_linha(
                        lista_lucros_anuais,
                        f"TOTAL {ano_anterior}   {_formatar_reais(totais_por_ano[ano_anterior])}",
                        "total",
                    )
                    _adicionar_linha(lista_lucros_anuais, "")
                _adicionar_linha(lista_lucros_anuais, f"▾  {ano}", "periodo")
                ano_anterior = ano
            _adicionar_linha(
                lista_lucros_anuais,
                f"    {categoria}   {_formatar_reais(lucro_categoria)}",
            )

        if ano_anterior is not None:
            _adicionar_linha(
                lista_lucros_anuais,
                f"TOTAL {ano_anterior}   {_formatar_reais(totais_por_ano[ano_anterior])}",
                "total",
            )
        elif not resultados_totais_anuais:
            _adicionar_linha(lista_lucros_anuais, "Nenhum lucro anual registrado.", "vazio")
        else:
            for ano, total in resultados_totais_anuais:
                _adicionar_linha(lista_lucros_anuais, f"▾  {ano}", "periodo")
                _adicionar_linha(lista_lucros_anuais, f"TOTAL {ano}   {_formatar_reais(total)}", "total")

        logger.info("Montagem dos relatorios concluida")
    except Exception as erro:
        logger.exception("Falha ao montar relatorios")
        _adicionar_linha(lista_lucros_mensais, f"Não foi possível carregar os relatórios: {erro}", "vazio")
        _adicionar_linha(lista_lucros_anuais, f"Não foi possível carregar os relatórios: {erro}", "vazio")

    return janela_relatorios
