# Dependências: verificação por versão publicada

Base: `899fa91fed717df5ba61ef1fdd30ccdf1bff9006`. Consulta realizada em 26/12/2026. Inventário: [uv.lock](../uv.lock), 133 combinações externas de nome/versão (123 projetos PyPI únicos, incluindo todas as variantes de plataforma/Python no lock), mais o próprio projeto local, não consultado. Dependências de build sem versão fixada e componentes do sistema operacional estão fora desse inventário.

A [consulta em lote ao OSV](https://google.github.io/osv.dev/post-v1-querybatch/) pelo nome, ecossistema PyPI e versão exata sinalizou seis pacotes antes e dois depois. Isso comprova correspondência a avisos publicados, não exposição no aplicativo. Contagens de registros incluem aliases. Nenhum serviço externo da aplicação foi contactado, e nenhuma falha foi reproduzida.

| Pacote | Antes → depois | Avisos que deixaram de corresponder |
|---|---|---|
| certifi | 2026.7.22 → 2026.10.18 | [GHSA-6q48-6c7w-9gw2](https://osv.dev/vulnerability/GHSA-6q48-6c7w-9gw2) / [PYSEC-2026-4320](https://osv.dev/vulnerability/PYSEC-2026-4320) |
| lxml-html-clean | 0.4.5 → 0.4.7 | [GHSA-5gvf-7wqf-r4cv](https://osv.dev/vulnerability/GHSA-5gvf-7wqf-r4cv), [GHSA-vfhw-gfwp-vxfj](https://osv.dev/vulnerability/GHSA-vfhw-gfwp-vxfj) |
| opentelemetry-api | 1.45.1 → 1.45.2 | [GHSA-mf5v-w3w3-f6cg](https://osv.dev/vulnerability/GHSA-mf5v-w3w3-f6cg) |
| setuptools | 84.0.0 → 84.1.0 | [GHSA-xmj3-9gf7-h52w](https://osv.dev/vulnerability/GHSA-xmj3-9gf7-h52w) |

**Risco residual**: filelock 4.1.0 (44 registros; [metadados da versão e IDs](https://pypi.org/pypi/filelock/4.1.0/json); as faixas corrigidas dos registros chegam a 4.3.0) e transformers 5.19.0 ([GHSA-p9cj-vqc4-6qf6](https://osv.dev/vulnerability/GHSA-p9cj-vqc4-6qf6); corrigido em 5.25.0). As releases [filelock 4.3.0](https://pypi.org/pypi/filelock/4.3.0/json) e [transformers 5.25.0](https://pypi.org/pypi/transformers/5.25.0/json) requerem Python 3.11 ou superior. O resolvedor rejeitou esses pins para o Python 3.10 previsto em pyproject.toml. Eles **não estão corrigidos neste candidato**. Se for decidido descontinuar 3.10, revalidar as duas atualizações em candidato separado.

**Validação**: uv 0.13.15 resolveu sem build e confirmou `uv lock --check --offline` (134 registros com o projeto local). O único diff de runtime são quatro atualizações no lock, sem alterações nos outros pins. Wheels PyPI das quatro versões instaladas em diretório isolado com hashes do lock verificados pelo pip. Em Python 3.12, testes sem rede confirmaram importação da cópia correta e uso normal do bundle de certificados, preservação de parágrafo no limpador HTML, abertura de span e descoberta de pacote setuptools. Suíte de regressão da cópia: 312 testes passaram, 1 desmarcado (Ollama), 821 subtestes, 2 avisos. Demais dependências dos testes vieram do ambiente CPU disponível, não de uma instalação integral do lock. Não foram testados GPU, Python 3.10/3.11 ou serviços ativos. Para preservar estes pins, instalar pelo lock; os mínimos em pyproject.toml não substituem o lock.

**Reprodução:** [inventário e IDs antes](evidence/dependencies/before.json), [após](evidence/dependencies/compatible.json), [consulta](evidence/dependencies/scan.py), [hashes dos quatro wheels](evidence/dependencies/compatible-wheels.txt). O script apenas envia os nomes/versões dos pacotes públicos para OSV; a base de avisos muda ao longo do tempo. Para repetir o smoke test no diretório raiz em Linux, com Python 3.12 e uma instalação local de lxml disponível:

```sh
python -m pip install --target /tmp/rlhf-deps --no-deps --only-binary=:all: --require-hashes -r audit_results/evidence/dependencies/compatible-wheels.txt
PYTHONPATH="/tmp/rlhf-deps:${PYTHONPATH}" python audit_results/evidence/dependencies/smoke.py /tmp/rlhf-deps
PYTEST_DISABLE_PLUGIN_AUTOLOAD=1 PYTHONPATH="/tmp/rlhf-deps:${PYTHONPATH}:." python audit_results/offline_pytest.py -p pytest_asyncio.plugin -p no:cacheprovider -q -k 'not test_ollama_client_resilience'
```
