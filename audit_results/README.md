# Private Scanvik/RLHF correctness audit

Original public repository: [scanvik/RLHF](https://github.com/scanvik/RLHF/tree/51727ca482704a05e61800c49892dbaa383f91c0). Original attribution retained. This is an independent, private screening exercise; it is not an upstream contribution or a public vulnerability disclosure.

- [Structural risk map](Scanvik_RLHF_Mapa_de_Risco.md)
- [Validated audit report](Relatorio_Scanvik_RLHF.md)
- [Reproduction notes](REPRODUCAO.md)
- [Consolidated patch](corrections.patch)
- [Complete ZIP](Scanvik_RLHF_Auditoria_Validada.zip)
- [Offline validation logs](evidence/)
- [Performance measurement](benchmark_data.json)

The source tree imported in the previous commit exactly matches the reviewed local candidate (Git tree 3bbcdeee51bfd67bbac54072fd17c6dae21a4910). Evidence files are an additional commit. Python/Z3 checks demonstrate bounded or abstract properties; they are not universal proofs of the entire implementation. The original and candidate were tested offline, with one service-probing test excluded. GitHub Actions are disabled in this private copy to avoid automatic execution; enable only after reviewing the workflow and environment.

No upstream code was changed, no external submission was made, and no live systems were tested.
