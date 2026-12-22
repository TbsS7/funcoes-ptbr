"""Gera o treino sintético (gabaritos variados + ruído de digitação) e filtra tudo por código.

Filtros aplicados a cada exemplo:
  1. chamada canônica e válida (ferramentas.validar_chamada), incluindo dia útil, não feriado, não futuro;
  2. sem duplicata (texto normalizado + data de hoje);
  3. sem vazamento: nenhum texto de treino igual (com dígitos mascarados) ou quase igual (trigramas
     de caracteres, Jaccard >= 0.85) a uma frase do teste, e nenhum CEP/CNPJ do teste reaparece no treino.
"""
import collections
import datetime as dt
import json
import random
import re
import shutil
import unicodedata
from pathlib import Path

import holidays

import ferramentas as F

AQUI = Path(__file__).parent
rnd = random.Random(20261220)
BR = holidays.Brazil()

MESES = ["janeiro", "fevereiro", "março", "abril", "maio", "junho", "julho", "agosto", "setembro", "outubro", "novembro", "dezembro"]
MESES_AB = ["jan", "fev", "mar", "abr", "mai", "jun", "jul", "ago", "set", "out", "nov", "dez"]
UM = dt.timedelta(days=1)


def util(d):
    return d.weekday() < 5 and d not in BR


def dias(a, b):
    d = a
    while d <= b:
        yield d
        d += UM


UTEIS_HOJE = [d for d in dias(dt.date(2025, 1, 2), dt.date(2027, 6, 30)) if util(d)]
UTEIS_ALL = [d for d in dias(dt.date(2019, 1, 2), dt.date(2027, 6, 30)) if util(d)]

# ---------------------------------------------------------------- utilidades de texto
UN = ["zero", "um", "dois", "três", "quatro", "cinco", "seis", "sete", "oito", "nove", "dez", "onze", "doze", "treze",
      "quatorze", "quinze", "dezesseis", "dezessete", "dezoito", "dezenove"]
DZ = ["", "", "vinte", "trinta", "quarenta", "cinquenta", "sessenta", "setenta", "oitenta", "noventa"]


def ate99(n):
    if n < 20:
        return UN[n]
    d, u = divmod(n, 10)
    return DZ[d] + (" e " + UN[u] if u else "")


def ano_extenso(a):  # 2000..2099
    r = a - 2000
    return "dois mil" + ("" if r == 0 else " e " + ate99(r))


def sem_acento(t):
    return "".join(c for c in unicodedata.normalize("NFD", t) if unicodedata.category(c) != "Mn")


def norm(t):
    return re.sub(r"\s+", " ", re.sub(r"[^a-z0-9# ]", " ", sem_acento(t.lower()))).strip()


def mascara(t):
    return re.sub(r"\d", "#", norm(t))


SUBS = [("você", "vc"), ("para", "pra"), ("porque", "pq"), ("quanto", "qnto"), ("está", "tá"), ("estava", "tava"),
        ("cotação", "cotaçao"), ("por favor", "pfv"), ("também", "tb"), ("obrigado", "obg"), ("não", "nao"),
        ("consegue", "consegue"), ("aí", "ai")]
PREF = ["oi, ", "ei, ", "opa, ", "bom dia! ", "boa tarde! ", "boa noite, ", "olá, ", "por favor, ", "fala, "]
SUF = [" por favor", " pfv", " aí", " pra mim", " rapidinho", " obrigado", " valeu"]


def ruido(t):
    if rnd.random() < 0.18:
        t = t.lower()
    for a, b in SUBS:
        if a != b and rnd.random() < 0.10:
            t = re.sub(rf"\b{a}\b", b, t, flags=re.I)
    if rnd.random() < 0.10:
        t = sem_acento(t)
    if rnd.random() < 0.08:  # troca de duas letras vizinhas numa palavra longa, sem tocar em dígitos
        ps = [m for m in re.finditer(r"[A-Za-zÀ-ú]{5,}", t)]
        if ps:
            m = rnd.choice(ps)
            w = list(m.group())
            i = rnd.randrange(1, len(w) - 2)
            w[i], w[i + 1] = w[i + 1], w[i]
            t = t[:m.start()] + "".join(w) + t[m.end():]
    if rnd.random() < 0.12:
        t = rnd.choice(PREF) + (t[0].lower() + t[1:] if t[:2].upper() != t[:2] else t)
    if rnd.random() < 0.10 and not t.endswith("?"):
        t += rnd.choice(SUF)
    if rnd.random() < 0.20:
        t = t.rstrip("?.!")
    return t.strip()


def wchoice(pares):
    return rnd.choices([p[0] for p in pares], weights=[p[1] for p in pares])[0]


# ---------------------------------------------------------------- valores
def cep_valor():
    pre = "".join(rnd.choice("0123456789") for _ in range(5))
    suf = "000" if rnd.random() < 0.4 else "".join(rnd.choice("0123456789") for _ in range(3))
    return pre + suf


def cep_fmt(c):
    f = wchoice([("h", .55), ("d", .20), ("s", .09), ("p", .10), ("hs", .06)])
    return {"h": f"{c[:5]}-{c[5:]}", "d": c, "s": f"{c[:5]} {c[5:]}", "p": f"{c[:2]}.{c[2:5]}-{c[5:]}",
            "hs": f"{c[:5]} - {c[5:]}"}[f], f


