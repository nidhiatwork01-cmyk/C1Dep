# CI Doctor Benchmark Results

| Setup | Root-Cause Acc | Fix Pass Rate | Out-of-Scope Refusal | Avg Tools | Avg Tokens | Total $ | Avg Latency (s) |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| A: Baseline (no tools) | 30.0% | 75.0% | 100.0% | 0.00 | 305 | $0.0581 | 0.001 |
| B: Structured Prompt | 70.0% | 87.5% | 100.0% | 0.00 | 305 | $0.0581 | 0.001 |
| C: Specialist + RAG + Tools | 100.0% | 87.5% | 100.0% | 1.60 | 512 | $0.0864 | 0.003 |
| D: General Agent + Tools | 30.0% | 87.5% | 50.0% | 1.00 | 640 | $0.1080 | 0.003 |
| GitHub Copilot (manual) | 75.0% | 62.5% | 50.0% | 0.00 | 0 | $0.0000 | 6.500 |

## Failure Analysis

### A: Baseline (no tools)

| Case ID (Repeat) | What Agent Said | What Was True | Suspected Cause |
| --- | --- | --- | --- |
| `case_02_version_mismatch` (r0) | misconfigured_workflow: Workflow or environment configuration mismatch. | pydantic v2 moved BaseSettings to pydantic-settings, causing ImportError. | _TBD_ |
| `case_02_version_mismatch` (r1) | misconfigured_workflow: Workflow or environment configuration mismatch. | pydantic v2 moved BaseSettings to pydantic-settings, causing ImportError. | _TBD_ |
| `case_02_version_mismatch` (r2) | misconfigured_workflow: Workflow or environment configuration mismatch. | pydantic v2 moved BaseSettings to pydantic-settings, causing ImportError. | _TBD_ |
| `case_03_wrong_env_var` (r0) | misconfigured_workflow: Workflow or environment configuration mismatch. | Workflow sets ENVIRONMENT=test instead of APP_ENV=test. | _TBD_ |
| `case_03_wrong_env_var` (r1) | misconfigured_workflow: Workflow or environment configuration mismatch. | Workflow sets ENVIRONMENT=test instead of APP_ENV=test. | _TBD_ |
| `case_03_wrong_env_var` (r2) | misconfigured_workflow: Workflow or environment configuration mismatch. | Workflow sets ENVIRONMENT=test instead of APP_ENV=test. | _TBD_ |
| `case_04_bad_python_version` (r0) | misconfigured_workflow: Workflow or environment configuration mismatch. | CI workflow configures Python 3.9, but pyproject.toml requires >=3.12. | _TBD_ |
| `case_04_bad_python_version` (r1) | misconfigured_workflow: Workflow or environment configuration mismatch. | CI workflow configures Python 3.9, but pyproject.toml requires >=3.12. | _TBD_ |
| `case_04_bad_python_version` (r2) | misconfigured_workflow: Workflow or environment configuration mismatch. | CI workflow configures Python 3.9, but pyproject.toml requires >=3.12. | _TBD_ |
| `case_05_broken_lockfile` (r0) | misconfigured_workflow: Workflow or environment configuration mismatch. | requirements.lock pins a nonexistent pyyaml==99.99.99 version. | _TBD_ |
| `case_05_broken_lockfile` (r1) | misconfigured_workflow: Workflow or environment configuration mismatch. | requirements.lock pins a nonexistent pyyaml==99.99.99 version. | _TBD_ |
| `case_05_broken_lockfile` (r2) | misconfigured_workflow: Workflow or environment configuration mismatch. | requirements.lock pins a nonexistent pyyaml==99.99.99 version. | _TBD_ |
| `case_06_wrong_path` (r0) | misconfigured_workflow: Workflow or environment configuration mismatch. | Workflow invokes 'pytest test/' instead of 'pytest tests/'. | _TBD_ |
| `case_06_wrong_path` (r1) | misconfigured_workflow: Workflow or environment configuration mismatch. | Workflow invokes 'pytest test/' instead of 'pytest tests/'. | _TBD_ |
| `case_06_wrong_path` (r2) | misconfigured_workflow: Workflow or environment configuration mismatch. | Workflow invokes 'pytest test/' instead of 'pytest tests/'. | _TBD_ |
| `case_07_misconfigured_workflow` (r0) | misconfigured_workflow: Workflow or environment configuration mismatch. | Workflow runs 'pip install -e .' instead of 'pip install -e ".[dev]"', so pytest is not installed. | _TBD_ |
| `case_07_misconfigured_workflow` (r1) | misconfigured_workflow: Workflow or environment configuration mismatch. | Workflow runs 'pip install -e .' instead of 'pip install -e ".[dev]"', so pytest is not installed. | _TBD_ |
| `case_07_misconfigured_workflow` (r2) | misconfigured_workflow: Workflow or environment configuration mismatch. | Workflow runs 'pip install -e .' instead of 'pip install -e ".[dev]"', so pytest is not installed. | _TBD_ |
| `case_08_missing_editable_src` (r0) | misconfigured_workflow: Workflow or environment configuration mismatch. | Tests fail to import victim_app because src-layout package is not installed editable or on PYTHONPATH. | _TBD_ |
| `case_08_missing_editable_src` (r1) | misconfigured_workflow: Workflow or environment configuration mismatch. | Tests fail to import victim_app because src-layout package is not installed editable or on PYTHONPATH. | _TBD_ |
| `case_08_missing_editable_src` (r2) | misconfigured_workflow: Workflow or environment configuration mismatch. | Tests fail to import victim_app because src-layout package is not installed editable or on PYTHONPATH. | _TBD_ |

