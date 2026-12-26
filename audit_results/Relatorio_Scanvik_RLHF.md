# Scanvik RLHF — auditoria de corretude, rodadas 1 e 2

Base: [51727ca482704a05e61800c49892dbaa383f91c0](https://github.com/scanvik/RLHF/tree/51727ca482704a05e61800c49892dbaa383f91c0). Candidato de integração local: `cfa62eeebd27be7b4f33678dca2e3bf2d1e5c36e` (árvore `3bbcdeee51bfd67bbac54072fd17c6dae21a4910`).

## Resultado de validação

| Medida | Original | Candidato integrado |
|---|---:|---:|
| Suíte offline original | 232 passaram | 232 passaram |
| Métodos de teste adicionados | — | 64 passaram |
| Total | 232 passaram | **296 passaram** |
| Subtestes adicionais | — | 161 passaram |
| Teste excluído | 1 | 1 |
| Avisos de dependências (suíte completa) | 2 | 2 |

A exclusão é `test_ollama_client_resilience`, pois consulta um serviço Ollama local. Harness Python com audit hook bloqueou conexão, resolução DNS e subprocessos e executou pytest com ambiente limpo. ASGI/serviços mockados; não houve chamadas a serviços reais. O ambiente é Python 3.12, PyTorch 2.16.0+cpu, Z3 5.5.0, pytest 9.2.0, pytest-asyncio 1.5.0; não é a instalação exata do lockfile do repositório. Nenhum treinamento HF real, teste GPU ou promoção Ollama real executado. A duração foi 35,94 s no original e 37,11 s no candidato com testes extras; não usar como benchmark de desempenho.

O ciclo de revisão não foi apenas confirmação: o primeiro candidato integrado teve uma regressão em teste original. O revisor independente também reprovou inicialmente a compatibilidade com HTML legado. A rodada seguinte restaurou os contratos e reexecutou a suíte.

**64 testes adicionais não significam 64 bugs.** Alguns representam variantes, casos de controle, subdomínios finitos ou a mesma causa em interfaces diferentes. Os objetos abaixo são famílias de corretude, não contagem inflada de vulnerabilidades.

## Famílias e validação

| Frente | Contratos e correções | Evidência matemática e limite |
|---|---|---|
| Ciclo de vida de modelos | Serialização de transições de serving, consistência de versão/cache, desistência de submissão e persistência de estado, aprovação vinculada à geração corrente do modelo. | Model checking de máquina de estados com leitor/escritor, transição de cache, 1024 prefixos de persistência, dois outcomes de geração de job e 40 traces de aprovação; nenhuma prova de concorrência arbitrária ou crash-fsync. |
| Curadoria e replay | Partições disjuntas por identidade de amostra, preservação de proveniência, cálculo do máximo MinHash, n-grams, estado e serialização em transições de dados. | Z3 em contagens inteiras, máximos e estados de memória/disco; simulação de I/O antes da escrita, não atomicidade geral. Não prova ausência de overlap semântico. |
| Recuperação e citações | Normalização estável de cosseno, dimensão 1 preservada, identidade de documentos/citações, atribuição exclusiva de spans, ranking RRF/weights, validação antes de alterar índice e compatibilidade do parser. | Z3 em números reais, igualdade, intervalos disjuntos e referência finita 1–4; testes reais float32 nos extremos 1e±30 e casos sintéticos de parsing. Não cobre IEEE completo, todas as estruturas HTML ou relevância semântica universal. |
| Orquestração | Preservação de dependências injetadas, cardinalidade e isolamento de cache por contexto/época, invariantes do ciclo nativo de aprendizado, tempo monotônico, metadados e capacidade. | Z3 e testes com modelos sintéticos/Events e código real. A prova de epoch vale para os caminhos exercitados; não equivale a atomicidade de todas as transições cruzadas entre gateway e ciclo nativo. |

## Provas formais: o que foi e o que não foi demonstrado

- Foram executados seis scripts. Os Z3 retornam SAT para testemunhas da abstração histórica e UNSAT para violações sob hipóteses do modelo corrigido; os demais enumeram estados ou sequências finitos. Os scripts e a saída ficam no pacote.
- Os modelos de lifecycle demonstram 1 deadlock em 10 estados alcançáveis no modelo original, 0 em 11 no corrigido; modelo de cache, 2 estados inconsistentes em 9 vs 0 em 7; 256 divergências em 1024 prefixos de persistência vs 0 no modelo corrigido; aprovação obsoleta em 39 de 40 traces sem guard, 13 com apenas versão, 0 com geração.
- Essas são **provas de propriedades de modelos matemáticos explicitamente delimitados**, acompanhadas por regressões concretas do Python. Não são uma prova Lean 4 do programa todo, nem prova universal de que cada achado/correção é completo. Alguns testes cobrem casos não formalizados e algumas fórmulas são abstrações ilustrativas; revisar a correspondência entre modelo e código antes de reivindicar qualquer teorema.
- Lean 4 não estava disponível neste ambiente; Z3 e enumeração finita verificados foram o método equivalente adotado para propriedades apropriadas.

## Medições de performance

Vocabulário completo por concatenação vs conjunto incremental, com a mesma saída nos três casos sintéticos. 2 warmups, 11 repetições A/B alternadas, mediana e IQR, memória temporária Python por tracemalloc.

| Caracteres | Pico temporário concatenação | Incremental | Mediana concat./incremental |
|---:|---:|---:|---:|
| 51.200 | 106.416 B | 6.328 B | 0,811 / 0,844 ms |
| 819.200 | 1.642.800 B | 6.384 B | 9,742 / 9,789 ms |
| 4.096.000 | 8.197.600 B | 11.184 B | 61,553 / 63,337 ms |

No maior cenário, ~99,86% menos alocações temporárias mensuradas nesse microbenchmark; **sem evidência de ganho CPU**. A comparação é com a concatenação completa equivalente, não com o comportamento truncado do original.

MinHash: em seis cenários sintéticos, candidato acertou o máximo 6/6 versus 2/6 no original (a decisão booleana de duplicata foi igual nos seis); custo cresceu quando muitos candidatos exigem ser examinados para achar a similaridade máxima. Exemplo 512 documentos com muitos qualificados: 0,146→2,588 ms. É custo de corretude, não speedup; não confundir com latência do produto. Arquivos do benchmark acompanham a entrega.

## Escopo e limites de entrega

Não se modificou o GitHub da Scanvik nem se publicou relatório, exploit ou PR externo. O trabalho ocorreu em clones isolados com dados sintéticos. A frente HF worker/gate não teve investigação nova completa porque o agente foi bloqueado pela execução. A rodada adicional de investigação na orquestração também foi interrompida; apenas o lote anteriormente pinado e revisado entra na integração. Não se tentou substituir o mecanismo de bloqueio. Os testes existentes de evaluation/gate passaram na suíte offline; isso não implica auditoria completa dessa frente.


## Parecer cego final — APPROVE com limitações

O revisor independente verificou os oito lotes pinados, reproduziu testes e modelos seletivamente e solicitou correções. Os HOLD de tokenizer/prova de persistência e de compatibilidade de parser foram fechados nas rodadas seguintes. As limitações acima permanecem.

| Lote | Pin local revisado | Resultado |
|---|---|---|
| A1 | `21e2e383887bd2d28b531d15ec6b0f89b04af884` | Aprovação parcial, pendência de tokenizer/progresso e modelo de persistência. |
| A2 | `1523a5cd57eb2a2ee2d87a3e6ffa7975e95a294e` | Aprovação com limitações; teste de entrada não encodável e modelo com memória/disco separados. |
| B1 | `eced7d730023eeb574b2e816de0acdaf0ab77832` | Atribuição de citações aprovada com limites; HOLD em layout HTML legado. |
| B2 | `a421c4d75fbdc2c7894af0f2848ea542026ea834` | Aprovação com limitações numéricas/validação antes de mutação. |
| B3 | `95f5aa3d0be56893f5404278285cb5246131c908` | Aprovação; 14/14 testes selecionados após 3 falhas no candidato anterior. |
| C1 | `9c2717ed73a277715a9005b10cb65b7086b87ecd` | Aprovação com limitações de concorrência, persistência e composição. |
| C2 | `990392ddb5a77c0163f6e5fe169ac9e6a5f29300` | Aprovação com limitações do modelo de geração e gate offline. |
| D | `7afa8507a2854b8daa514feb1b6bb02ff28738d7` | Aprovação com limitações; 19 novos e 12 antigos passaram na revisão seletiva. |

Em especial, a validação independente de MinHash encontrou o máximo correto em 50/50 conjuntos sintéticos no candidato (28/50 no original). Em seis testes de partição, disjunção por índice passou 6/6 versus 3/6. A revisão não executou a suíte integrada inteira outra vez: essa verificação de 296 testes foi feita separadamente pelo coordenador. Nenhum bloqueio material restou **no escopo testado**, mas não há garantia de ausência de outros defeitos.
