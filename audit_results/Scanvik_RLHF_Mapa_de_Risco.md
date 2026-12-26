# Scanvik / RLHF — Mapa de risco técnico
**Fase 0: reconhecimento estrutural, não caça a bugs.**  
26/12/2026 · [Snapshot 51727ca](https://github.com/scanvik/RLHF/tree/51727ca482704a05e61800c49892dbaa383f91c0)

## Resumo executivo

O sistema é um protótipo de aprendizado contínuo que liga coleta, curadoria, recuperação de documentos, inferência, pós-treinamento LoRA e decisão estatística de publicação. A maior oportunidade de uma futura auditoria está nas **interfaces entre os estágios reais do produto**, particularmente nas transições entre modelo servido, treinamento, avaliação e promoção. O código de algoritmos de pesquisa também é interessante, mas deve ser separado do fluxo padrão para evitar confundir qualidade de um experimento com comportamento do serviço.

Quatro frentes independentes analisaram os componentes; um quinto revisor formulou seu próprio mapa sem ter acesso às conclusões dos demais. A síntese deduplica áreas sobrepostas. Não houve execução de código do repositório, alteração, sondagem de serviço, teste de exploração ou confirmação de vulnerabilidade.

## Base empírica

- 132 arquivos versionados, 115 Python; 87 arquivos Python nos oito pacotes principais, incluindo arquivos de inicialização. São 76 módulos de implementação se excluídos os `__init__.py`.
- 14.577 linhas de Python nesses oito pacotes (linhas físicas, com comentários, brancos e dados declarativos). Não é medida de complexidade isoladamente.
- 24 arquivos `tests/test_*.py` com 233 definições estáticas `test_*`; 4 outras definições no runner legado. **Não são testes executados, casos coletados nem cobertura dinâmica.**
- A configuração de CI declara Ubuntu/Python 3.11, instalação por uv, Ruff (E9) e pytest. O projeto documenta 212 testes no README e 220 no relatório do runner antigo; esses números são autorrelatados e não foram reproduzidos.
- A documentação reconhece limites do protótipo e separa a trilha Hugging Face/Ollama da trilha MiniGPT experimental. Não trate limitações já declaradas como descobertas. Consulte [README](https://github.com/scanvik/RLHF/blob/51727ca482704a05e61800c49892dbaa383f91c0/README.md) e [status de implementação](https://github.com/scanvik/RLHF/blob/51727ca482704a05e61800c49892dbaa383f91c0/docs/research.md#pipeline-implementation-status).

Critério ordinal: alcance no fluxo padrão; impacto potencial sobre estado, qualidade ou resultados; número/natureza das interfaces; complexidade estrutural; evidência de testes e lacunas de representatividade. P1 = primeira fila, P2 = segunda fila, P3 = trilhas de menor alcance ou controles de evidência. Não são probabilidades calibradas.

## P1 — primeiras áreas de auditoria

| Ordem | Área / arquivos | Por que merece atenção | Evidência existente (definições) |
|---|---|---|---|
| 1 | [Gateway](https://github.com/scanvik/RLHF/blob/51727ca482704a05e61800c49892dbaa383f91c0/apps/server.py), serving_manager e learning_jobs | Estado compartilhado, jobs de treinamento, leitura/escrita concorrentes, versões do modelo e transições entre memória e disco. server.py: 315 linhas; serving_manager: 131; jobs: 79. | 9 jobs, 7 live API, 13 serving; mocks e concorrência presentes, não comprovam a composição. |
| 2 | [HF worker](https://github.com/scanvik/RLHF/blob/51727ca482704a05e61800c49892dbaa383f91c0/training/m3_sft/hf_worker.py) ↔ [gate estatístico](https://github.com/scanvik/RLHF/blob/51727ca482704a05e61800c49892dbaa383f91c0/evaluation/statistical_gating.py) ↔ evaluation/benchmark_suite.py | 425 + 748 + 576 linhas; ligação entre corpus supervisionado, fine-tuning real, métricas, decisão e artefatos de publicação. | 22 testes na suíte do gate, 9 benchmark e 9 jobs; não demonstram treinamento real completo e promoção. |
| 3 | [Loop orchestrator](https://github.com/scanvik/RLHF/blob/51727ca482704a05e61800c49892dbaa383f91c0/orchestration/loop_orchestrator.py), semantic_cache, coalescer, async_queue | Loop de consulta, cache, fila, coalescência, telemetria e transições; 490 linhas só no orquestrador. | 12 testes M6 de orquestração, 1 teste de ciclo completo; incluem testes concorrentes. |
| 4 | [Corpus persistente](https://github.com/scanvik/RLHF/blob/51727ca482704a05e61800c49892dbaa383f91c0/apps/live_knowledge.py), provenance, curation/pipeline, [replay_buffer](https://github.com/scanvik/RLHF/blob/51727ca482704a05e61800c49892dbaa383f91c0/curation/replay_buffer.py) | Várias representações e contratos de persistência, deduplicação, reprocessamento e mistura estatística de dados; replay_buffer: 408 linhas. | 7 live API, 12 curadoria, 11 replay; há teste de persistência/reload. |
| 5 | [Ingestão](https://github.com/scanvik/RLHF/blob/51727ca482704a05e61800c49892dbaa383f91c0/ingestion/router.py) e sources/ (crawler, DuckDuckGo, arXiv, Wikipedia, OSM, base) | Cinco fontes, adaptação de comportamentos externos, async, timeout, normalização e proveniência. 199 linhas em router.py. | 11 testes scraper, sobretudo dados sintéticos e mocks de HTTP. |
| 6 | [Retrieval](https://github.com/scanvik/RLHF/blob/51727ca482704a05e61800c49892dbaa383f91c0/retrieval/hybrid.py) (BM25/dense/schemas/hybrid) + [citation_verifier](https://github.com/scanvik/RLHF/blob/51727ca482704a05e61800c49892dbaa383f91c0/evaluation/citation_verifier.py) | Dois índices com ciclo de vida mutável, fusão de rankings, contratos de evidência e métricas textuais de grounding. 236 + 490 linhas nos dois principais. | 8 retrieval, 10 citation; testes de ciclo de vida e diferentes formatos, sem comprovação de qualidade de fontes reais. |

## P2 — componentes e trilhas de pesquisa

| Área | Motivo e limites |
|---|---|
| [Rollback orchestrator](https://github.com/scanvik/RLHF/blob/51727ca482704a05e61800c49892dbaa383f91c0/evaluation/rollback_orchestrator.py) | 237 linhas; estado persistente, histórico e restauração, com 1 teste de lifecycle direto na suíte M4. É uma implementação adjacente: não equiparar ao rollback do gateway padrão, que usa o serving manager. |
| [LLM Judge](https://github.com/scanvik/RLHF/blob/51727ca482704a05e61800c49892dbaa383f91c0/evaluation/llm_judge.py), training/m5_preference/benchmark_suite.py | 721 linhas no judge, 11 testes; parsing, comparação pareada, pesos, calibração e fallback. Merece revisão independente do gate real do worker. Os benchmarks/labels/métricas da trilha de pesquisa não são automaticamente a mesma avaliação do serviço. |
| [Curadoria](https://github.com/scanvik/RLHF/tree/51727ca482704a05e61800c49892dbaa383f91c0/curation) cluster, contamination, filters, minhash_lsh, orchestrator | Contratos de deduplicação, filtragem e classificação; 12 definições M2 para a frente, além das de replay/ingestão. |
| [SFT/LoRA experimental](https://github.com/scanvik/RLHF/tree/51727ca482704a05e61800c49892dbaa383f91c0/training/m3_sft) dataset, evaluator, lora, orchestrator, prompt, trainer | 1.771 linhas no pacote incluindo worker real; contratos de dados, máscaras, perda, gradientes, serialização e avaliação. 21 testes M3, incluindo MiniGPT. |
| [PPO/GRPO](https://github.com/scanvik/RLHF/tree/51727ca482704a05e61800c49892dbaa383f91c0/training/m5_preference) ppo_trainer, grpo_trainer, gae, losses, critic, verifiable_reward | Fronteiras matemáticas e tensoriais, recompensas/rollouts/vantagens. PPO 14, GRPO 11 definições; exemplos sintéticos. |
| DPO, reward_model/trainer, log_probs, reference_model, dataset, alignment_engine, schemas e benchmark_suite | Compatibilidade entre políticas, referenciais, lotes, formatos e avaliação; 8 DPO, 7 reward, 7 alignment. M5 total 3.278 linhas e 18 arquivos. A documentação os descreve como trilha MiniGPT não integrada ao worker servido. |
| [Core](https://github.com/scanvik/RLHF/tree/51727ca482704a05e61800c49892dbaa383f91c0/core) config, schemas, hardware, ollama_client | Baixa complexidade individual, alto alcance de contratos compartilhados e dependências do ambiente. 410 linhas; 7 testes M0. Hardware declara CUDA/MPS/CPU, CI declarado não tem matriz. Config e schemas são transversais; o cliente Ollama aparece em testes/smoke, enquanto o gateway padrão usa httpx. |

## P3 — fundamentos, operações, evidência

- `training/m1_autograd/`: 4 arquivos, 399 linhas; 5 testes de autograd.
- `training/m1_bigram/`: 3 arquivos, 226 linhas; 5 testes. 
- `training/m1_attention/`: 4 arquivos, 357 linhas; 4 testes de atenção/KV-cache.
- `training/m1_transformer/`: 6 arquivos, 676 linhas; 8 testes. Contratos numéricos e de shape têm interesse técnico; alcance menor no fluxo padrão.
- `scripts/`, `experiments/`, `tests/`: bootstrap, smoke (incluindo scripts/run_ollama_e2e.py, separado do CI padrão), runners, experimentos e evidência de validação. `experiments/` está fora do testpaths padrão. Importante delimitar o que de fato é coberto, não presumir ausência de testes.
- `.github/workflows/`, `.devcontainer/`, `pyproject.toml`, `uv.lock`, `.gitignore`: condições de execução, versões de dependências, reprodutibilidade e configuração.
- `docs/`, `README.md`, `data/` e `assets/`: usar como documentação de arquitetura, dados estáticos, provenance e evidência, não como áreas de bug por si. O README delimita a API para orquestração interna.

## Inventário de cobertura

| Pacote | Arquivos Python | Linhas | Área acima |
|---|---:|---:|---|
| apps | 5 | 668 | P1 |
| core | 5 | 410 | P2, contratos integrados em P1 |
| curation | 8 | 1.283 | P1/P2 |
| evaluation | 6 | 2.829 | P1/P2 |
| ingestion | 10 | 1.167 | P1 |
| orchestration | 5 | 895 | P1 |
| retrieval | 5 | 618 | P1 |
| training | 43 | 6.707 | P1/P2/P3 |
| **Total** | **87** | **14.577** | **8 pacotes** |

Demais diretórios de apoio: 28 arquivos Python (26 tests, 1 experiments, 1 scripts) e 17 não Python; todos inventariados. As contagens foram obtidas com Git e parsing AST estático, sem importar módulos do projeto. As referências de testes da tabela se sobrepõem intencionalmente e não devem ser somadas. A leitura não estabelece cobertura de linhas/ramos, frequência de execução dos caminhos, estabilidade ou segurança.

## Revisão cega independente — APPROVE com ajustes incorporados

O revisor identificou as mesmas famílias prioritárias e confirmou que não viu omissão material de subsistemas. Pediu três ajustes: separar o rollback adjacente do serving padrão; distinguir os dois benchmarks e o cliente auxiliar; limitar as afirmações sobre testes à evidência estática. As três correções estão incorporadas neste documento.

## Regra do revisor cego para próximas rodadas

1. Produzir ranking próprio antes de ver o resultado dos investigadores.
2. Receber resultados sem autoria, separando fatos observáveis de hipóteses.
3. Checar arquivo/commit, alcance real, existência e tipo de evidência; contestar duplicatas e afirmações sem prova.
4. Aprovar somente o que estiver sustentado, mantendo explicitamente a distinção entre área prioritária e defeito confirmado.
5. Não ampliar para busca ativa, reprodução, exploração ou publicação sem solicitação específica do responsável.

