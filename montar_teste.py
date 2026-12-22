"""Valida o rascunho do teste e grava teste_rascunho.jsonl + revisao.md."""
import collections
import datetime as dt
import json
import sys
from pathlib import Path

import ferramentas as F
from teste_fonte import TESTE

AQUI = Path(__file__).parent
# datas de "hoje" usadas quando o item não fixa uma (todas dias úteis, para "ontem" e "hoje" fazerem sentido)
POOL_HOJE = ["2026-12-17", "2026-12-18", "2026-11-10", "2026-10-06", "2026-09-15", "2026-06-24", "2026-08-12", "2026-03-19"]

schemas = F.schemas()
(AQUI / "ferramentas.json").write_text(json.dumps(schemas, ensure_ascii=False, indent=1), encoding="utf-8")

problemas, linhas, vistos = [], [], set()
for i, (hoje, frase, cat, chamada) in enumerate(TESTE, 1):
    if not hoje:
        # "hoje" sorteado nunca pode ser anterior à data de uma cotação pedida
        minimo = chamada[1].get("data", "") if chamada and chamada[0] == "cotacao_cambio" else ""
        candidatos = [h for h in POOL_HOJE if h >= minimo]
        hoje = candidatos[i % len(candidatos)]
    if dt.date.fromisoformat(hoje).weekday() >= 5:
        problemas.append(f"#{i}: hoje={hoje} cai em fim de semana")
    if frase.strip().lower() in vistos:
        problemas.append(f"#{i}: frase repetida")
    vistos.add(frase.strip().lower())
    if chamada:
        nome, args = chamada
        for e in F.validar_chamada(nome, args, hoje):
            problemas.append(f"#{i} [{frase}]: {e}")
        assistente = {"role": "assistant", "tool_calls": [{"type": "function", "function": {"name": nome, "arguments": args}}]}
    else:
        assistente = {"role": "assistant", "content": F.RESPOSTA_REFERENCIA[cat]}
    linhas.append({
        "messages": [
            {"role": "system", "content": F.SISTEMA.format(hoje=hoje)},
            {"role": "user", "content": frase},
            assistente,
        ],
        "tools": schemas,
        "categoria": cat,
        "hoje": hoje,
    })

with open(AQUI / "teste_rascunho.jsonl", "w", encoding="utf-8") as f:
    for l in linhas:
        f.write(json.dumps(l, ensure_ascii=False) + "\n")

cont = collections.Counter(l["categoria"] for l in linhas)
nao = sum(v for k, v in cont.items() if k in ("conversa", "falta_dado", "dado_invalido"))
print("total:", len(linhas), dict(cont), f"| sem chamada: {nao} ({nao/len(linhas):.0%})")
print("problemas:", len(problemas))
for p in problemas:
    print(" -", p)

# revisão: uma linha por exemplo, agrupada por categoria
ordem = ["cep", "cnpj", "cambio", "feriados", "conversa", "falta_dado", "dado_invalido"]
out = []
for cat in ordem:
    out.append(f"\n### {cat}\n")
    for n, l in enumerate(linhas, 1):
        if l["categoria"] != cat:
            continue
        a = l["messages"][2]
        if "tool_calls" in a:
            fn = a["tool_calls"][0]["function"]
            esp = f"{fn['name']}({', '.join(f'{k}={v!r}' for k, v in fn['arguments'].items())})"
        else:
            esp = "NÃO CHAMA"
        extra = f"  (hoje={l['hoje']})" if any(w in l["messages"][1]["content"].lower() for w in ("hoje", "ontem", "ano que vem", "ano passado", "desse ano")) or (cat == "cambio" and not any(c.isdigit() for c in l["messages"][1]["content"].split("hoje")[0] if False)) else ""
        out.append(f"{n:>3}. {l['messages'][1]['content']}  →  {esp}{extra}")
(AQUI / "revisao.md").write_text("\n".join(out), encoding="utf-8")
sys.exit(1 if problemas else 0)