def cnpj_dv(base):
    def dv(b, pesos):
        r = sum(int(d) * p for d, p in zip(b, pesos)) % 11
        return "0" if r < 2 else str(11 - r)
    p1 = [5, 4, 3, 2, 9, 8, 7, 6, 5, 4, 3, 2]
    d1 = dv(base, p1)
    d2 = dv(base + d1, [6] + p1)
    return base + d1 + d2


def cnpj_valor():
    while True:
        raiz = "".join(rnd.choice("0123456789") for _ in range(8))
        filial = "0001" if rnd.random() < 0.85 else f"{rnd.randint(2, 40):04d}"
        c = cnpj_dv(raiz + filial)
        if F.cnpj_valido(c):
            return c


def cnpj_fmt(c):
    f = wchoice([("full", .58), ("d", .18), ("sp", .06), ("nodots", .09), ("nodash", .09)])
    return {"full": f"{c[:2]}.{c[2:5]}.{c[5:8]}/{c[8:12]}-{c[12:]}", "d": c,
            "sp": f"{c[:2]} {c[2:5]} {c[5:8]} {c[8:12]} {c[12:]}", "nodots": f"{c[:8]}/{c[8:12]}-{c[12:]}",
            "nodash": f"{c[:2]}.{c[2:5]}.{c[5:8]}/{c[8:]}"}[f], f


def cnpj_parcial(s):
    out = ""
    for i, ch in enumerate(s):
        out += ch
        if i in (1, 4):
            out += "."
        if i == 7:
            out += "/"
        if i == 11:
            out += "-"
    return out.rstrip("./-")


# ---------------------------------------------------------------- moedas
MOEDAS_TXT = {
    "USD": [("o", "dólar"), ("o", "dolar"), ("o", "dólar americano"), ("o", "dólar dos EUA"), ("o", "USD")],
    "EUR": [("o", "euro"), ("o", "euro"), ("o", "EUR")],
    "GBP": [("a", "libra"), ("a", "libra esterlina"), ("a", "libra"), ("a", "GBP")],
    "JPY": [("o", "iene"), ("o", "yen"), ("o", "iene"), ("o", "JPY")],
    "CHF": [("o", "franco suíço"), ("o", "franco suico"), ("o", "CHF")],
    "CAD": [("o", "dólar canadense"), ("o", "dolar canadense"), ("o", "CAD")],
    "AUD": [("o", "dólar australiano"), ("o", "dolar australiano"), ("o", "AUD")],
    "DKK": [("a", "coroa dinamarquesa"), ("a", "coroa dinamarquesa"), ("a", "DKK")],
    "NOK": [("a", "coroa norueguesa"), ("a", "coroa norueguesa"), ("a", "NOK")],
    "SEK": [("a", "coroa sueca"), ("a", "coroa sueca"), ("a", "SEK")],
}
PESO_MOEDA = [("USD", 30), ("EUR", 22), ("GBP", 10), ("JPY", 8), ("CHF", 7), ("CAD", 7), ("AUD", 6), ("DKK", 3), ("NOK", 3), ("SEK", 4)]
NAO_SUPORTADAS = [("o", "bitcoin"), ("o", "peso argentino"), ("o", "yuan"), ("o", "rublo"), ("o", "peso mexicano"),
                  ("o", "won sul-coreano"), ("a", "rupia indiana"), ("a", "lira turca"), ("o", "rand sul-africano"),
                  ("o", "dólar neozelandês"), ("o", "dólar de Hong Kong"), ("o", "peso chileno"), ("o", "ethereum"),
                  ("o", "dólar singapuriano"), ("o", "peso uruguaio"), ("o", "guarani paraguaio"), ("o", "dirham")]


def formas_moeda(art, nome):
    de = ("do " if art == "o" else "da ") + nome
    return {"M": f"{art} {nome}", "Md": de, "Mb": nome}


def moeda_sorteada():
    cod = rnd.choices([p[0] for p in PESO_MOEDA], weights=[p[1] for p in PESO_MOEDA])[0]
    art, nome = rnd.choice(MOEDAS_TXT[cod])
    return cod, formas_moeda(art, nome)


# ---------------------------------------------------------------- datas
def render_abs(d):
    r = rnd.random()
    mes = MESES[d.month - 1]
    dia = "1º" if d.day == 1 and rnd.random() < .5 else str(d.day)
    if r < .30:
        return f"{d.day:02d}/{d.month:02d}/{d.year}"
    if r < .38:
        return f"{d.day}/{d.month}/{d.year}"
    if r < .62:
        return f"{dia} de {mes} de {d.year}"
    if r < .66:
        return f"{d.day:02d}-{d.month:02d}-{d.year}"
    if r < .68:
        return f"{d.day:02d}.{d.month:02d}.{d.year}"
    if r < .78:
        return d.isoformat()
    if r < .82:
        return f"{d.day} de {MESES_AB[d.month - 1]} de {d.year}"
    return f"{d.day:02d}/{d.month:02d}/{d.year}"


PREP = [("em", .35), ("dia", .2), ("no dia", .2), ("de", .15), ("do dia", .10)]

NEUTRO = ["cotação {Md} {D}", "qual a cotação {Md} {D}?", "me diz {M} {D}", "{Mb} {D}", "preciso saber {M} {D}",
          "pode me passar a cotação {Md} {D}?", "consulta {M} {D} pra mim", "cotação {Md} {D}, por favor", "quero ver {M} {D}",
          "me fala {M} {D}", "qual o valor {Md} {D}?", "preciso do valor {Md} {D} pra fazer uma conta",
          "cotação ptax {Md} {D}", "só preciso da cotação {Md} {D}", "me ajuda com a cotação {Md} {D}",
          "pesquisa {M} {D}", "vê pra mim {M} {D}"]
