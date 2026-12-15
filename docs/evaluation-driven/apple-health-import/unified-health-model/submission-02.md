# unified-health-model · Development submission 02

## Candidate and handoff

Assigned checkout `/Users/gaosboy/Projects/health-weave/docs/evaluation-driven/apple-health-import/.local/worktrees/unified-health-model/development`.

| Object | Git ID |
| --- | --- |
| Isolated commit | `09b1f21db1851d3e8fe4516a98e315edeeab0562` |
| Tree | `ccbb02300683df8a3c8a309fd0e6c9b72ded6c2b` |
| Parent and current checkout HEAD | `932bf8f93b304a80a04d15c735881035445f5cbc` |

Git could not create `/Users/gaosboy/Projects/health-weave/.git/worktrees/development2/index.lock` (Operation not permitted). The main agent must seal the commit. The real index is unchanged. The only tracked edits are core/engine/channel_integration.py, core/engine/sleep.py, docs/design/health-model.md and tests/test_unified_health.py. Both frozen scripts remain untracked and unchanged.

I reviewed the staged diff in an isolated index and created the object with git commit-tree in a temporary object directory. Applying the incremental patch in a second index at the parent reproduced the tree. The candidate matches the checkout and diff checks passed against the parent and unit baseline.

| Artifact | SHA-256 |
| --- | --- |
| `/private/tmp/hw-model-02.HpZX3pSA/submission-02.patch` | `e5402fdbb268d9836f64746de2128224f1bc10fdba0cc8a56a9cbb16cad6e728` |
| `/private/tmp/hw-model-02.HpZX3pSA/submission-02.commit` | `a8531eed2e11e66735d32958784c8155cfdfd25c83bcfa839dd16873c421d4df` |

With Git write access in the assigned checkout, the following reconstructs and verifies the exact commit before moving the branch. It assumes the edits remain in place and the real index still matches the parent.

```bash
set -e
T=/private/tmp/hw-model-02.HpZX3pSA
test "$(git rev-parse HEAD)" = 932bf8f93b304a80a04d15c735881035445f5cbc
git diff --cached --exit-code
shasum -a 256 "$T"/submission-02.*
git apply --cached "$T/submission-02.patch"
git diff --cached --check
git diff --cached --stat
test "$(git write-tree)" = ccbb02300683df8a3c8a309fd0e6c9b72ded6c2b
candidate=$(git hash-object -w -t commit "$T/submission-02.commit")
test "$candidate" = 09b1f21db1851d3e8fe4516a98e315edeeab0562
git diff --exit-code "$candidate" --
```

## Inputs verified

| Sibling document | Version | SHA-256 |
| --- | --- | --- |
| unit-spec.md | 3.1 | e5fbd8b0bf243d6305c7f2d2c28cce60a2cc4f40c3063d61fbaba83afd003acb |
| evaluation-contract-v1.md | 1 | 5caaf72ac8ae80a4336963a8497c0461b8067542e1a1402e2b49e637d37b0337 |
| evaluation-cases-v1.md | 1 | 369c1c38c1dc63105cf5520f558ffe7196ee37792bb9ef4967cc483a8e845103 |
| evaluation-01.md | 01 | c2c5f2d15f6c5ea5be8a16727b70a0b26455d884c02171f5f911682d017de987 |

## Repairs and binding

F1 reproduced before repair. Sleep window integration now persists Projection.field_states as source_field_states in the record provenance and health.explain. Recalculation starts from this evidence. Effective query and explanation states remain distinct for unknown, explicit_null, unreadable and not_reported. Complete coverage supplies 600 seconds with present and coverage in the regression. Withdrawal restores the original state and missing total on the same ID. Reported zero stays present with reported basis. The calculation rule remains sleep-union-v1. total_basis describes the value's origin, so it remains not_reported when no total is available.

F2 reproduced before repair. Standalone absolute stages now go through assignment even without native_source or sleep_id. The unanchored 123-second offset returned None initially and after restart, offline reintegration and rebuild. Revising an associated stage to lose its source cleared its 600-second offset and removed membership. Withdrawing the window left the stage queryable without an offset. Legacy relative stages and offsets anchored to a single co-projected episode retain their existing representation.

The public input contracts and SyntheticChannel binding in submission-01.md are unchanged. No database migration was added. Source states already discarded by the previous implementation require reprocessing the original projection with a fresh integrator version. Native parsing, real authorization and synchronization remain outside scope.

## Development verification

Shared Python 3.15.2 at `/Users/gaosboy/Projects/health-weave/.venv/bin/python` with PYTHONPATH set to the checkout and PYTHONDONTWRITEBYTECODE=1. Verified core.bootstrap resolved here. Temporary synthetic stores and synthetic loopback only.

- Both executable checksums in evaluation-cases-v1.md matched before and after. Ran the evaluation-01.md minimal reproduction before and after repair.
- Contract unittest discovery under tests/evaluation/apple_health_model passed 7/7. Both frozen run(factory) scenarios completed using stdin `factory=runpy.run_path("tests/test_unified_health.py")["SyntheticChannel"]`.
- Development discovery with `-s tests -p test_unified_health.py -v` passed 9/9 including both new regressions. Full discovery with `-s tests` passed 298/298.
- pip check passed with a cache permission warning. Temporary CLI demo and reopened public query verified 60, 70, 80 and mean 70. HTML and manifest were nonempty.

Independent acceptance remains pending.
