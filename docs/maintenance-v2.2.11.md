# V2.2.11 — Operational recovery and incident persistence

Scope: operational maintenance release. Base: the public V2.2.10 R1 tag (commit prefix `3dc0d7f`); the historical tag and research results must remain immutable.

## Why this patch exists

V2.2.10 deliberately blocks new requests when an interrupted provider operation cannot be verified as terminated. Its published installation guide acknowledges that there is no supported general recovery path. Its marker also lives under `/tmp`, which may not survive reboot or temporary-directory cleanup. The marker is a protection, not a bug to remove.

V2.2.11 introduces a durable per-user incident guard, retains the legacy guard and lock, and adds explicitly authorized post-reboot recovery through both the local WebUI and CLI. The browser has no sudo, service-restart or reboot capability. Only a verified change of Linux boot identity followed by a bounded, continuous quiet window can retire an uncertain incident. No automatic inference follows recovery. Legacy marker bytes must be preserved before reboot if migrating an existing incident.

## Scope

- `incident.py`: persistent guard, cooperative lock, private marker custody, atomic writes and guarded retirement.
- `recovery.py`: incident-specific consent, boot and provider verification, bounded observations and private recovery decision.
- `runtime.py`: existing in-flight marker operations now use durable + legacy custody. Memory thresholds, model attestation, request transport, generation budgets and owned unload logic are retained.
- `webui.py`, `index.html`: recovery-only session, status panel, authenticated recovery actions, server-side inference HOLD, CLI equivalent. No new native thinking control or intellectual intervention.
- Source and release manifests, tests, documentation and release version metadata updated. The intellectual engine, protocol, deterministic broker, original prompt strings, profile and research artifacts remain unchanged.

## Supported boundary and limitations

For ordinary Fedora users with a running local system Ollama service at the original default loopback endpoint. The user performs a normal Fedora reboot. No same-boot clearance procedure is claimed. Cooperative exclusion relies on sole use of the provider, a trusted local owner and working storage. Old workspaces cannot enforce the new durable guard and must not be used to bypass it; the V2.2.10 tag remains immutable. If a legacy marker was lost before migration, the patch cannot reconstruct it. Private recovery archives preserve exact marker bytes and decision evidence, not arbitrary files referenced by a marker. Original run directories are not modified; keep them separately.

See [installation and recovery](installation.md) for commands. See [known issue for V2.2.10](known-issue-v2.2.10.md) for suggested release advisory text.

## Qualification and limitations

The RC1 offline suite passed 48/48 tests in development, on the maintainer’s Fedora host, in the GitHub-derived maintenance checkout, and inside a fresh Fedora 44 KVM guest. A real Firefox WebUI exercise preserved a synthetic legacy incident, retained HOLD across an actual guest reboot, verified an idle Ollama 0.40.21 service and retired both active markers while retaining four historical evidence files. Recovery did not admit inference. No model weights were downloaded or native inference performed in the guest. The test does not establish recovery from an actual interrupted native request, native inference performance under the maintenance patch, same-boot recovery or all possible filesystem failures. Finalisation changes version metadata and documentation only, with corresponding checksum updates; the recovery logic is unchanged. See [test results](../TEST-RESULTS.md). Do not manufacture a real incident in the existing research workspaces merely to test recovery. Do not use an older runtime to bypass the durable marker. Any later V2.3 integration must be separately identified and reviewed; C01's frozen R1 comparator is not modified by this patch.