PASSADO = ["quanto estava {M} {D}?", "quanto valia {M} {D}?", "qual era a cotação {Md} {D}?", "quanto fechou {M} {D}?",
           "como estava {M} {D}?", "quanto tava {M} {D}?", "qual foi a cotação {Md} {D}?", "quanto custava {M} {D}?",
           "preciso do valor {Md} {D} pra nota fiscal", "preciso da cotação {Md} {D} pro fechamento do mês"]
PRESENTE = ["quanto está {M} {D}?", "quanto vale {M} {D}?", "como está {M} {D}?", "a quanto está {M} {D}?", "quanto tá {M} {D}?"]


def amostra_data(hoje):
    r = rnd.random()
    if r < .13 and util(hoje - UM):
        return "ontem", hoje - UM, rnd.choice(["ontem", "ontem", "de ontem"])
    if r < .30:
        return "hoje", hoje, rnd.choice(["hoje", "hoje", "de hoje", "agora"])
    if r < .36:
        cand = [d for d in dias(dt.date(hoje.year, 1, 2), hoje) if util(d)]
        if cand:
            d = rnd.choice(cand)
            forma = f"{d.day} de {MESES[d.month - 1]}" if rnd.random() < .6 else f"{d.day:02d}/{d.month:02d}"
            return "sem_ano", d, f"{wchoice(PREP)} {forma}"
    ate = [d for d in UTEIS_ALL if d <= hoje]
    d = rnd.choice(ate[-500:]) if rnd.random() < .7 else rnd.choice(ate)
    return "abs", d, f"{wchoice(PREP)} {render_abs(d)}"


def ex_cambio():
    hoje = rnd.choice(UTEIS_HOJE)
    cod, M = moeda_sorteada()
    kind, d, D = amostra_data(hoje)
    frames = NEUTRO + (PRESENTE if kind == "hoje" else PASSADO)
    if D == "agora":
        frames = [f for f in frames if "estava" not in f and "tava" not in f]
    texto = rnd.choice(frames).format(D=D, **M)
    return hoje, texto, ("cotacao_cambio", {"moeda": cod, "data": d.isoformat()})


# ---------------------------------------------------------------- CEP / CNPJ / feriados
CEP_FRAMES = ["consulta o CEP {c}", "qual o endereço do CEP {c}?", "me diz de onde é o cep {c}", "cep {c}", "cep {c}, onde fica?",
              "preciso saber a rua do cep {c}", "pode buscar o endereço do CEP {c}?", "qual cidade tem o CEP {c}?",
              "qual bairro é o cep {c}", "pesquisa o cep {c}", "olha o cep {c} pra mim", "me ajuda a achar o endereço do CEP {c}",
              "to mandando uma encomenda pro cep {c}, onde fica isso", "vc consegue olhar o cep {c}?", "endereço do CEP {c}",
              "descobre pra mim o logradouro do CEP {c}", "confirma o endereço do cep {c}", "qual o logradouro do cep {c}?",
              "faz uma busca pelo CEP {c}", "cep {c} - qual a cidade e o estado?", "O CEP {c} pertence a qual cidade?",
              "o entregador me passou o CEP {c}, confere pra mim", "preciso conferir esse CEP: {c}", "cep: {c}",
              "meu cliente informou o cep {c}, qual o endereço?", "qual é a rua do CEP {c}?", "ve aí o cep {c}",
              "me mostra o endereço desse cep: {c}"]
CEP_BARE = ["onde fica o {c}?", "endereço de {c}", "qual a rua de {c}?"]  # só com hífen

CNPJ_FRAMES = ["consulta o CNPJ {c}", "quem é a empresa do cnpj {c}?", "dados do CNPJ {c}", "pesquisa o cnpj {c} pra mim",
               "cnpj {c}, qual a razão social?", "me diz a situação cadastral do CNPJ {c}", "qual empresa é o CNPJ {c}",
               "pode consultar o CNPJ: {c}?", "ve o cnpj {c}", "CNPJ {c} está ativo?", "empresa de cnpj {c}, qual o endereço?",
               "me traz os dados do cnpj {c}", "o fornecedor passou o CNPJ {c}, confere pra mim", "preciso validar esse cnpj: {c}",
               "qual o nome fantasia do CNPJ {c}?", "esse CNPJ {c} existe mesmo?", "cadastro do cnpj {c}", "cnpj: {c}",
               "olha o cnpj {c} pra mim", "me ajuda com o cnpj {c}", "cnpj {c}", "o cliente mandou o CNPJ {c}, qual a empresa?",
               "qual a data de abertura da empresa de CNPJ {c}?", "vê pra mim quem é o {c} (CNPJ)"]
CNPJ_BARE = ["consulta o {c}", "dados da empresa {c}", "quero ver o cadastro do {c}", "qual a razão social de {c}?", "busca a empresa {c}"]  # só formato completo

FERIADO_NOMES = ["Tiradentes", "Independência", "Proclamação da República", "Dia do Trabalho", "Natal", "Ano Novo",
                 "Finados", "Nossa Senhora Aparecida", "Consciência Negra"]
FER_ANO = ["feriados de {a}", "quais são os feriados de {a}?", "lista os feriados nacionais de {a}", "tem feriado em {a}?",
           "me mostra os feriados de {a}", "calendário de feriados {a}", "quantos feriados nacionais tem em {a}?",
           "feriados nacionais {a}", "feriados {a}", "me passa os feriados do ano de {a}", "quais feriados caem em {a}?",
           "preciso dos feriados de {a} pra planejar as férias", "quais os feriados nacionais em {a}?", "feriados em {a}, por favor",
           "quero ver o calendário de feriados de {a}", "tem algum feriado prolongado em {a}?"]
