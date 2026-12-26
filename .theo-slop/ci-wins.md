# Workflow execution costs

**0 verified low-risk wins. 0 execution seconds claimed.** Queue time excluded.

CI runs one editable install and one unittest discovery. The installed command is exercised over stdio. Per-ref cancellation and a 15 minute timeout are present. setup-uv manages uv and its default cache behavior. No explicit cache disable, Nix, Cargo, forced single-job setting or source-built CI utility appears in either workflow. No measured incremental cache saving is available.

Release is manual with a concurrency group and job timeouts of 45, 10, 15, 15 and 10 minutes. The check job builds distributions for validation before tagging. The build job builds from the pushed tag with read-only permissions. Reusing the first output would change the provenance of published artifacts.

Four local `uv build` runs on the base checkout with CPython 3.14.10 and uv 0.13.9 took 2.340211069, 2.580709460, 2.639010142 and 2.318488561 seconds. Median gross cost per build was 2.460460265 seconds. This excludes artifact transfer and runner setup. The workflow pins uv 0.14.0, so these VM measurements do not establish a net Actions saving. Keep both builds.

All uses references are release tags. No workflow or lock changes.

WORKFLOW_ACTIONS_LOCK_NEEDED: no

## Local measurement

Run with the project environment active.

```python
import subprocess,time,tempfile
with tempfile.TemporaryDirectory() as d:
 for i in range(4):
  start=time.perf_counter_ns()
  subprocess.run(['uv','build','--out-dir',d],check=True,stdout=subprocess.PIPE,stderr=subprocess.PIPE)
  print(time.perf_counter_ns()-start)
```
