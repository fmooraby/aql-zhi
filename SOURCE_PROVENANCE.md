# Source provenance and distribution changes

Current disposition: the final private publication candidate applies the approved licence scope in NOTICE.md and retains the R2 runtime and interface byte-for-byte. Earlier review notes below are historical.

## Inputs verified

The original ZIP sidecars matched; all 571 frozen R1 manifest entries and all eight original WebUI manifest entries passed SHA-256 verification after fresh extraction. Originals were not edited.

- `GVS5H_V2.2.10_DEV5_HELD_R1.zip` — `0189da5d4313c1ff5d54cd2f7f86b6ae048e1d864479d58ceda85bbf928e57f4`
- `GVS5H_DEV5_R1_WEBUI.zip` — `1673fcff44db91258df367470f04e77a21eba061fbe0688f65bf4237453fc01b`

Frozen R1 manifest SHA-256: `daaf6babb4001f240aee590a44a02aa3a465d0a467f8b5544bab38fdc72611cc`.

## Byte-identical files

| Path | SHA-256 |
|---|---|
| `contracts.py` | `db3cc1bcec7f71098fb4f0660f613637c03c55dd09590ddff898544f947bc752` |
| `runtime.py` | `0fe79cbaa622ac84c05bed3677f2dce3749fcf5ee241de4aa5e906cca1259965` |
| `planner.py` | `5d94f09dfc1f550a14dbfe21aa005c34706427d8c58c1b86d107a78231d9bef8` |
| `schemas.py` | `77a9da64fba216ff6005012678dd1f9a24e4302d4c85948c0981fae33c2ffa76` |
| `stage2210/__init__.py` | `e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855` |
| `stage2210/broker_core.py` | `b71245bcf58ce9860d7a302590b551cedfc90ffe04b298b3e154278bd592b2a8` |
| `dev5/__init__.py` | `e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855` |
| `dev5/engine.py` | `4d82cba3bf82b52dc5adf43a2d255115e611cc65a2a92e9c960a966a74fbbe80` |
| `dev5/protocol.py` | `1e4cbeb0089203d51b9b86e28a899bfcdaaf63ab0f4c7241f362eefc912ba9fb` |
| `dev5/audit.py` | `62f789a63635066041e7fb5fffd23303311270a416197d09b532222829af8501` |

`managed_runtime.py` extracts the `ManagedRuntime` class verbatim from `stage2210_release/launcher.py`, with its three required imports. The historical launcher, predecessor controllers, registration/admission tools, pilot plans, raw evidence and historical test corpora are not included. The retained broker core and its planner/schema dependencies are copied unchanged; this is a distribution reduction, not an algorithm rewrite.

`default_profile.json` derives from the frozen R1 default settings; the registered task path, role/digest file paths, and registered model-digest binding are removed from the template. The original WebUI already replaced these for exploratory cases. Installed model digests are still selected/checked at run time. `webui.py` replaces frozen archive coupling with a new 14-file source manifest, relocates evidence outside the checkout, and retains historical reference identity separately from the new public manifest. The new manifest is a consistency check, not an authentication signature. Only display titles in `index.html` were renamed. The test suite is adapted from the original WebUI and synthetic fixture code; historical regression coverage is not claimed.

No host-specific research authorizations, machine identifier or raw run directories are included. A targeted text scan for the known personal paths, machine hash and admission identifiers returned no matches; this is not a comprehensive privacy or copyright clearance.

## Verification

- New source manifest: 14/14 passed.
- Offline WebUI tests: 16/16 passed, including same-model and mixed-model synthetic transport, explicit consent, truncation and uncertainty handling.
- JavaScript syntax: Node.js `--check` passed.
- Separate exact comparison in the preparation environment: original and reduced WebUI configurations, 12 hierarchical requests (homogeneous and heterogeneous synthetic tasks), one standalone request, mock dispositions and delivered answers matched byte-for-byte in canonical sorted JSON. This does not establish native output equivalence for arbitrary models/tasks.
- No native Ollama inference, Fedora execution, independent qualification or browser interaction performed on this candidate.

## Licensing

Historical research provenance describes an independent Python implementation inspired by GVS5H, not a full code-clone or legal audit. The actual retained source and dependency notices still require review before any public licence is assigned. Preferred licence for eligible original software: AGPL-3.0, subject to owner decision and compatibility review. No licence file is included at this review stage.

## Private review R2 — presentation only

Derived from private review R1. The Fedora screenshot supplied by the owner reports the R1 ZIP and 14 source entries verified and all 16 offline tests passed. R2 changes only `index.html`, this document, README and the regenerated source manifest. The owner-approved vector logo is embedded directly as SVG paths; the original JavaScript and every Python file and profile are byte-identical to review R1. Corrected an extra closing HTML tag after L2 so all four model cards belong to the responsive grid. No changes to native admission, resource protection or recovery. No native inference performed for R2.

R2 local verification: all 14 source checks and 16 offline tests passed. Chromium live loopback navigation was blocked by the preparation environment; an offline Chromium DOM test using a synthetic fetch adapter verified the SVG logo, four model cards, default caps, budget updates, both consent submissions, result rendering, mobile width and absence of uncaught JS errors. Separate HTTP tests exercised the actual handler. Native Fedora/browser operation remains unverified for R2.

## Final private publication candidate

Owner approved proposed licensing in the conversation; public attribution uses the GitHub handle provisionally. See NOTICE.md for scope and remaining rights confirmation. All 21 previous files except README.md and this provenance document remain byte-identical to Private Review R2. Fedora owner supplied screenshots showing R2 ZIP and 14 source entries verified, 16 offline tests passed in 3.613 seconds. No native inference or recovery performed for this candidate. Documentation and curated research material added; original private archives remain separate. The original article PDF is preserved unchanged as a historical publication draft; its figures include reserved branding and the repository link was not yet known when authored.


## V2.2.11 RC1 — operational maintenance candidate

Derived from the public V2.2.10 snapshot preserved in the maintainer handover. Its 14 source and full release manifest entries were verified before editing. This candidate adds `incident.py` and `recovery.py`, integrates their guard and recovery interface into `runtime.py`, `webui.py` and `index.html`, and updates tests and maintenance documentation. The engine, communication protocol, audit, managed cleanup wrapper, broker, profiles and historical research materials are byte-identical to that snapshot. Version and source manifest metadata identify the maintenance candidate without rewriting the V2.2.10 research record. No private incident archives, model weights or historical approvals are included. Live GitHub tag retrieval was unavailable in the preparation environment; verify the base against the intended public tag before publication. No new native inference or live service recovery was performed in preparing this candidate.


## V2.2.11 — release finalisation

The maintainer cloned the public `v2.2.10` tag (commit prefix `3dc0d7f`), verified its source and release manifests, applied the RC1 patch cleanly and repeated all 48 offline tests successfully. Local Fedora and isolated Fedora 44 KVM guest verification also passed. The guest exercised WebUI recovery with a synthetic legacy incident and a real guest reboot, without native inference. Finalisation updates documentation, version labels and manifests only; the RC1 recovery implementation and R1 intellectual engine, protocol and deterministic broker are unchanged. See `TEST-RESULTS.md` for scope and limitations.