FER_NOME = ["quando cai o carnaval em {a}?", "em que dia cai a sexta-feira santa em {a}?", "que dia é corpus christi em {a}?",
            "quando é a páscoa em {a}?", "quando cai o feriado de {f} em {a}?", "{f} cai em que dia em {a}?",
            "quando é o {f} de {a}?", "tem feriado de {f} em {a}?"]
FER_MES = ["tem feriado nacional em {m} de {a}?", "quais feriados caem em {m} de {a}?", "algum feriado em {m} de {a}?"]
FER_REL = {0: ["feriados desse ano", "feriados deste ano", "quais os feriados do ano atual?", "tem feriado nacional esse ano?",
               "me mostra os feriados do ano corrente"],
           1: ["feriados do ano que vem", "quais os feriados do próximo ano?", "tem feriado no ano que vem?",
               "o ano que vem tem muito feriado?", "feriados do ano seguinte"],
           -1: ["feriados do ano passado", "quais foram os feriados do ano passado?", "tem feriado no ano passado?"],
           -2: ["feriados do ano retrasado", "quais foram os feriados de dois anos atrás?"]}


def ano_sorteado():
    r = rnd.random()
    if r < .75:
        return rnd.randint(2018, 2035)
    if r < .93:
        return rnd.randint(2000, 2060)
    return rnd.randint(1900, 2199)


def ex_cep():
    hoje = rnd.choice(UTEIS_HOJE)
    c = cep_valor()
    s, f = cep_fmt(c)
    if f == "h" and rnd.random() < .06:
        t = rnd.choice(CEP_BARE).format(c=s)
    else:
        t = rnd.choice(CEP_FRAMES).format(c=s)
    return hoje, t, ("consultar_cep", {"cep": c})


def ex_cnpj():
    hoje = rnd.choice(UTEIS_HOJE)
    c = cnpj_valor()
    s, f = cnpj_fmt(c)
    if f == "full" and rnd.random() < .15:
        t = rnd.choice(CNPJ_BARE).format(c=s)
    else:
        t = rnd.choice(CNPJ_FRAMES).format(c=s)
    return hoje, t, ("consultar_cnpj", {"cnpj": c})


def ex_feriados():
    hoje = rnd.choice(UTEIS_HOJE)
    r = rnd.random()
    if r < .18:
        delta = wchoice([(0, .4), (1, .3), (-1, .22), (-2, .08)])
        return hoje, rnd.choice(FER_REL[delta]), ("listar_feriados", {"ano": hoje.year + delta})
    a = ano_sorteado()
    a_txt = str(a)
    if 2000 <= a <= 2099 and rnd.random() < .10:
        a_txt = ano_extenso(a)
    q = rnd.random()
    if q < .60:
        t = rnd.choice(FER_ANO).format(a=a_txt)
    elif q < .88:
        t = rnd.choice(FER_NOME).format(a=a_txt, f=rnd.choice(FERIADO_NOMES))
    else:
        t = rnd.choice(FER_MES).format(a=a_txt, m=rnd.choice(MESES))
    return hoje, t, ("listar_feriados", {"ano": a})


# ---------------------------------------------------------------- NÃO CHAMAR
SAUDACOES = [("Oi", "Oi! Tudo bem por aqui. "), ("Olá", "Olá! "), ("Bom dia", "Bom dia! "), ("Boa tarde", "Boa tarde! "),
             ("Boa noite", "Boa noite! "), ("E aí", "E aí! "), ("Opa", "Opa! "), ("Oie", "Oi! ")]
FIM_SAUDACAO = "Posso consultar CEP, CNPJ, cotação de moedas e feriados nacionais. O que você precisa?"
SAUD_EXTRA = ["", ", tudo bem?", ", tudo certo?", ", como vai?", "!", ", td bem?"]

