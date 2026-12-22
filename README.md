# Function calling em português com um modelo pequeno

Peguei o Qwen2.5-0.5B-Instruct e treinei para ler um pedido em português e escolher entre quatro consultas públicas (CEP, CNPJ, câmbio e feriados) ou só responder em texto. O treino foi no Colab gratuito.

Modelo: https://huggingface.co/Tbss7/qwen2.5-0.5b-funcoes-ptbr-lora

```
"quanto tava o euro dia 10/03/2025?"  ->  cotacao_cambio(moeda="EUR", data="2025-03-10")
"qual o cnpj do ifood?"               ->  responde em texto pedindo o número
```

## Resultados

Só conta como acerto se a função e todos os argumentos saírem exatamente iguais ao esperado. Quando o certo é não chamar nada, qualquer resposta em texto vale.

| Rodada | O que mudou | Teste meu (120 frases) | Teste de outras pessoas (39) |
|---|---|---|---|
| sem treino | | 32,5% | 41% |
| r01 | primeira receita, 2 épocas | 94,2% | 90% |
| r02 | mais 260 exemplos | 95,0% | 90% |
| r03 | 4 épocas | 97,5% | 87% |

Os 97,5% são otimistas, porque olhei esse teste a cada rodada para decidir o que mudar. No outro, com 39 frases, a diferença entre as três versões é pequena demais para dizer qual é melhor.

## O que deu errado no caminho

Na primeira rodada o modelo errava principalmente dado inválido, como um CEP com dígitos faltando. Coloquei mais 260 exemplos e quase nada mudou.

Achei que o modelo fosse pequeno demais. Antes de trocar, medi o acerto nas próprias frases de treino: em dado inválido era 67,5%. Ele não tinha aprendido nem o que já tinha visto. Dobrando as épocas, esse número foi para 95% no treino e 87,5% no teste.

## Onde ele ainda falha

- O texto das respostas é ruim. Ele já me disse que patos são mamíferos porque têm leucemia.
- Erra datas: cotação num sábado, "sexta passada", "próximo feriado".
- Só monta a chamada. Consultar a API e conferir os argumentos fica por conta do seu código, e a consulta real à BrasilAPI eu não testei.
- Os dados de treino são sintéticos, e ele só faz uma chamada por frase.

## Para rodar

```bash
pip install -r requirements.txt
python montar_teste.py
python gerar_treino.py       # dados da r01
python gerar_treino_r02.py   # dados da r02 e da r03
```

Depois coloque `treino.jsonl` e `teste.jsonl` em `Meu Drive/fine-tuning/funcoes-ptbr` e abra `notebooks/treino.ipynb` no Colab com GPU T4. Na primeira célula: `MODO_TESTE = False`, `EPOCAS = 4`, `RODADA = "r03-epocas-4"`. O `notebooks/diagnostico.ipynb` compara o acerto em treino, validação e teste.

## Sobre o uso de IA

É um projeto de estudo. O Claude escreveu o código, gerou os dados sintéticos, rascunhou as frases de teste (que eu revisei) e propôs as mudanças de cada rodada, que eu aprovei.
