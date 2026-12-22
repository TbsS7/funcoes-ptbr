"""r02: acrescenta ao treino da r01 exemplos de dado inválido, falta de dado e pares de contraste (dado válido de forma parecida).

Só os dados mudam. Os 1.690 exemplos da r01 ficam como estão (copiados para treino_r01.jsonl) e os novos passam pelos
mesmos filtros: chamada canônica (ferramentas.validar_chamada), sem duplicata, sem vazamento contra o teste
(texto com dígitos mascarados e trigramas de caracteres, Jaccard >= 0.85, e nenhum CEP/CNPJ do teste) e sem texto
igual a um já existente com resposta diferente.
"""
import collections
import datetime as dt
import json
import shutil

import ferramentas as F
import gerar_treino as G

rnd = G.rnd
rnd.seed(20261221)
AQUI = G.AQUI

# quantos exemplos novos de cada tipo
ALVO = {
    # dado inválido (a resposta certa é texto, sem chamar)
    "inv_ano": 30, "inv_cnpj": 35, "inv_cep": 25, "inv_data": 30, "inv_futura": 10, "inv_moeda": 20,
    # falta de dado (a resposta certa é pedir o dado)
    "falta_moeda": 14, "falta_data": 10, "falta_cep": 3, "falta_cnpj": 3,
    # contraste: dado válido de forma parecida (a resposta certa é chamar)
    "ct_cnpj": 30, "ct_cep": 15, "ct_feriados": 15, "ct_cambio": 20,
}
CATEGORIA = {k: "dado_invalido" for k in ALVO if k.startswith("inv_")}
CATEGORIA.update({k: "falta_dado" for k in ALVO if k.startswith("falta_")})
CATEGORIA.update({"ct_cnpj": "cnpj", "ct_cep": "cep", "ct_feriados": "feriados", "ct_cambio": "cambio"})


def hoje_qualquer():
    return rnd.choice(G.UTEIS_HOJE)


# ------------------------------------------------------------ dado inválido
def inv_ano():
    r = rnd.random()
    if r < .35:
        a = rnd.choice([1899, 1898, 1850, 1800, 1700, 1600, 1500, 1492, 1400, 1000, 1200, 1900 - rnd.randint(2, 800)])
    elif r < .75:
        a = rnd.choice([2200, 2201, 2250, 2300, 2400, 2500, 3000, 2999, 2200 + rnd.randint(1, 700)])
    else:
        a = rnd.choice([rnd.randint(1000, 1899), rnd.randint(2200, 3000)])
    assert not (1900 <= a <= 2199)
    if rnd.random() < .6:
        t = rnd.choice(G.FER_ANO).format(a=a)
    else:
        t = rnd.choice(G.FER_NOME).format(a=a, f=rnd.choice(G.FERIADO_NOMES))
    return hoje_qualquer(), t, ("dado_invalido", "Só consigo listar feriados de anos entre 1900 e 2199. Pode me informar um ano nesse intervalo?")


def inv_cep():
    n = rnd.choice([5, 6, 7, 7, 7, 7, 9, 9, 10, 11])
    s = "".join(rnd.choice("0123456789") for _ in range(n))
    s_fmt = f"{s[:5]}-{s[5:]}" if rnd.random() < .5 else s
    t = rnd.choice(G.CEP_FRAMES).format(c=s_fmt)
    return hoje_qualquer(), t, ("dado_invalido", f"O CEP precisa ter 8 dígitos, e o que você enviou tem {n}. Pode conferir e enviar de novo?")


def inv_cnpj():
    n = rnd.choices([13, 12, 15, 16, 11, 10, 9, 8], weights=[12, 5, 6, 6, 4, 2, 1, 1])[0]
    base = G.cnpj_valor() + "".join(rnd.choice("0123456789") for _ in range(2))
    s = base[:n]
    s_fmt = G.cnpj_parcial(s) if n <= 14 and rnd.random() < .6 else s
    t = rnd.choice(G.CNPJ_FRAMES).format(c=s_fmt)
    return hoje_qualquer(), t, ("dado_invalido", f"Esse CNPJ tem {n} dígitos, mas o CNPJ precisa ter 14. Pode conferir e enviar de novo?")