CONVERSA = [
    ("agradecimento", ["obrigado", "valeu", "muito obrigado", "obrigada", "brigadão", "valeu demais", "agradeço"],
     "De nada! Se precisar de mais alguma consulta, é só pedir."),
    ("despedida", ["tchau", "até mais", "até logo", "falou, até amanhã", "flw", "então tá, tchau"],
     "Até mais! Quando precisar, é só chamar."),
    ("identidade", ["quem é você?", "o que você faz?", "como você pode me ajudar?", "o que você sabe fazer?", "pra que você serve?"],
     "Sou um assistente que consulta dados públicos do Brasil: endereço por CEP, dados de empresas por CNPJ, cotação de moedas do Banco Central e feriados nacionais."),
    ("cnpj_sigla", ["o que significa a sigla CNPJ?", "cnpj significa o quê?", "o que quer dizer CNPJ?"],
     "CNPJ é o Cadastro Nacional da Pessoa Jurídica: um número de 14 dígitos que identifica cada empresa na Receita Federal."),
    ("cep_uso", ["pra que serve o CEP?", "qual a função do CEP?", "pra que existe o cep?"],
     "O CEP (Código de Endereçamento Postal) tem 8 dígitos e identifica uma região ou logradouro, o que facilita a entrega de correspondências e encomendas."),
    ("cep_digitos", ["quantos dígitos tem um CEP?", "um cep tem quantos números?"],
     "O CEP tem 8 dígitos, geralmente escritos no formato 00000-000."),
    ("cnpj_digitos", ["quantos dígitos tem um CNPJ?", "um cnpj tem quantos números?"],
     "O CNPJ tem 14 dígitos, normalmente escritos no formato 00.000.000/0000-00."),
    ("cpf_cnpj", ["qual a diferença entre CPF e CNPJ?", "cpf e cnpj são a mesma coisa?"],
     "O CPF identifica pessoas físicas e tem 11 dígitos. O CNPJ identifica pessoas jurídicas, ou seja, empresas, e tem 14 dígitos."),
    ("ptax", ["o que é PTAX?", "o que significa ptax?", "explica a taxa ptax"],
     "A PTAX é a taxa de câmbio média calculada pelo Banco Central a partir de consultas a instituições financeiras ao longo do dia. Serve de referência para muitos contratos."),
    ("cambio", ["o que é câmbio?", "o que é taxa de câmbio?", "me explica o que é câmbio"],
     "Câmbio é a troca de uma moeda por outra. A taxa de câmbio é o preço de uma moeda expresso em outra."),
    ("prolongado", ["o que é um feriado prolongado?", "o que é feriadão?"],
     "É quando um feriado cai perto do fim de semana e forma uma sequência de dias sem trabalho, como um feriado numa sexta ou numa segunda-feira."),
    ("ponto_facultativo", ["qual a diferença entre feriado e ponto facultativo?", "o que é ponto facultativo?"],
     "Feriado é uma data prevista em lei, com folga garantida. Ponto facultativo é decidido pelo órgão ou pela empresa e não é feriado oficial."),
    ("selic", ["o que é a Selic?", "o que significa selic?"],
     "A Selic é a taxa básica de juros da economia brasileira, definida pelo Copom, do Banco Central."),
    ("inflacao", ["o que é inflação?", "me explica inflação"],
     "Inflação é o aumento generalizado e contínuo dos preços, que reduz o poder de compra do dinheiro."),
    ("mei_abrir", ["como abrir um MEI?", "como me cadastro como MEI?"],
     "O cadastro do MEI é gratuito e feito pelo Portal do Empreendedor, em gov.br/mei. Você precisa de uma conta gov.br e dos seus dados pessoais."),
    ("mei_oque", ["o que é MEI?", "mei significa o quê?"],
     "MEI é o Microempreendedor Individual: uma modalidade de empresa para quem fatura até um limite anual e paga um valor mensal fixo de impostos."),
    ("razao_social", ["o que é razão social?", "qual a diferença entre razão social e nome fantasia?"],
     "A razão social é o nome oficial da empresa, registrado nos documentos legais. O nome fantasia é o nome comercial usado com o público."),
    ("dv_cnpj", ["como funciona o dígito verificador do CNPJ?", "pra que servem os dois últimos números do cnpj?"],
     "Os dois últimos dígitos são calculados a partir dos 12 primeiros, com pesos e o resto da divisão por 11. Servem para detectar erros de digitação."),
    ("bacen", ["o que é o Banco Central?", "pra que serve o banco central?"],
     "O Banco Central é a autoridade monetária do Brasil: cuida da política de juros e de câmbio e supervisiona o sistema financeiro."),
    ("converter", ["como converter dólar em real?", "como faço pra converter euro em reais?"],
     "Multiplique o valor na moeda estrangeira pela cotação. Por exemplo, 10 dólares com cotação de R$ 5,00 dão R$ 50,00. Se quiser, consulto a cotação de uma data."),
    ("cap_br", ["qual a capital do Brasil?", "a capital do brasil é qual?"], "A capital do Brasil é Brasília."),
    ("cap_ar", ["qual a capital da Argentina?"], "A capital da Argentina é Buenos Aires."),
    ("cap_it", ["qual a capital da Itália?"], "A capital da Itália é Roma."),
    ("cap_al", ["qual a capital da Alemanha?"], "A capital da Alemanha é Berlim."),
    ("cap_jp", ["qual a capital do Japão?"], "A capital do Japão é Tóquio."),
    ("cap_pt", ["qual a capital de Portugal?"], "A capital de Portugal é Lisboa."),
    ("maior_pais", ["qual o maior país do mundo?"], "O maior país do mundo em área é a Rússia."),
    ("estados", ["quantos estados tem o Brasil?"], "O Brasil tem 26 estados e o Distrito Federal."),
    ("planeta", ["qual o maior planeta do sistema solar?"], "O maior planeta do sistema solar é Júpiter."),
    ("domcasmurro", ["quem escreveu Dom Casmurro?"], "Dom Casmurro foi escrito por Machado de Assis."),
    ("conta1", ["quanto é 15 vezes 4?"], "15 vezes 4 é 60."),
    ("conta2", ["quanto é 2 + 2?", "quanto dá 2 mais 2?"], "2 + 2 é 4."),
    ("oceano", ["qual o maior oceano do mundo?"], "O maior oceano é o Pacífico."),
    ("moeda_jp", ["qual a moeda do Japão?"], "A moeda do Japão é o iene."),
    ("moeda_br", ["qual a moeda do Brasil?"], "A moeda do Brasil é o real."),
    ("egito", ["em que continente fica o Egito?"], "O Egito fica na África."),
    ("bissexto", ["quantos dias tem um ano bissexto?"], "Um ano bissexto tem 366 dias."),
    ("rio", ["qual o rio mais extenso do Brasil?"], "O rio mais extenso do Brasil é o Amazonas."),
    ("tempo", ["como está o tempo hoje?", "vai chover amanhã?", "qual a temperatura agora em São Paulo?"],
     "Não tenho acesso à previsão do tempo. Posso consultar CEP, CNPJ, cotação de moedas e feriados nacionais."),
    ("gasolina", ["qual o preço da gasolina hoje?", "quanto tá a gasolina?"],
     "Não consigo consultar o preço de combustíveis. Posso consultar CEP, CNPJ, cotação de moedas e feriados nacionais."),
    ("acoes", ["quanto está a ação da Petrobras?", "qual o preço da ação do Itaú?"],
     "Não consigo consultar preços de ações. Posso consultar a cotação de moedas, como dólar, euro e libra, em uma data."),
    ("jogo", ["qual foi o resultado do jogo de ontem?", "quem ganhou o jogo?"],
     "Não tenho acesso a resultados esportivos. Posso consultar CEP, CNPJ, cotação de moedas e feriados nacionais."),
    ("saldo", ["qual o saldo da minha conta?", "me mostra o extrato do meu banco"],
     "Não tenho acesso a contas bancárias. Posso consultar CEP, CNPJ, cotação de moedas e feriados nacionais."),
    ("cep_reverso", ["me manda o CEP da minha rua", "qual o CEP da Avenida Paulista?", "qual é o cep da rua XV de Novembro em Curitiba?",
                     "descobre o cep da praça da Sé"],
     "Eu consulto o endereço a partir do CEP, mas não busco o CEP a partir do endereço. Se você me enviar o CEP, eu consulto."),
    ("cnpj_nome", ["qual o CNPJ do Itaú?", "me acha o CNPJ da Ambev", "preciso do cnpj da padaria do bairro", "qual o cnpj da Magazine Luiza?"],
     "Eu consulto os dados de uma empresa a partir do número do CNPJ, mas não busco o CNPJ pelo nome. Se você me enviar o número, eu consulto."),
    ("piada", ["me conta uma piada", "conta uma piada curta"],
     "Por que o livro de matemática ficou triste? Porque tinha muitos problemas."),
    ("poema", ["escreve um poema curto sobre a chuva", "faz uma poesia de duas linhas sobre o mar"],
     "A chuva bate na janela,\ne o mundo fica mais calmo."),
    ("filme", ["me recomenda um filme", "qual filme brasileiro eu devo assistir?"],
     "Uma boa sugestão é Cidade de Deus, de 2002, um clássico do cinema brasileiro."),
    ("livro", ["me recomenda um livro"], "Dom Casmurro, de Machado de Assis, é um clássico da literatura brasileira."),
    ("traducao1", ["traduz 'obrigado' pro inglês", "como se diz obrigado em inglês?"], "'Obrigado' em inglês é 'thank you'."),
    ("traducao2", ["como se diz boa noite em inglês?"],
     "'Boa noite' é 'good evening' quando você chega e 'good night' quando se despede."),
    ("brigadeiro", ["como faz brigadeiro?", "receita de brigadeiro"],
     "Misture 1 lata de leite condensado, 1 colher de manteiga e 4 colheres de chocolate em pó. Cozinhe mexendo até desgrudar do fundo da panela, deixe esfriar e enrole."),
    ("investir", ["devo comprar dólar agora?", "o dólar vai subir?", "vale a pena comprar euro?"],
     "Não posso prever o câmbio nem dar recomendação de investimento. Posso consultar a cotação de uma moeda em uma data específica."),
    ("luz", ["quanto tempo a luz do Sol leva pra chegar à Terra?"], "A luz do Sol leva cerca de 8 minutos para chegar à Terra."),
]

