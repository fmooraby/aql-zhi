# Subsequent exploratory WebUI observations

Not part of the 12 formal comparative cases. These ad hoc tests used the prompt “create a self contained html+css+ threejs of an interactive 3d solar system”. They exposed limitations outside the original reasoning tasks. No new qualification or promotion followed.

| Workflow | Generated tokens | Provider seconds | Outcome |
|---|---:|---:|---|
| Qwen single | 1834 | 190.05 | Complete protocol, syntax passes static inspection; browser functionality not independently established |
| R1 Qwen, final cap 2048 | 4666 | 525.65 | Final length NACK, initial draft recovered, invalid JavaScript |
| R1 Qwen, final cap 4096 | 6714 | 737.44 | Final length NACK, same initial draft recovered |
| Gemma single | 1758 | 134.26 | Complete protocol, invalid module mapping and typed-array runtime error |
| R1 mixed Gemma/Qwen/Spark | 2396* | 268.84* | Five ACKs; resource stop on final manager, no delivery, cleanup unverified |

*Only completed calls counted; last call consumption unknown. The mixed run crossed the swap-activity threshold (23.97 MiB/s against 16 MiB/s) with roughly 17 GiB available RAM. An uncertainty marker was retained, and subsequent session protection refused execution. The final screenshot did not establish a new completed inference or successful recovery.

In the two homogeneous R1 runs the first five recorded raw and normalized hashes matched; attempted final synthesis improved some code but remained truncated. Observations motivate constructive reasoning, synthesis efficiency and resource allocation research, rather than another R1 tuning cycle. These tests demonstrate partial cross-model interoperability and failure detection, not general intellectual superiority or completed heterogeneous delivery. General operational recovery is outstanding.
