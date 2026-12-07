# V2.2.11 RC1 offline verification

- Original public V2.2.10 `SOURCE-SHA256SUMS` (14 entries) and `RELEASE-SHA256SUMS` verified against the handover before changes.
- Candidate `python -I -B webui.py verify`: 16 source entries verified; registered research HOLD unchanged.
- `python -B -m unittest -v test_webui`: 16/16 passed; real request transport exercised only against synthetic loopback responses. The combined shell tool hit its time limit after the final suite had written `Ran 16 tests ... OK`; the log records normal test success. A separate earlier regression run also passed all 16.
- `python -B -m unittest -v test_recovery`: 32/32 passed; test state directories and mock boot, provider and resource observations only. Includes legacy and durable lock contention, malformed and symlink marker refusal, simulated reboot, preserved marker bytes, stale consent fingerprint, archive tampering, resource failures, failure rollback, HTTP authorization and inference gating.
- Chromium headless DOM test: synthetic fetch adapter exercised legacy import, reboot-required, recovery-ready, successful recovery without native admission, fresh-session gating, failed status, consent body, incident fingerprint, mobile-width layout and no uncaught JavaScript errors. No actual Ollama or privileged service commands.
- Frozen intellectual engine, protocol, audit, deterministic broker, managed runtime wrapper, profile, other unmodified implementation files and historical public research materials compared byte-for-byte.

No native inference, real provider recovery, actual Fedora reboot or public GitHub modification was performed. The actual GitHub tag was inaccessible in the preparation environment; the handover's verified public snapshot is the base. Local candidate verification and separate live recovery qualification remain required. This is a candidate, not a published release.


## Maintainer qualification — 7 December 2026

- Physical Fedora checkout: all 51 release manifest entries and 16 source entries verified; 48/48 offline tests passed; recovery-only Firefox WebUI reported no active incident.
- GitHub-derived checkout: public `v2.2.10` tag (commit prefix `3dc0d7f`) verified, maintenance patch applied cleanly, manifests verified and 48/48 offline tests passed.
- Fresh Fedora 44 KVM guest (Python 3.14.3, Ollama 0.40.21, no installed models): release/source integrity verified and 48/48 offline tests passed.
- Live recovery exercise: explicitly labelled synthetic legacy marker created; WebUI detected HOLD and required exclusive use and typed consent. Preservation produced a durable marker and an archived preparation record; recovery was unavailable before reboot. A normal guest reboot changed the boot ID while the persistent marker hash remained unchanged. WebUI detected the new boot, accepted explicit consent and reported `RECOVERY VERIFIED — ACTIVE MARKER RETIRED; NATIVE NOT ADMITTED` after observation.
- Final evidence inspection: both active marker paths absent; archived legacy marker, preparation, durable marker and decision present. The archived marker hashes matched the earlier recorded marker hashes and the decision SHA-256 matched the UI. Ollama service active, no resident models. Observations are maintainer terminal and browser evidence, not independent third-party certification.
- No native inference occurred in the guest. The test covers a synthetic legacy incident through the real post-reboot WebUI lifecycle, not interruption of a real model request or real native inference under the patch. No production qualification or new intellectual claim is made. Registered research remains HOLD.

## Release finalisation checks

- Version labels and documentation updated from RC1; no recovery or intellectual logic changed. All 16 source and 51 release entries verified; finalisation offline suite passed 48/48 in the preparation environment. Maintainer should repeat these checks in the Git checkout before tagging.
