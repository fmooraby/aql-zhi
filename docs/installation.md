# Installation and exploratory use

## Requirements

Fedora Linux (tested offline on 45 and 44), ordinary non-root account, Python 3, jsonschema 4.x, local Ollama at `http://127.0.0.1:11434`, installed completion-capable model(s). Default model tag: `qwen3.5:9b`. The historical research model digest is recorded in methodology; a current tag can refer to different weights. No weights are bundled. Install Ollama separately from https://ollama.com/ and follow its instructions; keep the server local. Review model licence and system resource needs first.

From the repository root:

```sh
python3 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.txt
sha256sum -c SOURCE-SHA256SUMS
python -I -B webui.py verify
python -B -m unittest -v test_webui test_recovery
```

The offline test suite uses synthetic model responses. An HTTP 403 in the authorization negative test is expected. The manifest checks consistency, not authenticity; changes to covered files require deliberate regeneration and review. `RELEASE-SHA256SUMS` covers the distributed release files except itself.

## Native exploratory WebUI (optional; not required for publication verification)

1. Close other Ollama clients, including coding assistants. Check `ollama ps` is empty and that the maintenance recovery status is clear. Leave the local Ollama service idle. If an incident exists, follow the recovery procedure below before admitting any inference. Do not manually remove a marker or assume an idle snapshot establishes recovery.
2. If needed, separately install a suitable model using Ollama's own commands (for example `ollama pull qwen3.5:9b`). This is an explicit download, not part of offline checks.
3. Start `python -I -B webui.py serve`. Read the session scope; type `AUTHORIZE DEV5 WEBUI SESSION` only to admit a new local exploratory session. Open `http://127.0.0.1:8765/` (not `localhost`). A session expires after eight hours.
4. Select models and caps, enter an objective and optional supporting evidence. Each case requires separate consent (`RUN HIERARCHY` or `RUN SINGLE`). Run conditions separately. Default caps: L1 initial 2048/final 2048; L2 plan 1024/review 1536; L3 1024 each; standalone 2048. Each configurable cap is 64–8192. Context 32768, temperature zero, thinking disabled.
5. Inspect delivery status, token counts and evidence. Answers are unverified; recovery drafts are not completed synthesis. Generated code must be reviewed before execution. The UI saves raw evidence locally under `~/.local/state/aql-zhi/runs/`, which may contain confidential prompts. Do not commit it or publish it without review.
6. After normal completion, stop the idle workbench with Ctrl+C. Closing a browser tab does not cancel inference. Do not assume cancellation or a resource stop means the provider is idle.

## Operational recovery (V2.2.11)

Recovery is a separate user-authorized operational procedure, not a model request. The new durable guard is `~/.local/state/aql-zhi/recovery/uncertain.json`. The legacy guard remains `/tmp/gvs5h-native-<uid>/uncertain.json`. Normal execution uses both cooperative locks. The persistent guard is written before sending an inference request and retained on uncertain execution. A verified, owned normal unload retires the ordinary in-flight guard; an interrupted request cannot use that path.

**Do not mix native runs from this release with V2.2.10 or earlier experimental runners.** Older code does not consult the new durable guard. The immutable R1 checkout is a research reference, not a workaround for HOLD. A legacy marker that disappeared before installing this release cannot be reconstructed automatically. If there was an unresolved historical incident and its marker is already missing, do not infer until its evidence and recovery have been separately reviewed.

### WebUI recovery (recommended)

1. Close all other Ollama clients. Stop any idle old workbench using Ctrl+C. Leave the local Ollama service running. Do not stop an active inference blindly or manually delete lock files.
2. From this maintenance checkout, start `python -I -B webui.py serve --recovery-only`. Type `AUTHORIZE RECOVERY ONLY SESSION`. Open `http://127.0.0.1:8765/`. Both inference buttons are disabled server-side for this session. A regular workbench also exposes the panel after a failed case.
3. Click **Check recovery status**. If the panel requests preparation, click **Preserve legacy incident**, confirm exclusive use and type `PRESERVE INCIDENT BEFORE REBOOT`. The original marker bytes are archived and the durable HOLD is created. Do this **before rebooting**. If the panel says an incident is already durable, no preparation is needed.
4. When the panel reports that a reboot is required, save other work, close the idle workbench normally and restart Fedora through its usual system menu. The WebUI will not restart the machine or request administrator privileges. Leave all other Ollama clients closed after login.
5. Restart the recovery-only workbench. The panel must report a new boot and offer **Verify recovery after reboot**. Confirm exclusive use, type `VERIFY RECOVERY AFTER REBOOT` and allow the bounded verification to finish. The tool verifies the same incident under both locks, a stable running local system Ollama service, empty residency, no visible runner or incomplete process visibility, and 30 continuous seconds of zero swap activity with at least 6 GiB available RAM and no swap rate above 16 MiB/s. The observation deadline is 150 seconds, with separately bounded provider probes. Any refusal retains HOLD; inspect its cause, not an automatic retry.
6. Success reports `RECOVERY VERIFIED — ACTIVE MARKER RETIRED; NATIVE NOT ADMITTED` with a private archive directory and decision SHA-256. Only then stop the recovery-only workbench and explicitly admit a **new** ordinary session if you intend to run inference. The recovery action never resumes inference automatically. Original run records remain at their original private locations; keep them and the recovery archive. The browser does not read or copy arbitrary run paths.

### Equivalent CLI recovery

Use the same ordinary Fedora account and close other Ollama clients. Stop the WebUI normally first. Commands invoke the same verifier and require the same typed consent as the UI:

```sh
python -I -B webui.py recovery-status
# Only if status is prepare-required:
python -I -B webui.py recovery-prepare --exclusive
# If status is reboot-required, reboot Fedora normally outside the program.
# After reboot, when status is ready:
python -I -B webui.py recover --exclusive
```

Do not run a command simply because it appears here; follow the actual status and keep the incident and decision evidence private. An unchanged boot, marker mismatch, inaccessible evidence, nonempty residency, unstable service or unavailable measurement causes refusal. If a malformed or unsupported legacy marker cannot be imported, preserve it and seek maintainer assistance. Do not clear it by hand.

## Operational limitations

The runtime requires exclusive use of the local provider. The per-user cooperative locks do not prevent arbitrary external clients or other users from contacting Ollama. Recovery is supported for the default loopback endpoint with a running system `ollama.service` on Fedora. This release deliberately uses a verified full system reboot as the supported recovery boundary; it does not automate privileged service restarts or promise same-boot recovery. Persistent records assume functioning local storage and an ordinary trusted account; they are not tamper-proof against an owner deliberately deleting files, nor a substitute for backups. A disk or permissions failure blocks recovery rather than guaranteeing successful restoration. Resource thresholds, context admission, the original R1 request route and native thinking policy remain unchanged.

The maintenance release candidate passed offline checks and the live WebUI synthetic legacy-incident recovery lifecycle across an actual Fedora 44 guest reboot. No real interrupted native request or live inference under this patch was exercised in that qualification. No fresh registered native admission is supplied. Do not expose this local-only service to a network or treat it as production-ready.
