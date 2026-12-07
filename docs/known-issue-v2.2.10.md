# Known issue: V2.2.10 uncertain-operation recovery

V2.2.10 may retain an uncertainty marker after a timeout, resource stop or ambiguous provider cleanup. This is intentional: it prevents new exploratory inference when safe termination has not been established. There is no general supported recovery command in V2.2.10. The marker is in `/tmp`; its absence after reboot or temporary-file cleanup does not by itself establish verified recovery.

If this occurs, stop initiating inference, close other Ollama clients, preserve the original marker and private run records, and seek maintainer guidance. Do not delete the marker, weaken the resource guard, or use another checkout to bypass HOLD. If the marker is already missing but a historical incident remains unresolved, do not assume recovery.

The separate V2.2.11 maintenance release provides persistent incident state and an explicit, verified post-reboot recovery path. See [installation and recovery](installation.md) for migration and recovery instructions. The original V2.2.10 release and research results remain unchanged. No private incident evidence should be published.