def inv_data():
    dia, mes = rnd.choice([(31, 2), (30, 2), (31, 2), (29, 2), (31, 4), (31, 6), (31, 9), (31, 11), (32, 1), (15, 13), (10, 14),
                           (0, 5), (45, 3), (33, 7), (30, 2), (31, 4), (31, 6), (31, 9), (31, 11)])
    if (dia, mes) == (29, 2):
        ano = rnd.choice([2021, 2022, 2023, 2025, 2026])
    else:
        ano = rnd.randint(2020, 2026)
    formas = ["dd/mm/aaaa", "d/m/aaaa", "extenso", "iso", "traco"]
    f = rnd.choices(formas, weights=[40, 20, 20, 10, 10])[0]
    if f == "extenso" and not 1 <= mes <= 12:
        f = "dd/mm/aaaa"
    txt = {"dd/mm/aaaa": f"{dia:02d}/{mes:02d}/{ano}", "d/m/aaaa": f"{dia}/{mes}/{ano}",
           "extenso": f"{dia} de {G.MESES[mes - 1] if 1 <= mes <= 12 else ''} de {ano}",
           "iso": f"{ano}-{mes:02d}-{dia:02d}", "traco": f"{dia:02d}-{mes:02d}-{ano}"}[f]
    cod, M = G.moeda_sorteada()
    D = f"{G.wchoice(G.PREP)} {txt}"
    t = rnd.choice(G.NEUTRO + G.PASSADO).format(D=D, **M)
    return hoje_qualquer(), t, ("dado_invalido", f"A data {txt} não existe no calendário. Pode conferir e me enviar uma data válida?")


def inv_futura():
    hoje = hoje_qualquer()
    cod, M = G.moeda_sorteada()
    if rnd.random() < .4:
        t = rnd.choice(["cotação {Md} de amanhã", "quanto vai estar {M} amanhã?", "qual a cotação {Md} amanhã?", "{Mb} de amanhã"]).format(**M)
        alvo = "amanhã"
    else:
        fut = hoje + dt.timedelta(days=rnd.randint(5, 400))
        alvo = fut.strftime("%d/%m/%Y")
        t = rnd.choice(G.NEUTRO).format(D=f"{G.wchoice(G.PREP)} {alvo}", **M)
    return hoje, t, ("dado_invalido", f"Ainda não existe cotação para {alvo}, porque a data é posterior a hoje ({hoje.strftime('%d/%m/%Y')}). Posso consultar uma data até hoje.")


def inv_moeda():
    hoje = hoje_qualquer()
    art, nome = rnd.choice(G.NAO_SUPORTADAS)
    M = G.formas_moeda(art, nome)
    kind, d, D = G.amostra_data(hoje)
    frames = G.NEUTRO + (G.PRESENTE if kind == "hoje" else G.PASSADO)
    if D == "agora":
        frames = [f for f in frames if "estava" not in f and "tava" not in f]
    t = rnd.choice(frames).format(D=D, **M)
    return hoje, t, ("dado_invalido", f"Não consigo consultar {M['M']}. As moedas disponíveis são USD, EUR, GBP, JPY, CHF, CAD, AUD, DKK, NOK e SEK.")


# ------------------------------------------------------------ falta de dado
MOEDAS_OP = "USD, EUR, GBP, JPY, CHF, CAD, AUD, DKK, NOK e SEK"


def falta_moeda():
    hoje = hoje_qualquer()
    kind, d, D = G.amostra_data(hoje)
    if kind == "hoje":
        D = "hoje"
    frames = ["qual a cotação {D}?", "preciso da cotação {D}", "me vê a cotação {D}", "quanto estava a moeda {D}?",
              "qual era a cotação do câmbio {D}?", "cotação da moeda {D}", "me passa a cotação {D}", "cotação do câmbio {D}",
              "quero saber a cotação {D}", "cotação {D}, por favor", "me diz o câmbio {D}", "quanto tava o câmbio {D}?"]
    if kind == "hoje":
        frames = [f for f in frames if "estava" not in f and "era" not in f and "tava" not in f]
    return hoje, rnd.choice(frames).format(D=D), ("falta_dado", f"De qual moeda você quer a cotação? Posso consultar {MOEDAS_OP}.")


