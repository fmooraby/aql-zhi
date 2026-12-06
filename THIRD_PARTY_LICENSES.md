# Third-party notices

| Component | Licence | Relationship |
|---|---|---|
| [GVS5H](https://github.com/slee-persis/GVS5H) | [MIT](https://github.com/slee-persis/GVS5H/blob/master/LICENSE) for upstream code; [CC BY 4.0](https://github.com/slee-persis/GVS5H/blob/master/LICENSE-CC-BY-4.0) for upstream publications as described in their notice | Research inspiration. No upstream source identified as bundled in this review; original notice retained. |
| [Python](https://docs.python.org/3/license.html) | PSF and applicable component licences | External interpreter, not bundled |
| [jsonschema](https://github.com/python-jsonschema/jsonschema/blob/main/COPYING) | MIT | Declared direct dependency; installed separately |
| attrs, referencing, jsonschema-specifications, rpds-py | MIT in reviewed dependency versions | Transitive dependencies, not bundled; check actual installed versions and platform-specific dependencies |
| [Ollama](https://github.com/ollama/ollama/blob/main/LICENSE) | MIT | External local inference service, not bundled |
| Model weights and tokenizers | Model-specific | Not bundled or relicensed; consult the provider's exact model licence and terms before use or redistribution |

The dependency range is inherited, not a lockfile. The review found no immediate licence conflict; it does not establish ownership or exhaustively audit future dependency versions. Preserve any applicable third-party notices when redistributing dependencies. The full licence texts for externally installed dependencies accompany their own distributions.

AGPL text sourced from the Debian-packaged Ghostscript copyright file (AGPL-3 section, paragraph formatting decoded); CC BY-SA text from the installed TeX Live doclicense plaintext legal code. Upstream MIT notice: https://github.com/slee-persis/GVS5H/blob/master/LICENSE .
