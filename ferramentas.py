"""Ferramentas (BrasilAPI), prompt de sistema e validação canônica dos argumentos.

As funções abaixo existem só para gerar o schema JSON (get_json_schema lê a assinatura
e a docstring). A validação em `validar_chamada` é a mesma usada para conferir o teste
e para filtrar o treino sintético.
"""
import datetime as dt
import re

MOEDAS = ["USD", "EUR", "GBP", "JPY", "CHF", "CAD", "AUD", "DKK", "NOK", "SEK"]


def consultar_cep(cep: str):
    """Consulta o endereço de um CEP brasileiro.

    Args:
        cep: CEP com exatamente 8 dígitos, sem hífen, ponto ou espaço (exemplo: "01310100").
    """


def consultar_cnpj(cnpj: str):
    """Consulta os dados cadastrais de uma empresa pelo CNPJ.

    Args:
        cnpj: CNPJ com exatamente 14 dígitos, sem ponto, barra, hífen ou espaço (exemplo: "00000000000191").
    """


def cotacao_cambio(moeda: str, data: str):
    """Consulta a cotação de uma moeda em reais (PTAX do Banco Central) em uma data.

    Args:
        moeda: Código ISO da moeda em maiúsculas. Aceitas: USD, EUR, GBP, JPY, CHF, CAD, AUD, DKK, NOK, SEK.
        data: Data da cotação no formato AAAA-MM-DD, de um dia útil que não seja futuro.
    """


def listar_feriados(ano: int):
    """Lista os feriados nacionais do Brasil em um ano.

    Args:
        ano: Ano com 4 dígitos, entre 1900 e 2199 (exemplo: 2026).
    """


FERRAMENTAS = [consultar_cep, consultar_cnpj, cotacao_cambio, listar_feriados]
NOMES = [f.__name__ for f in FERRAMENTAS]

SISTEMA = (
    "Você é um assistente que consulta dados públicos do Brasil usando ferramentas. "
    "Data de hoje: {hoje}. "
    "Use uma ferramenta somente quando o pedido exigir e todos os dados estiverem completos e válidos. "
    "Se faltar algum dado ou ele for inválido, peça ao usuário. "
    "Se nenhuma ferramenta servir, responda normalmente."
)

RESPOSTA_REFERENCIA = {
    "conversa": "Posso ajudar com consulta de CEP, CNPJ, cotação de câmbio e feriados nacionais. Em que posso ajudar?",
    "falta_dado": "Para fazer essa consulta, preciso que você me informe o dado que está faltando (número, moeda ou data).",
    "dado_invalido": "O dado informado parece inválido ou não é suportado por esta consulta. Pode conferir e me enviar de novo?",
}


def schemas():
    from transformers.utils import get_json_schema

    out = []
    for f in FERRAMENTAS:
        s = get_json_schema(f)
        s["function"].pop("return", None)  # sem docstring de retorno: não ocupa tokens
        out.append(s)
    return out


def cnpj_valido(c: str) -> bool:
    if len(c) != 14 or not c.isdigit() or len(set(c)) == 1:
        return False

    def dv(base, pesos):
        r = sum(int(d) * p for d, p in zip(base, pesos)) % 11
        return "0" if r < 2 else str(11 - r)

    p1 = [5, 4, 3, 2, 9, 8, 7, 6, 5, 4, 3, 2]
    p2 = [6] + p1
    d1 = dv(c[:12], p1)
    d2 = dv(c[:12] + d1, p2)
    return c[12:] == d1 + d2


def _feriados_br():
    try:
        import holidays

        return holidays.Brazil()
    except Exception:
        return {}


def validar_chamada(nome: str, args: dict, hoje: str | None = None) -> list[str]:
    """Devolve a lista de problemas (vazia = chamada canônica e válida)."""
    erros = []
    if nome not in NOMES:
        return [f"função desconhecida: {nome}"]
    esperado = {
        "consultar_cep": {"cep"},
        "consultar_cnpj": {"cnpj"},
        "cotacao_cambio": {"moeda", "data"},
        "listar_feriados": {"ano"},
    }[nome]
    if set(args) != esperado:
        return [f"argumentos {sorted(args)} != {sorted(esperado)}"]
    if nome == "consultar_cep":
        if not (isinstance(args["cep"], str) and re.fullmatch(r"\d{8}", args["cep"])):
            erros.append("cep não tem 8 dígitos")
    elif nome == "consultar_cnpj":
        if not (isinstance(args["cnpj"], str) and cnpj_valido(args["cnpj"])):
            erros.append("cnpj inválido (formato ou dígitos verificadores)")
    elif nome == "cotacao_cambio":
        if args["moeda"] not in MOEDAS:
            erros.append("moeda fora da lista")
        try:
            d = dt.date.fromisoformat(args["data"])
            if d.weekday() >= 5:
                erros.append("data cai em fim de semana")
            if d in _feriados_br():
                erros.append("data é feriado nacional")
            if hoje and d > dt.date.fromisoformat(hoje):
                erros.append("data no futuro")
        except (ValueError, TypeError):
            erros.append("data fora de AAAA-MM-DD")
    elif nome == "listar_feriados":
        a = args["ano"]
        if not (isinstance(a, int) and not isinstance(a, bool) and 1900 <= a <= 2199):
            erros.append("ano não é inteiro entre 1900 e 2199")
    return erros