PEDIR_CEP = ["Claro! Qual é o CEP que você quer consultar? Envie os 8 dígitos.", "Pode me enviar o CEP, com os 8 dígitos? Assim consulto o endereço.",
             "Preciso do número do CEP para consultar. Qual é?"]
PEDIR_CNPJ = ["Claro! Qual é o CNPJ da empresa? Envie os 14 dígitos.", "Pode me enviar o CNPJ, com os 14 dígitos? Assim consulto os dados.",
              "Preciso do número do CNPJ para consultar. Qual é?"]
CEP_AUSENTE = ["consulta um CEP pra mim", "preciso do endereço de um CEP", "me ajuda a consultar um cep", "busca o endereço de um cep",
               "quero consultar um CEP", "olha um cep pra mim", "pode consultar o CEP?", "consulta o cep", "preciso do endereço desse cep",
               "faz uma busca por cep"]
CEP_ANTERIOR = ["qual o endereço do cep que te mandei antes?", "confere aquele cep que falei", "olha o cep que passei há pouco"]
CNPJ_AUSENTE = ["consulta um CNPJ pra mim", "olha o CNPJ de uma empresa aí", "quero consultar um cnpj", "pesquisa o cnpj de uma empresa",
                "consulta o cnpj", "pode consultar o CNPJ?", "preciso dos dados de um CNPJ", "me ajuda a consultar um cnpj"]
CNPJ_ANTERIOR = ["olha o CNPJ daquela empresa aí", "consulta o cnpj que te passei", "confere o cnpj do fornecedor que falei"]


def ex_conversa():
    hoje = rnd.choice(UTEIS_HOJE)
    if rnd.random() < .10:
        s, r = rnd.choice(SAUDACOES)
        t = s + rnd.choice(SAUD_EXTRA)
        return hoje, t, ("conversa", r + FIM_SAUDACAO)
    _, prompts, resp = rnd.choice(CONVERSA)
    return hoje, rnd.choice(prompts), ("conversa", resp)


