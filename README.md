# 📦 LucroVision

<p align="center">
  <a href="docs/images/lucrovision.webp"><img src="docs/images/lucrovision.webp" alt="Painel administrativo do LucroVision com indicadores de estoque" width="47%"></a>
  <a href="docs/images/lucrovision-venda.webp"><img src="docs/images/lucrovision-venda.webp" alt="Tela de vendas do LucroVision com quatro produtos adicionados" width="47%"></a>
</p>

![Python](https://img.shields.io/badge/Python-3776AB?style=for-the-badge&logo=python&logoColor=white)
![CustomTkinter](https://img.shields.io/badge/CustomTkinter-527866?style=for-the-badge)
![FastAPI](https://img.shields.io/badge/FastAPI-00796B?style=for-the-badge&logo=fastapi&logoColor=white)
![SQLite](https://img.shields.io/badge/SQLite-003B57?style=for-the-badge&logo=sqlite&logoColor=white)

## 📋 Sobre o projeto

O **LucroVision** é um sistema desktop para lojas que precisam registrar vendas no caixa e acompanhar o estoque na administração. Os dois perfis podem trabalhar com a mesma base na rede local.

### Como funciona na prática

1. Na administração, cadastre produtos, preços e estoques mínimos. O painel mostra itens com estoque baixo, produtos próximos do vencimento e indicadores de vendas.
2. No caixa, adicione os produtos e registre a forma de pagamento. Ao concluir a venda, o sistema valida os itens, atualiza o estoque e mantém os preços e as quantidades daquele atendimento no histórico.

### Como o projeto é construído

A interface usa CustomTkinter, o banco é SQLite e uma API FastAPI liga o caixa ao servidor. O registro da venda e a baixa de estoque são feitos na mesma transação.

## ✨ Funcionalidades

- Interface desktop com tema claro, controles arredondados e tabelas formatadas.
- Login com senhas protegidas por PBKDF2-SHA256 e migração de senhas antigas no primeiro acesso.
- Perfis `admin` e `caixa`, validados também pela API.
- Cadastro e atualização de produtos, código de barras, validade e média ponderada de custo/preço.
- Nomes de produtos normalizados com capitalização de frase (por exemplo, `coca-cola` vira `Coca-cola`).
- Formulário de cadastro de produtos em duas colunas, com placeholders de exemplo e alinhado ao visual das demais janelas.
- Estoque baixo, dashboard, itens mais vendidos, produtos próximos do vencimento e relatórios de lucratividade.
- Vendas com múltiplos produtos, leitor de código de barras e baixa de estoque.
- Registro transacional da venda, com validação de estoque, pagamento, operador e preços/custos preservados no momento da operação.
- Rejeição de preço desatualizado e chave de idempotência para evitar divergência de valores ou duplicidade em uma requisição repetida.
- Histórico administrativo paginado com consulta dos itens, valores, forma de pagamento e operador de cada venda.
- Quantidades fracionadas em quilogramas para Carnes, Frios, Padaria, Hortifruti, Frutas, Verduras e Legumes.
- API central para compartilhar dados entre computadores na rede local.
- Cópia de segurança consistente do banco, automática a cada 24 horas.

## 🛠️ Tecnologias

- Python 3.10 ou superior
- CustomTkinter 6.0.0 e Tkinter/Tcl-Tk
- SQLite
- FastAPI, Uvicorn e Pydantic
- Requests e Pillow
- cx_Freeze para gerar executáveis Windows

## ⚙️ Instalação para desenvolvimento

No Windows, abra o PowerShell na pasta do projeto:

```powershell
python -m venv venv
.\venv\Scripts\Activate.ps1
python -m pip install -r requirements.txt
```

Inicie o aplicativo:

```powershell
python main.py
```

No primeiro acesso local, escolha **Criar administrador** para configurar a conta inicial. Depois do login, o aplicativo direciona cada perfil automaticamente: `admin` abre o dashboard e `caixa` abre a tela de registro de vendas. Sem configurar a API, os dados ficam no banco SQLite local deste computador.

## Operação em dois computadores

O computador do administrador também hospeda a API e o banco central. Os computadores devem estar na mesma rede local.

### Computador servidor/administrador

Inicie a API em um terminal e mantenha-o aberto:

```powershell
.\venv\Scripts\Activate.ps1
python -m uvicorn api_server:app --host 0.0.0.0 --port 8000
```

Consulte o IPv4 do computador com `ipconfig`. Em outro terminal, inicie o painel apontando para esse IP:

```powershell
.\venv\Scripts\Activate.ps1
$env:LUCROVISOR_API_URL = "http://192.168.0.10:8000"
python main.py
```

Troque `192.168.0.10` pelo IPv4 real. No primeiro acesso à base central, crie o administrador pela tela de login. O `main.py` pode ser usado por ambos os perfis: após autenticar, `admin` abre o dashboard e `caixa` abre diretamente a tela de vendas.

### Computador caixa

Instale o projeto e as dependências, ou use o executável do caixa. Configure o mesmo endereço do servidor:

```powershell
.\venv\Scripts\Activate.ps1
$env:LUCROVISOR_API_URL = "http://192.168.0.10:8000"
python caixa_main.py
```

O `caixa_main.py` é a entrada dedicada ao caixa: solicita login pela API e abre a tela de vendas. Ele exige `LUCROVISOR_API_URL`; para usar a entrada geral com direcionamento automático por perfil, execute `python main.py` no lugar dele. No painel administrativo, abra **Usuários** para cadastrar funcionários com perfil `caixa` ou outros administradores.

| Perfil | Permissões |
|---|---|
| `admin` | Dashboard, cadastro de produtos, estoque, relatórios, usuários e vendas |
| `caixa` | Consultar produtos disponíveis e registrar vendas |

A sessão precisa ser iniciada novamente depois que a API reiniciar. A API usa HTTP sem criptografia: restrinja a porta 8000 à rede privada da loja e não a encaminhe para a internet.

## Banco de dados e backups

O arquivo principal chama-se `comercio.db`.

- Ao executar scripts Python, fica na pasta do projeto.
- No executável, fica em `%LOCALAPPDATA%\LucroVisor\comercio.db`.
- `LUCROVISOR_DB_PATH` permite definir outro caminho.

Antes de migrar o banco, o LucroVision cria um snapshot SQLite consistente em `backups\comercio-AAAAMMDD-HHMMSS-ffffff.sqlite3` (`ffffff` representa microssegundos). O backup automático também cria uma cópia ao iniciar e a cada 24 horas; arquivos com mais de 30 dias são removidos. Mantenha cópias periódicas em outro disco ou computador.

As tabelas são criadas e migradas na inicialização. Em bancos existentes sem perfil de usuário, a migração atribui `admin` ao usuário mais antigo e `caixa` aos demais. O histórico antigo de vendas é preservado e importado: cada linha antiga vira uma venda legada individual. Como o formato anterior não guardava operador, pagamento nem preços da época, esses registros aparecem como **Histórico legado** e usam preço/custo atuais do produto como estimativa; relatórios novos usam snapshots reais. Faça uma cópia externa do banco antes da primeira atualização.

## 🧪 Testes

Execute os testes automatizados na pasta do projeto:

```powershell
python -m pytest -q
```

Os testes cobrem login, filtros de estoque, relatórios, migração do histórico legado, snapshots de preços e categorias, preços desatualizados, idempotência, validação de estoque, rollback transacional, paginação e registro pela API.

## Executáveis

Gere o executável administrativo:

```powershell
python setup.py build
```

Gere o executável de vendas:

```powershell
python setup_caixa.py build
```

O build inclui CustomTkinter e os arquivos de tema necessários. Para o caixa, ajuste o IP no arquivo `iniciar_caixa.bat` antes de distribuir.

## 🗂️ Estrutura do projeto

```text
LucroVision/
├── main.py              # Inicializa a aplicação com login e direcionamento por perfil
├── caixa_main.py        # Inicia o caixa com login pela API
├── login.py             # Interface de autenticação do sistema
├── ui_compat.py         # Tema e adaptação dos widgets CustomTkinter
├── dashboard.py         # Painel administrativo e indicadores
├── cadastro_produto.py  # Interface de cadastro e edição de produtos
├── vendas.py            # Interface de registro de vendas
├── vendas_service.py    # Validação e gravação da venda com baixa de estoque
├── estoque.py           # Consulta e filtros de estoque
├── relatorios.py        # Interface dos relatórios de lucratividade
├── relatorios_data.py   # Consulta e consolidação dos dados dos relatórios
├── historico_vendas.py  # Consulta administrativa do histórico de vendas
├── api_server.py        # API FastAPI para o servidor da loja
├── api_client.py        # Cliente HTTP usado pelas aplicações desktop
├── database.py          # Banco SQLite, migrações e backups
├── security.py          # Hash e validação de senhas
├── licenses/            # Avisos de licenças de terceiros
├── tests/               # Testes de estoque, login, relatórios e vendas
├── requirements.txt     # Dependências Python
└── README.md            # Documentação do projeto
```

## 📄 Licenças de terceiros

CustomTkinter é distribuído sob licença MIT. A licença e o aviso de copyright estão em [`licenses/customtkinter-MIT.txt`](licenses/customtkinter-MIT.txt) e devem acompanhar as distribuições do software. Consulte também as licenças das demais dependências incluídas no executável.

## 👨‍💻 Desenvolvedor

**Cleverson dos Passos**

[![GitHub](https://img.shields.io/badge/GitHub-Cleverson10C-24292F?style=for-the-badge&logo=github&logoColor=white)](https://github.com/Cleverson10C)
[![Portfólio](https://img.shields.io/badge/Portf%C3%B3lio-www.cleversondev.com.br-0F766E?style=for-the-badge)](https://www.cleversondev.com.br/)
[![LinkedIn](https://img.shields.io/badge/LinkedIn-Cleverson%20dos%20Passos-0A66C2?style=for-the-badge)](https://www.linkedin.com/in/cleverson-dos-passos/)