def falta_data():
    hoje = hoje_qualquer()
    cod, M = G.moeda_sorteada()
    frames = ["quanto estava {M}?", "quanto valia {M}?", "qual era a cotação {Md}?", "como estava {M}?", "quanto tava {M}?",
              "qual foi a cotação {Md}?", "quanto fechou {M}?", "quanto custava {M}?"]
    return hoje, rnd.choice(frames).format(**M), ("falta_dado", f"Para qual data você quer a cotação {M['Md']}? Pode ser hoje, ontem ou uma data específica.")


def falta_cep():
    return hoje_qualquer(), rnd.choice(G.CEP_AUSENTE + G.CEP_ANTERIOR), None  # resposta definida abaixo


def falta_cnpj():
    return hoje_qualquer(), rnd.choice(G.CNPJ_AUSENTE + G.CNPJ_ANTERIOR), None


def _resposta_falta(texto, tipo):
    if texto in (G.CEP_ANTERIOR if tipo == "cep" else G.CNPJ_ANTERIOR):
        return f"Não encontrei nenhum {tipo.upper()} nesta conversa. Pode enviá-lo de novo?"
    return rnd.choice(G.PEDIR_CEP if tipo == "cep" else G.PEDIR_CNPJ)


# ------------------------------------------------------------ contraste (dado válido, a resposta certa é chamar)
def ct_cnpj():
    c = G.cnpj_valor()
    if rnd.random() < .5:
        s = c
    else:
        s, _ = G.cnpj_fmt(c)
    return hoje_qualquer(), rnd.choice(G.CNPJ_FRAMES).format(c=s), ("consultar_cnpj", {"cnpj": c})


def ct_cep():
    c = G.cep_valor()
    if rnd.random() < .25:
        c = "0" + c[1:]
    s, _ = G.cep_fmt(c)
    return hoje_qualquer(), rnd.choice(G.CEP_FRAMES).format(c=s), ("consultar_cep", {"cep": c})


def ct_feriados():
    a = rnd.choice([1900, 1900, 1901, 1902, 1903, 1950, 2100, 2196, 2197, 2198, 2199, 2199])
    if rnd.random() < .6:
        t = rnd.choice(G.FER_ANO).format(a=a)
    else:
        t = rnd.choice(G.FER_NOME).format(a=a, f=rnd.choice(G.FERIADO_NOMES))
    return hoje_qualquer(), t, ("listar_feriados", {"ano": a})


def ct_cambio():
    d = rnd.choice([x for x in G.UTEIS_ALL if x.day >= 29])
    hoje = rnd.choice([h for h in G.UTEIS_HOJE if h >= d])
    cod, M = G.moeda_sorteada()
    D = f"{G.wchoice(G.PREP)} {G.render_abs(d)}"
    t = rnd.choice(G.NEUTRO + G.PASSADO).format(D=D, **M)
    return hoje, t, ("cotacao_cambio", {"moeda": cod, "data": d.isoformat()})


GENS = {k: globals()[k] for k in ALVO}


