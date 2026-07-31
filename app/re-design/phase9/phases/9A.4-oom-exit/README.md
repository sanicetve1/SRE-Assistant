# Phase 9A.4 / 9A.5 — OOMKilled + exit codes

Extract last termination reason/exit code into `PodInfo`. Exit 137 → `OOMKilled` symptom and `oom_killed` cause. Other non-zero exits support `crash_loop`.
