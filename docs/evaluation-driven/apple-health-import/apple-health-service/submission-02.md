# Apple Health service submission 02

Development repair of evaluation 02 D05, ready for independent evaluation.

- Parent 00a21f98eed1a64718fdd0119eb2285e1930156a
- Tree 6b5338b1ca69f63c95d00515c4d4e13c72265e52
- Candidate 1fb78c5e5aba7dbd7f3e2672bf24264bf2973e0b

The shared Git index.lock was denied. HEAD stays at the parent with three source, test and documentation edits preserved. The real index is unchanged. I used a temporary index and object directory, verified a second index reconstructed from the full-index binary patch and checked the raw commit ID. Artifacts remain private under /private/tmp/apple-health-02.50AU0k. For authorized sealing use git read-tree on the parent in an isolated index, git apply --cached --binary on the patch, verify git write-tree, then git hash-object -w -t commit on the raw commit file and verify the candidate ID.

## SHA-256 manifest

SPEC 3.1, API v2, frozen contract and cases v1, evaluation 02, unchanged evaluator tests and repair artifacts follow.

```text
512bbbe8fc803b48598289d9147602c23460824d9ed964e904e483f3dce9f637  /Users/gaosboy/Projects/health-weave/docs/evaluation-driven/apple-health-import/apple-health-service/unit-spec.md
ddca3d630b3883180c4a2194b31a5d8bd05ce8aae2be2f7a86484829f3cd26dd  /Users/gaosboy/Projects/health-weave/docs/evaluation-driven/apple-health-import/apple-health-service/api-contract.md
8eb5d2c99df3f635e50581e3905cfa203a43ae8331a787037a2a456b2d29dba0  /Users/gaosboy/Projects/health-weave/docs/evaluation-driven/apple-health-import/apple-health-service/evaluation-contract-v1.md
a312b666edfc3afb098ba60dd68912cda8b0c4996c644d7ef7240cd68266bc94  /Users/gaosboy/Projects/health-weave/docs/evaluation-driven/apple-health-import/apple-health-service/evaluation-cases-v1.md
a071c334f4b4947686ea22ccd92f4ce7fb3ca721440260cbf6da8d23d2df95ce  /Users/gaosboy/Projects/health-weave/docs/evaluation-driven/apple-health-import/apple-health-service/evaluation-02.md
95712bd6e30f7bcb2ebd934482ac8e3fab8e508b5e62a0457a3a55d0c4724e5f  tests/evaluation/apple_health_service/launcher.py
5bcde126b2b0a53646d6e2e4b3b095bf21f03fd09535b18a6ae41e20ef954583  tests/evaluation/apple_health_service/test_preflight.py
1b4511b2b1789f54bf0bf0107fe349103f37f8733bd7c109c1fd878816da33a7  tests/evaluation/apple_health_service/test_service.py
384c153b727a59cc7e171785f84953b0d0e056d1aae7d29ab50b06423bed624c  /private/tmp/apple-health-02.50AU0k/submission-02.patch
2c1b4a51aff45a568c020945728aae31cd539f32665f0573ce63bf26c9a599b6  /private/tmp/apple-health-02.50AU0k/submission-02.commit
```

## Change

Store.ingest now checks the encrypted current revision when a changed UUID upsert arrives. A deletion remains the head within the same Owner, connection and native resource. The page keeps its raw archive and durable receipt, counts the accepted record, creates zero new revisions for it and links to the tombstone including outstanding work. The same path handles archived orphan recovery. Date and characteristic identities retain existing update behavior. No schema or projection changes. This prevents resurrection going forward and does not migrate histories already overwritten by the earlier candidate.

## Development verification

Used /Users/gaosboy/Projects/health-weave/.venv/bin/python from the assigned checkout with PYTHONPATH set to the checkout and PYTHONDONTWRITEBYTECODE=1. Real 127.0.0.1 TCP, temporary synthetic runtimes and key doubles only. No external traffic.

- The new test in tests/test_apple_health.py failed on the parent with one unexpected revision and passed after repair. It checks original and most recent stale content, duplicate receipts, archive byte equality, interrupted collection, two recoveries, reintegration, unchanged head, empty query, and isolation across Owners and native types.
- Ran evaluation-02.md reproduction verbatim over TCP. Fresh stream returned duplicate false and zero new revisions. Head remained revision 2 delete with zero public rows and zero pending before and after both offline operations.
- python -m unittest discover -s tests/evaluation/apple_health_service -p test_preflight.py -v passed 1/1. Same command without the pattern passed 15/15 with the default frozen launcher. Manifest hashes matched and evaluator files remain unstaged.
- python -m unittest discover -s tests passed 303/303. Separate discovery in tests/evaluation/apple_health_model passed 7/7. python -m pip check found no broken requirements. tests/apple_health_client.py passed.
- Temporary CLI demo succeeded with observations 60, 70, 80 and nonempty HTML and manifest. Git diff checks passed. Independent acceptance remains pending.
