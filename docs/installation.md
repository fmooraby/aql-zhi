# Installation and exploratory use

## Requirements

Fedora Linux (tested offline on 45), ordinary non-root account, Python 3, jsonschema 4.x, local Ollama at `http://127.0.0.1:11434`, installed completion-capable model(s). Default model tag: `qwen3.5:9b`. The historical research model digest is recorded in methodology; a current tag can refer to different weights. No weights are bundled. Install Ollama separately from https://ollama.com/ and follow its instructions; keep the server local. Review model licence and system resource needs first.

From the repository root:

```sh
python3 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.txt
sha256sum -c SOURCE-SHA256SUMS
python -I -B webui.py verify
python -B -m unittest -v test_webui
```

The offline test suite uses synthetic model responses. An HTTP 403 in the authorization negative test is expected. The manifest checks consistency, not authenticity; changes to covered files require deliberate regeneration and review. `RELEASE-SHA256SUMS` covers the whole candidate except itself.

## Native exploratory WebUI (optional; not required for publication verification)

1. Close other Ollama clients, including any coding assistants. Check `ollama ps` is empty and no uncertainty marker is active. Leave the local Ollama service idle. Do not remove a marker or assume an idle snapshot establishes recovery.
2. If needed, separately install a suitable model using Ollama's own commands (for example `ollama pull qwen3.5:9b`). This is an explicit download, not part of offline checks.
3. Start `python -I -B webui.py serve`. Read the session scope; type `AUTHORIZE DEV5 WEBUI SESSION` only to admit a new local exploratory session. Open `http://127.0.0.1:8765/` (not `localhost`). A session expires after eight hours.
4. Select models and caps, enter an objective and optional supporting evidence. Each case requires separate consent (`RUN HIERARCHY` or `RUN SINGLE`). Run conditions separately. Default caps: L1 initial 2048/final 2048; L2 plan 1024/review 1536; L3 1024 each; standalone 2048. Each configurable cap is 64–8192. Context 32768, temperature zero, thinking disabled.
5. Inspect delivery status, token counts and evidence. Answers are unverified; recovery drafts are not completed synthesis. Generated code must be reviewed before execution. The UI saves raw evidence locally under `~/.local/state/aql-zhi/runs/`, which may contain confidential prompts. Do not commit it or publish it without review.
6. After normal completion, stop the idle workbench with Ctrl+C. Closing a browser tab does not cancel inference. Do not assume cancellation or a resource stop means the provider is idle.

## Operational limitations

The runtime requires exclusive use of the local provider, maintains a cooperative per-user lock and enforces conservative memory/swap thresholds. A resource stop can leave `/tmp/gvs5h-native-<uid>/uncertain.json`. A failed operational session blocks new requests; a new session does not bypass a persistent marker. The legacy `recover.py` is not part of this distribution; there is no general supported clearance path in V2.2.10. Preserve the marker and evidence and stop experimenting if this occurs. Do not delete the marker, bypass the lock or weaken guards. General recovery is deferred to future development.

The reduced distribution has passed offline tests on Fedora but has not been qualified for complete native inference; the frozen historical engine completed the registered comparative research separately. No fresh registered native admission is supplied. Do not expose this local-only service to a network or treat it as production-ready.
