# Implementation Plan: v3.12.7 — Correct Startup Pipeline & Offline Survival

## Overview
Fix the startup pipeline to correctly handle:
1. **Offline survival**: `check_deps` must not call network APIs (GitHub API) for bgutil classification
2. **Race condition prevention**: Sequential execution (deps → upgrade → prewarm) instead of parallel
3. **Build skipping**: `built_server.js` exists → prewarm skips npm ci + tsc (1ms)
4. **Correct status mapping**: `built_server.js` missing + node exists → "WARN"/"SKIP" (not "FAIL")
5. **READY gate**: `upgrade_done` only required when stale exists; otherwise `deps_ok ∧ pot_ready` sufficient

## Architecture Decisions
- **Offline-first**: `check_deps` uses 0ms local filesystem scan only; network calls only in UpdateWorker
- **Sequential pipeline**: deps check → upgrade check → prewarm (serialized via signals)
- **Status normalization**: "FAIL" only for missing node; "WARN" for build-needed bgutil; "OK" for ready
- **READY gate**: `can_emit_ready() = deps_ok ∧ upgrade_done ∧ pot_ready`; `upgrade_done` auto-set when no stale

## Task List

### Phase 1: updater.py — check_deps() bgutil status normalization
- [ ] Task 1.1: Replace `latest_server_ver()` call with local `built_server.js` + `node` existence check
- [ ] Task 1.2: Status mapping: `built_server.js` exists + node OK → "OK"; missing + node OK → "WARN"; node missing → "FAIL"
- [ ] Task 1.3: Remove `latest_server_ver()` import and call; no network in `check_deps()`

**Verification:**
- [ ] `pytest tests/test_download_pipeline.py::TestPotProviderFacade::test_check_deps_single_call -xvs`
- [ ] `pytest tests/ -k "updater" -x`

**Files:** `chzzktube/infra/updater.py`

### Phase 2: main_window.py — Pipeline orchestration
- [ ] Task 2.1: `__init__` — conditional prewarm: start only if `pot_status == "OK"` (else defer)
- [ ] Task 2.2: `_on_update_check_done` — split: stale 없으면 즉시 `report_upgrade(True, "")` + prewarm; stale 있으면 upgrade worker 기동
- [ ] Task 2.3: `_on_upgrade_done` — upgrade 완료 후 `ensure_ready("prewarm")` 호출

**Verification:**
- [ ] `pytest tests/test_startup_gate_regressions.py -xvs`
- [ ] `pytest tests/test_coordinator.py -xvs`

**Files:** `chzzktube/ui/main_window.py`

### Phase 3: startup_state.py — READY gate (already done)
- [ ] Task 3.1: Verify `can_emit_ready()` uses `deps_ok ∧ upgrade_done ∧ pot_ready` (no `upgrade_done` bypass)

**Verification:**
- [ ] `pytest tests/test_coordinator.py -xvs`

**Files:** `chzzktube/control/startup_state.py` (already modified)

### Phase 4: Tests — Coverage
- [ ] Task 4.1: Add `test_ready_when_stale_and_pot_update` to `test_coordinator.py`
- [ ] Task 4.2: Add `test_ready_offline_pot_ok_no_stale` to `test_coordinator.py`
- [ ] Task 4.3: Verify `test_startup_gate_regressions.py` passes with new logic

**Verification:**
- [ ] `pytest tests/test_coordinator.py tests/test_startup_gate_regressions.py -xvs`

**Files:** `tests/test_coordinator.py`, `tests/test_startup_gate_regressions.py`

### Phase 5: Full Regression
- [ ] Task 5.1: Full test suite passes (403 tests)

**Verification:**
- [ ] `pytest tests/ -q`

---

## Risks and Mitigations

| Risk | Impact | Mitigation |
|------|--------|------------|
| Offline `check_deps` misclassifies bgutil | High | Task 1.1: 0ms local scan only |
| Race condition prewarm vs upgrade | High | Sequential pipeline via signals |
| `pot_ready` not set after upgrade | High | `_on_upgrade_done` calls `ensure_ready("prewarm")` |
| `FAIL` status breaks upgrade flow | Medium | Status "WARN" for build-needed |

---

## Open Questions
- None — all decisions made in plan phase.