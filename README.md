<p align="center"><img src="assets/logo-display.svg" alt="aql·zhi" width="260"></p>

# aql·zhi — Intelligence beyond scale

**V2.2.11 · Operational maintenance release · V2.2.10 R1 engine**

This maintenance release preserves the published R1 intellectual engine, protocol and research record. It adds persistent incident protection and an explicit post-reboot recovery procedure. No new intellectual claims or registered inference admission are included. [Maintenance notes](docs/maintenance-v2.2.11.md).

Can intellectual organisation improve the balance between answer quality and computational expenditure? aql·zhi is an independent, personal research project inspired by [GVS5H](https://github.com/slee-persis/GVS5H) at Persis Capital. It explores fixed hierarchical reasoning beyond coding on modest local hardware, without model training or intellectual tools.

![Three intellectual layers and broker](assets/architecture.png)

The six-call sequence is L1 initial → L2 plan → L3 A → L3 B → L2 appraisal → L1 final. The deterministic broker handles communication and structural ACK/NACK, not correctness. Native thinking is disabled; no automated retries, dynamic loops or task-specific host reasoning. The local WebUI allows model selection, per-role generation limits, one-shot comparison and evidence export. See [installation](docs/installation.md) and [architecture](docs/architecture.md).

![Branded local WebUI preview with synthetic responses](assets/webui-preview.png)

## Research results

Three fictional reasoning tasks, same Qwen3.5 9B model, separate AI scoring under a fixed rubric. All figures aggregate the three tasks; provider duration is not end-to-end wall time.

| Workflow | Score /24 | Generated tokens | Total tokens | Provider time |
|---|---:|---:|---:|---:|
| One-shot OFF | 14 | 4,084 | 6,278 | 7.3 min |
| Deliberative OFF | 12 | 10,930 | 51,256 | 26.6 min |
| **aql·zhi R1 OFF** | **15** | **8,666** | **29,345** | **18.7 min** |
| One-shot thinking ON | 17.5 | 18,808 | 20,996 | 32.5 min |

![Comparative scores, time and token counts](assets/results.png)

R1 achieved 25% higher rubric score than six-call standalone deliberation and 42.7% fewer total tokens. Against native thinking, it achieved 85.7% of the rubric score, with 53.9% fewer generated tokens and 42.6% shorter provider duration, but 39.8% more total tokens. One-shot OFF remained fastest. The 12 formal cases and 42 calls completed without reported protocol or operational failures. These results do not generalize to arbitrary tasks: later exploratory solar-system WebUI runs included truncation and a resource stop. See [research methodology](research/methodology.md), [case-level CSV](research/results.csv), [closure record](research/closure.md), [exploratory findings](research/exploratory-webui.md) and [article PDF](research/article.pdf).

## Getting started

Fedora Linux, Python 3, local Ollama and compatible installed models. Tested offline on Fedora 45 and Fedora 44; other platforms are not supported by the current runtime. Run as an ordinary user. A 32 GiB RAM laptop was used for the formal research; heterogeneous models may trigger conservative memory guards. No inference is required to verify the checkout.

```sh
python3 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.txt
sha256sum -c SOURCE-SHA256SUMS
python -I -B webui.py verify
python -B -m unittest -v test_webui test_recovery
```

For explicitly admitted exploratory inference, see [installation and safety instructions](docs/installation.md). **Do not clear an uncertainty marker manually.** The WebUI includes an operational recovery panel. If an uncertainty marker is active, use `python -I -B webui.py serve --recovery-only` or the documented CLI recovery path; do not use the frozen R1 checkout to bypass it. The synthetic legacy-incident recovery lifecycle was qualified across a real reboot in an isolated Fedora 44 guest; interrupted native inference was not exercised in this qualification. Registered research remains HOLD. No model weights or historical raw private evidence are distributed.

## Attribution and licence

Thanks to Gao et al. and the original GVS5H team at Persis Capital. [Original paper](https://arxiv.org/abs/2608.26480) · [Upstream repository](https://github.com/slee-persis/GVS5H).

Original software: [AGPL-3.0-only](LICENSE). Original documentation: [CC BY-SA 4.0](LICENSES/CC-BY-SA-4.0.txt), subject to [notice and branding scope](NOTICE.md). [Third-party notices](THIRD_PARTY_LICENSES.md) · [Citation](CITATION.cff) · [Source provenance](SOURCE_PROVENANCE.md).

**Release scope:** V2.2.11 is an operational maintenance release. The original V2.2.10 release and historical research claims remain unchanged. See the maintenance notes and [test results](TEST-RESULTS.md) for qualification and limitations. This is exploratory research software, not production qualification.
