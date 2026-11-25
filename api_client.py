import logging
import os
from typing import Any, Dict, List
import requests

logger = logging.getLogger(__name__)
_access_token = ""
_perfil = ""
_usuario = ""

def perfil_atual() -> str:
    return _perfil


def usuario_atual() -> str:
    return _usuario

def encerrar_sessao() -> None:
    global _access_token, _perfil, _usuario
    if _access_token:
        try:
            _request("POST", "/auth/logout")
        except requests.RequestException:
            logger.warning("Não foi possível revogar a sessão no servidor")
    _access_token = ""
    _perfil = ""
    _usuario = ""

def api_url() -> str:
    return os.environ.get("LUCROVISOR_API_URL", "").strip().rstrip("/")

def api_habilitada() -> bool:
    return bool(api_url())

def _request(method: str, path: str, *, params=None, json=None, timeout: int = 8) -> Dict[str, Any]:
    base = api_url()
    if not base:
        raise RuntimeError("LUCROVISOR_API_URL não configurada")

    url = f"{base}{path}"
    logger.debug("API request %s %s", method, url)
    headers = {"Authorization": f"Bearer {_access_token}"} if _access_token else None
    resposta = requests.request(method, url, params=params, json=json, headers=headers, timeout=timeout)
    resposta.raise_for_status()
    return resposta.json()

def login(usuario: str, senha: str) -> bool:
    global _access_token, _perfil, _usuario
    data = _request("POST", "/auth/login", json={"usuario": usuario, "senha": senha})
    if data.get("autenticado"):
        _access_token = data.get("access_token", "")
        _perfil = data.get("perfil", "caixa")
        _usuario = usuario
        return True
    _access_token = ""
    _perfil = ""
    _usuario = ""
    return False

def cadastrar_usuario(usuario: str, senha: str, perfil: str = "caixa") -> None:
    _request("POST", "/auth/register", json={"usuario": usuario, "senha": senha, "perfil": perfil})

def bootstrap_necessario() -> bool:
    return bool(_request("GET", "/auth/bootstrap-status").get("necessario"))

def dashboard_dados() -> Dict[str, Any]:
    return _request("GET", "/dashboard")

def produtos_disponiveis(filtro: str = "") -> List[Dict[str, Any]]:
    data = _request("GET", "/produtos/disponiveis", params={"filtro": filtro})
    return data.get("itens", [])


def produto_por_codigo(codigo: str) -> Dict[str, Any] | None:
    data = _request("GET", f"/produtos/codigo/{codigo}")
    return data.get("item")


def registrar_venda(
    itens: List[Dict[str, Any]], forma_pagamento: str, chave_idempotencia: str
) -> Dict[str, Any]:
    return _request(
        "POST",
        "/vendas",
        json={
            "itens": itens,
            "forma_pagamento": forma_pagamento,
            "chave_idempotencia": chave_idempotencia,
        },
    )


def historico_vendas(limite: int = 100, deslocamento: int = 0) -> Dict[str, Any]:
    return _request(
        "GET", "/vendas", params={"limite": limite, "deslocamento": deslocamento}
    )


def detalhes_venda(venda_id: int) -> Dict[str, Any]:
    return _request("GET", f"/vendas/{venda_id}")

def salvar_produto(payload: Dict[str, Any]) -> Dict[str, Any]:
    return _request("POST", "/produtos/salvar", json=payload)

def estoque_categorias() -> List[str]:
    data = _request("GET", "/estoque/categorias")
    return data.get("categorias", [])

def estoque_lista(tipo: str, categoria: str) -> List[Dict[str, Any]]:
    data = _request("GET", "/estoque", params={"tipo": tipo, "categoria": categoria})
    return data.get("itens", [])

def estoque_estatisticas() -> Dict[str, Any]:
    return _request("GET", "/estoque/estatisticas")

def relatorios_dados() -> Dict[str, Any]:
    return _request("GET", "/relatorios")