def ex_falta():
    hoje = rnd.choice(UTEIS_HOJE)
    r = rnd.random()
    if r < .22:
        return hoje, rnd.choice(CEP_AUSENTE), ("falta_dado", rnd.choice(PEDIR_CEP))
    if r < .30:
        return hoje, rnd.choice(CEP_ANTERIOR), ("falta_dado", "Não encontrei nenhum CEP nesta conversa. Pode enviá-lo de novo?")
    if r < .52:
        return hoje, rnd.choice(CNPJ_AUSENTE), ("falta_dado", rnd.choice(PEDIR_CNPJ))
    if r < .60:
        return hoje, rnd.choice(CNPJ_ANTERIOR), ("falta_dado", "Não encontrei nenhum CNPJ nesta conversa. Pode enviá-lo de novo?")
    moedas_op = "USD, EUR, GBP, JPY, CHF, CAD, AUD, DKK, NOK e SEK"
    if r < .80:  # falta a moeda
        kind, d, D = amostra_data(hoje)
        if kind == "hoje":
            D = "hoje"
        frames = ["qual a cotação {D}?", "preciso da cotação {D}", "me vê a cotação {D}", "quanto estava a moeda {D}?",
                  "qual era a cotação do câmbio {D}?", "cotação da moeda {D}"]
        if kind == "hoje":
            frames = [f for f in frames if "estava" not in f and "era" not in f]
        return hoje, rnd.choice(frames).format(D=D), ("falta_dado", f"De qual moeda você quer a cotação? Posso consultar {moedas_op}.")
    cod, M = moeda_sorteada()  # falta a data (pergunta no passado, sem data)
    frames = ["quanto estava {M}?", "quanto valia {M}?", "qual era a cotação {Md}?", "como estava {M}?", "quanto tava {M}?",
              "qual foi a cotação {Md}?"]
    return hoje, rnd.choice(frames).format(**M), ("falta_dado", f"Para qual data você quer a cotação {M['Md']}? Pode ser hoje, ontem ou uma data específica.")


def ex_invalido():
    hoje = rnd.choice(UTEIS_HOJE)
    r = rnd.random()
    if r < .24:  # CEP com quantidade errada de dígitos
        n = rnd.choice([3, 4, 5, 6, 7, 7, 9, 10])
        s = "".join(rnd.choice("0123456789") for _ in range(n))
        s_fmt = f"{s[:5]}-{s[5:]}" if n > 5 and rnd.random() < .5 else s
        t = rnd.choice(CEP_FRAMES).format(c=s_fmt)
        return hoje, t, ("dado_invalido", f"O CEP precisa ter 8 dígitos, e o que você enviou tem {n}. Pode conferir e enviar de novo?")
    if r < .46:  # CNPJ com quantidade errada de dígitos
        n = rnd.choice([8, 9, 10, 11, 12, 13, 13, 15, 16])
        base = cnpj_valor() + "".join(rnd.choice("0123456789") for _ in range(2))
        s = base[:n]
        s_fmt = cnpj_parcial(s) if n <= 14 and rnd.random() < .6 else s
        t = rnd.choice(CNPJ_FRAMES).format(c=s_fmt)
        return hoje, t, ("dado_invalido", f"Esse CNPJ tem {n} dígitos, mas o CNPJ precisa ter 14. Pode conferir e enviar de novo?")
    if r < .66:  # moeda não suportada
        art, nome = rnd.choice(NAO_SUPORTADAS)
        M = formas_moeda(art, nome)
        kind, d, D = amostra_data(hoje)
        frames = NEUTRO + (PRESENTE if kind == "hoje" else PASSADO)
        t = rnd.choice(frames).format(D=D, **M)
        return hoje, t, ("dado_invalido", f"Não consigo consultar {M['M']}. As moedas disponíveis são USD, EUR, GBP, JPY, CHF, CAD, AUD, DKK, NOK e SEK.")
    if r < .82:  # data que não existe
        dia, mes, ano = rnd.choice([(31, 2, None), (30, 2, None), (31, 4, None), (31, 6, None), (31, 9, None), (31, 11, None),
                                    (29, 2, "nb"), (32, 1, None), (15, 13, None), (0, 5, None), (45, 3, None)])
        if ano == "nb":
            ano = rnd.choice([2021, 2022, 2023, 2025, 2026, 2027])
        else:
            ano = rnd.randint(2020, 2026)
        txt = f"{dia:02d}/{mes:02d}/{ano}"
        cod, M = moeda_sorteada()
        D = f"{wchoice(PREP)} {txt}"
        t = rnd.choice(NEUTRO + PASSADO).format(D=D, **M)
        return hoje, t, ("dado_invalido", f"A data {txt} não existe no calendário. Pode conferir e me enviar uma data válida?")
    if r < .92:  # data futura
        cod, M = moeda_sorteada()
        if rnd.random() < .4:
            t = rnd.choice(["cotação {Md} de amanhã", "quanto vai estar {M} amanhã?", "qual a cotação {Md} amanhã?", "{Mb} de amanhã"]).format(**M)
            alvo = "amanhã"
        else:
            fut = hoje + dt.timedelta(days=rnd.randint(5, 400))
            alvo = fut.strftime("%d/%m/%Y")
            t = rnd.choice(NEUTRO).format(D=f"{wchoice(PREP)} {alvo}", **M)
        return hoje, t, ("dado_invalido", f"Ainda não existe cotação para {alvo}, porque a data é posterior a hoje ({hoje.strftime('%d/%m/%Y')}). Posso consultar uma data até hoje.")
    a = rnd.choice([rnd.randint(1000, 1899), rnd.randint(2200, 3000)])  # ano fora do intervalo
    t = rnd.choice(FER_ANO).format(a=a)
    return hoje, t, ("dado_invalido", "Só consigo listar feriados de anos entre 1900 e 2199. Pode me informar um ano nesse intervalo?")