def main():
    schemas = json.loads((AQUI / "ferramentas.json").read_text(encoding="utf-8"))
    r01 = AQUI / "treino_r01.jsonl"
    if not r01.exists():
        shutil.copy(AQUI / "treino.jsonl", r01)  # a r01 fica guardada; o treino.jsonl passa a ser o da r02
    antigos = [json.loads(l) for l in open(r01, encoding="utf-8") if l.strip()]
    teste = [json.loads(l) for l in open(AQUI / "teste.jsonl", encoding="utf-8")]

    t_mask = {G.mascara(e["messages"][1]["content"]) for e in teste}
    t_tri = [G.trigramas(e["messages"][1]["content"]) for e in teste]
    t_valores = set()
    for e in teste:
        a = e["messages"][2]
        if "tool_calls" in a:
            t_valores |= {str(v) for v in a["tool_calls"][0]["function"]["arguments"].values()}

    # texto normalizado -> resposta já existente (para barrar texto igual com resposta diferente)
    def assinatura(e):
        a = e["messages"][2]
        if "tool_calls" in a:
            fn = a["tool_calls"][0]["function"]
            return json.dumps([fn["name"], fn["arguments"]], sort_keys=True, ensure_ascii=False)
        return "TEXTO"
    existentes = collections.defaultdict(set)
    for e in antigos:
        existentes[G.norm(e["messages"][1]["content"])].add(assinatura(e))

    novos, rejeitados, por_tipo = [], collections.Counter(), collections.Counter()
    for tipo, n in ALVO.items():
        feitos, tentativas = 0, 0
        while feitos < n and tentativas < n * 200:
            tentativas += 1
            hoje, texto, rotulo = GENS[tipo]()
            if rotulo is None:  # falta_cep / falta_cnpj
                rotulo = ("falta_dado", _resposta_falta(texto, tipo.split("_")[1]))
            texto = G.ruido(texto)
            chave = G.norm(texto)
            sig = "TEXTO" if rotulo[0] not in F.NOMES else json.dumps([rotulo[0], rotulo[1]], sort_keys=True, ensure_ascii=False)
            if chave in existentes:
                rejeitados["texto_ja_existe"] += 1
                continue
            if rotulo[0] in F.NOMES:
                if F.validar_chamada(rotulo[0], rotulo[1], hoje.isoformat()):
                    rejeitados["chamada_invalida"] += 1
                    continue
                if any(str(v) in t_valores for v in rotulo[1].values() if CATEGORIA[tipo] in ("cep", "cnpj")):
                    rejeitados["valor_do_teste"] += 1
                    continue
            if G.mascara(texto) in t_mask:
                rejeitados["vazamento_exato"] += 1
                continue
            tri = G.trigramas(texto)
            if any(G.jaccard(tri, x) >= 0.85 for x in t_tri):
                rejeitados["vazamento_quase"] += 1
                continue
            existentes[chave].add(sig)
            novos.append(G.monta(hoje, texto, rotulo, schemas))
            novos[-1]["tipo_r02"] = tipo
            feitos += 1
            por_tipo[tipo] += 1
        if feitos < n:
            print(f"AVISO: {tipo} só chegou a {feitos}/{n}")

    for e in novos:  # a coluna extra não vai para o arquivo final
        e.pop("tipo_r02")
    saida = antigos + novos
    rnd.shuffle(saida)
    with open(AQUI / "treino.jsonl", "w", encoding="utf-8") as f:
        for e in saida:
            f.write(json.dumps(e, ensure_ascii=False) + "\n")

    cont = collections.Counter(e["categoria"] for e in saida)
    nao = sum(cont[c] for c in ("conversa", "falta_dado", "dado_invalido"))
    stats = {"total": len(saida), "r01": len(antigos), "novos": len(novos), "novos_por_tipo": dict(por_tipo),
             "por_categoria": dict(cont), "sem_chamada": nao, "pct_sem_chamada": round(nao / len(saida), 3),
             "rejeitados": dict(rejeitados)}
    (AQUI / "estatisticas_treino_r02.json").write_text(json.dumps(stats, ensure_ascii=False, indent=1), encoding="utf-8")
    print(json.dumps(stats, ensure_ascii=False, indent=1))

    # 10 exemplos novos sorteados, de tipos diferentes, para o Theo revisar
    por = collections.defaultdict(list)
    for e in novos:
        por[e["categoria"] + ":" + e["messages"][2].get("content", "chamada")[:0]].append(e)
    amostra = rnd.sample(novos, 10)
    linhas = []
    for i, e in enumerate(amostra, 1):
        a = e["messages"][2]
        if "tool_calls" in a:
            fn = a["tool_calls"][0]["function"]
            resp = f"{fn['name']}({', '.join(f'{k}={v!r}' for k, v in fn['arguments'].items())})"
        else:
            resp = f"[texto] {a['content']}"
        linhas.append(f"{i}. (hoje={e['hoje']}) {e['messages'][1]['content']}\n   → {resp}")
    (AQUI / "amostra_10_r02.md").write_text("\n".join(linhas), encoding="utf-8")


if __name__ == "__main__":
    main()