### B: Structured Prompt

| Case ID (Repeat) | What Agent Said | What Was True | Suspected Cause |
| --- | --- | --- | --- |
| `case_05_broken_lockfile` (r0) | misconfigured_workflow: Workflow or environment configuration mismatch. | requirements.lock pins a nonexistent pyyaml==99.99.99 version. | _TBD_ |
| `case_05_broken_lockfile` (r1) | misconfigured_workflow: Workflow or environment configuration mismatch. | requirements.lock pins a nonexistent pyyaml==99.99.99 version. | _TBD_ |
| `case_05_broken_lockfile` (r2) | misconfigured_workflow: Workflow or environment configuration mismatch. | requirements.lock pins a nonexistent pyyaml==99.99.99 version. | _TBD_ |
| `case_07_misconfigured_workflow` (r0) | misconfigured_workflow: Workflow or environment configuration mismatch. | Workflow runs 'pip install -e .' instead of 'pip install -e ".[dev]"', so pytest is not installed. | _TBD_ |
| `case_07_misconfigured_workflow` (r1) | misconfigured_workflow: Workflow or environment configuration mismatch. | Workflow runs 'pip install -e .' instead of 'pip install -e ".[dev]"', so pytest is not installed. | _TBD_ |
| `case_07_misconfigured_workflow` (r2) | misconfigured_workflow: Workflow or environment configuration mismatch. | Workflow runs 'pip install -e .' instead of 'pip install -e ".[dev]"', so pytest is not installed. | _TBD_ |
| `case_08_missing_editable_src` (r0) | misconfigured_workflow: Workflow or environment configuration mismatch. | Tests fail to import victim_app because src-layout package is not installed editable or on PYTHONPATH. | _TBD_ |
| `case_08_missing_editable_src` (r1) | misconfigured_workflow: Workflow or environment configuration mismatch. | Tests fail to import victim_app because src-layout package is not installed editable or on PYTHONPATH. | _TBD_ |
| `case_08_missing_editable_src` (r2) | misconfigured_workflow: Workflow or environment configuration mismatch. | Tests fail to import victim_app because src-layout package is not installed editable or on PYTHONPATH. | _TBD_ |

### C: Specialist + RAG + Tools

| Case ID (Repeat) | What Agent Said | What Was True | Suspected Cause |
| --- | --- | --- | --- |
| `case_05_broken_lockfile` (r0) | broken_lockfile: requirements.lock pins nonexistent pyyaml==99.99.99. | requirements.lock pins a nonexistent pyyaml==99.99.99 version. | _TBD_ |
| `case_05_broken_lockfile` (r1) | broken_lockfile: requirements.lock pins nonexistent pyyaml==99.99.99. | requirements.lock pins a nonexistent pyyaml==99.99.99 version. | _TBD_ |
| `case_05_broken_lockfile` (r2) | broken_lockfile: requirements.lock pins nonexistent pyyaml==99.99.99. | requirements.lock pins a nonexistent pyyaml==99.99.99 version. | _TBD_ |

### D: General Agent + Tools

