# Alternativa isolada: Python 3.11 e 3.12

**Quebra de compatibilidade:** o intervalo de Python muda de `>=3.10,<3.13` para `>=3.11,<3.13`. Não adotar se houver consumidores em 3.10. O [guia de versões](https://devguide.python.org/versions/) lista o fim do suporte a 3.10 em outubro de 2026; isso não demonstra que nenhum consumidor usa essa versão. Veja também o [candidato que preserva o suporte anterior](DEPENDENCIES.md).

Após as quatro correções anteriores, filelock 4.1.0 → **4.3.0** e transformers 5.19.0 → **5.25.0**; ambos exigem Python 3.11+. O resolvedor também mudou huggingface-hub 2.2.0 → 2.8.0 e hf-xet 1.7.0 → 1.8.2 e adicionou kernels 0.19.3 e tomlkit 0.15.3. Retirar 3.10 eliminou backports e pins específicos dessa versão. Veja o [delta integral de versões](evidence/dependencies/python311plus-delta.json).

Em 26/12/2026, OSV retornou **zero correspondências para 124 combinações de nome/versão externas** (121 projetos PyPI únicos; 125 registros com o projeto local). [Resposta sanitizada completa e hash do lock](evidence/dependencies/python311plus.json). Antes da alternativa ainda havia 44 IDs para filelock e um para transformers. Não são necessariamente falhas independentes, e ausência de correspondências não prova ausência de vulnerabilidades. Não houve reprodução, varredura de serviços nem teste de explorabilidade.

**Validação**: Linux x86-64, CPython 3.12.16, uv 0.13.15. Resolução e `uv lock --check --offline` passaram. Os [29 wheels de Transformers/filelock e dependências](evidence/dependencies/python312-linux-wheels.txt) foram instalados do PyPI por hash, sem baixar GPU ou modelos (47.096.084 bytes). Os 4 wheels da primeira rodada permaneceram em diretório separado. Os seis smokes de versões e uso normal passaram, inclusive adquirir/liberar um lock real em arquivo temporário e gravar/reler uma configuração BERT local preservando o valor configurado. A suíte offline da base da auditoria passou: 312 testes, 821 subtestes, um teste (Ollama) desmarcado e dois avisos. Demais pacotes da suíte vieram do ambiente CPU local; não foi uma instalação integral de todo o lock. Não testado em GPU, com pesos de modelos ou serviços externos, outros sistemas operacionais nem em interpretador Python 3.11.

Reprodução abrindo a raiz da cópia no ambiente x86-64/CPython 3.12 com lxml e as dependências de testes já disponíveis:

```sh
python -m pip install --target /tmp/rlhf-deps --no-deps --only-binary=:all: --require-hashes -r audit_results/evidence/dependencies/compatible-wheels.txt
python -m pip install --target /tmp/rlhf-deps-312 --no-deps --only-binary=:all: --require-hashes -r audit_results/evidence/dependencies/python312-linux-wheels.txt
export HF_HUB_OFFLINE=1 PYTHONPATH="/tmp/rlhf-deps-312:/tmp/rlhf-deps:${PYTHONPATH}:."
python audit_results/evidence/dependencies/smoke.py /tmp/rlhf-deps --additional-overlay /tmp/rlhf-deps-312
PYTEST_DISABLE_PLUGIN_AUTOLOAD=1 python audit_results/offline_pytest.py -p pytest_asyncio.plugin -p no:cacheprovider -q -k 'not test_ollama_client_resilience'
```

## Independent review and integrated round 6

**APPROVE as a distinct alternative**: pin `02fe0c68015cd23d21ea2702459254eda3d8bb91`. Reviewer independently matched 124 external OSV records in order against exact lock SHA-256, checked the 33 wheel-hash entries and 5,676 installed RECORD digests, validated the lock offline and reproduced all six ordinary-use smoke tests with the exact combined overlays. No independently re-downloaded or rehashed wheel archives, Python 3.11 runtime, GPU or full lock install.

[Integrated round-6 suite](round7/integrated-py311plus-suite.log) with these overlays first on PYTHONPATH and HF_HUB_OFFLINE=1: **318 passed, 862 subtests, 1 deselected (Ollama), 2 warnings**, exit zero, 35.18 seconds. This is a CPU overlay execution, not an end-to-end install or a security proof.