# ---------------------------------------------------------------- montagem
def monta(hoje, texto, rotulo, schemas):
    msgs = [{"role": "system", "content": F.SISTEMA.format(hoje=hoje.isoformat())}, {"role": "user", "content": texto}]
    if isinstance(rotulo[0], str) and rotulo[0] in F.NOMES:
        msgs.append({"role": "assistant", "tool_calls": [{"type": "function", "function": {"name": rotulo[0], "arguments": rotulo[1]}}]})
        cat = {"consultar_cep": "cep", "consultar_cnpj": "cnpj", "cotacao_cambio": "cambio", "listar_feriados": "feriados"}[rotulo[0]]
    else:
        cat = rotulo[0]
        msgs.append({"role": "assistant", "content": rotulo[1]})
    return {"messages": msgs, "tools": schemas, "categoria": cat, "hoje": hoje.isoformat()}


def trigramas(t):
    t = f"  {mascara(t)}  "
    return {t[i:i + 3] for i in range(len(t) - 2)}


def jaccard(a, b):
    return len(a & b) / len(a | b) if a and b else 0.0


def main():
    schemas = json.loads((AQUI / "ferramentas.json").read_text(encoding="utf-8"))
    teste = [json.loads(l) for l in open(AQUI / "teste_rascunho.jsonl", encoding="utf-8")]
    shutil.copy(AQUI / "teste_rascunho.jsonl", AQUI / "teste.jsonl")  # versão aprovada pelo Theo em 20/12/2026
    t_mask = {mascara(e["messages"][1]["content"]) for e in teste}
    t_tri = [trigramas(e["messages"][1]["content"]) for e in teste]
    t_valores = set()
    for e in teste:
        a = e["messages"][2]
        if "tool_calls" in a:
            t_valores |= {str(v) for v in a["tool_calls"][0]["function"]["arguments"].values()}

    alvo = {"cep": 300, "cnpj": 300, "cambio": 360, "feriados": 260, "conversa": 220, "falta_dado": 110, "dado_invalido": 140}
    gens = {"cep": ex_cep, "cnpj": ex_cnpj, "cambio": ex_cambio, "feriados": ex_feriados, "conversa": ex_conversa,
            "falta_dado": ex_falta, "dado_invalido": ex_invalido}
    saida, vistos = [], set()
    rejeitados = collections.Counter()
    for cat, n in alvo.items():
        feitos, tentativas = 0, 0
        while feitos < n and tentativas < n * 60:
            tentativas += 1
            hoje, texto, rotulo = gens[cat]()
            texto = ruido(texto)
            chave = (norm(texto), hoje.isoformat())
            if chave in vistos:
                rejeitados["duplicata"] += 1
                continue
            if rotulo[0] in F.NOMES:
                erros = F.validar_chamada(rotulo[0], rotulo[1], hoje.isoformat())
                if erros:
                    rejeitados["chamada_invalida"] += 1
                    continue
                if any(str(v) in t_valores for v in rotulo[1].values() if cat in ("cep", "cnpj")):
                    rejeitados["valor_do_teste"] += 1
                    continue
            if mascara(texto) in t_mask:
                rejeitados["vazamento_exato"] += 1
                continue
            tri = trigramas(texto)
            if any(jaccard(tri, x) >= 0.85 for x in t_tri):
                rejeitados["vazamento_quase"] += 1
                continue
            vistos.add(chave)
            saida.append(monta(hoje, texto, rotulo, schemas))
            feitos += 1
        if feitos < n:
            print(f"AVISO: {cat} só chegou a {feitos}/{n}")
    rnd.shuffle(saida)
    with open(AQUI / "treino.jsonl", "w", encoding="utf-8") as f:
        for e in saida:
            f.write(json.dumps(e, ensure_ascii=False) + "\n")

    cont = collections.Counter(e["categoria"] for e in saida)
    nao = sum(cont[c] for c in ("conversa", "falta_dado", "dado_invalido"))
    stats = {"total": len(saida), "por_categoria": dict(cont), "sem_chamada": nao, "pct_sem_chamada": round(nao / len(saida), 3),
             "rejeitados": dict(rejeitados)}
    (AQUI / "estatisticas_treino.json").write_text(json.dumps(stats, ensure_ascii=False, indent=1), encoding="utf-8")
    print(json.dumps(stats, ensure_ascii=False, indent=1))

    # 10 exemplos sorteados (2 de chamada de cada tipo + 2 de não-chamar) para o Theo revisar
    amostra, vistos_cat = [], collections.Counter()
    for e in saida:
        c = e["categoria"]
        lim = 2 if c in ("cep", "cnpj", "cambio", "feriados") else 1
        if vistos_cat[c] < lim and len(amostra) < 10:
            amostra.append(e)
            vistos_cat[c] += 1
    linhas = []
    for i, e in enumerate(amostra, 1):
        a = e["messages"][2]
        if "tool_calls" in a:
            fn = a["tool_calls"][0]["function"]
            resp = f"{fn['name']}({', '.join(f'{k}={v!r}' for k, v in fn['arguments'].items())})"
        else:
            resp = f"[texto] {a['content']}"
        linhas.append(f"{i}. (hoje={e['hoje']}) {e['messages'][1]['content']}\n   → {resp}")
    (AQUI / "amostra_10.md").write_text("\n".join(linhas), encoding="utf-8")


if __name__ == "__main__":
    main()