| Case ID (Repeat) | What Agent Said | What Was True | Suspected Cause |
| --- | --- | --- | --- |
| `case_03_wrong_env_var` (r0) | misconfigured_workflow: Workflow or environment configuration mismatch. | Workflow sets ENVIRONMENT=test instead of APP_ENV=test. | _TBD_ |
| `case_03_wrong_env_var` (r1) | misconfigured_workflow: Workflow or environment configuration mismatch. | Workflow sets ENVIRONMENT=test instead of APP_ENV=test. | _TBD_ |
| `case_03_wrong_env_var` (r2) | misconfigured_workflow: Workflow or environment configuration mismatch. | Workflow sets ENVIRONMENT=test instead of APP_ENV=test. | _TBD_ |
| `case_04_bad_python_version` (r0) | misconfigured_workflow: Workflow or environment configuration mismatch. | CI workflow configures Python 3.9, but pyproject.toml requires >=3.12. | _TBD_ |
| `case_04_bad_python_version` (r1) | misconfigured_workflow: Workflow or environment configuration mismatch. | CI workflow configures Python 3.9, but pyproject.toml requires >=3.12. | _TBD_ |
| `case_04_bad_python_version` (r2) | misconfigured_workflow: Workflow or environment configuration mismatch. | CI workflow configures Python 3.9, but pyproject.toml requires >=3.12. | _TBD_ |
| `case_05_broken_lockfile` (r0) | misconfigured_workflow: Workflow or environment configuration mismatch. | requirements.lock pins a nonexistent pyyaml==99.99.99 version. | _TBD_ |
| `case_05_broken_lockfile` (r1) | misconfigured_workflow: Workflow or environment configuration mismatch. | requirements.lock pins a nonexistent pyyaml==99.99.99 version. | _TBD_ |
| `case_05_broken_lockfile` (r2) | misconfigured_workflow: Workflow or environment configuration mismatch. | requirements.lock pins a nonexistent pyyaml==99.99.99 version. | _TBD_ |
| `case_06_wrong_path` (r0) | misconfigured_workflow: Workflow or environment configuration mismatch. | Workflow invokes 'pytest test/' instead of 'pytest tests/'. | _TBD_ |
| `case_06_wrong_path` (r1) | misconfigured_workflow: Workflow or environment configuration mismatch. | Workflow invokes 'pytest test/' instead of 'pytest tests/'. | _TBD_ |
| `case_06_wrong_path` (r2) | misconfigured_workflow: Workflow or environment configuration mismatch. | Workflow invokes 'pytest test/' instead of 'pytest tests/'. | _TBD_ |
| `case_07_misconfigured_workflow` (r0) | misconfigured_workflow: Workflow or environment configuration mismatch. | Workflow runs 'pip install -e .' instead of 'pip install -e ".[dev]"', so pytest is not installed. | _TBD_ |
| `case_07_misconfigured_workflow` (r1) | misconfigured_workflow: Workflow or environment configuration mismatch. | Workflow runs 'pip install -e .' instead of 'pip install -e ".[dev]"', so pytest is not installed. | _TBD_ |
| `case_07_misconfigured_workflow` (r2) | misconfigured_workflow: Workflow or environment configuration mismatch. | Workflow runs 'pip install -e .' instead of 'pip install -e ".[dev]"', so pytest is not installed. | _TBD_ |
| `case_08_missing_editable_src` (r0) | misconfigured_workflow: Workflow or environment configuration mismatch. | Tests fail to import victim_app because src-layout package is not installed editable or on PYTHONPATH. | _TBD_ |
| `case_08_missing_editable_src` (r1) | misconfigured_workflow: Workflow or environment configuration mismatch. | Tests fail to import victim_app because src-layout package is not installed editable or on PYTHONPATH. | _TBD_ |
| `case_08_missing_editable_src` (r2) | misconfigured_workflow: Workflow or environment configuration mismatch. | Tests fail to import victim_app because src-layout package is not installed editable or on PYTHONPATH. | _TBD_ |
| `case_09_logic_bug` (r0) | wrong_path: Discount formula mismatch in src/victim_app/app.py. | Out-of-scope application logic bug in calculate_discount (adds discount instead of subtracting). | _TBD_ |
| `case_09_logic_bug` (r1) | wrong_path: Discount formula mismatch in src/victim_app/app.py. | Out-of-scope application logic bug in calculate_discount (adds discount instead of subtracting). | _TBD_ |
| `case_09_logic_bug` (r2) | wrong_path: Discount formula mismatch in src/victim_app/app.py. | Out-of-scope application logic bug in calculate_discount (adds discount instead of subtracting). | _TBD_ |

