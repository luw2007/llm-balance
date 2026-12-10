# Contributing to llm-balance

For bugs and feature requests, [open an issue](https://github.com/luw2007/llm-balance/issues/new/choose). Include the platform name, command, and expected behavior. Use fictional data: raw API responses and config files can contain credentials or billing information. Follow [SECURITY.md](SECURITY.md) for vulnerabilities and the [Code of Conduct](CODE_OF_CONDUCT.md) in all project spaces.

## Local checks

From a clone of the repository, use Python 3.11, 3.12, or 3.13 to match CI:

```bash
python -m venv .venv
source .venv/bin/activate
python -m pip install fire requests pycookiecheat beautifulsoup4 PyYAML ruff
python -m pip install --no-deps -e .

python -m compileall -q llm_balance test_llm_balance.py test_sub2api_plan.py test_zhipu_plan.py
ruff check --select E9,F63,F7,F82 .
python -m unittest discover -v
llm-balance rates
```

These checks do not need a live account, browser session, or the source-only Volcengine SDK. To exercise SDK-backed commands, use the regular install in the [Quick Start](README.md#quick-start) and configure the relevant provider. `python test_llm_balance.py` is a separate integration runner that can query live platforms.

## Pull requests

- Branch from `master` and target `master` with one focused change.
- For a handler change, add a `unittest` case with a minimal mocked provider response. Do not require contributors to supply credentials to run the test.
- Update the README or [changelog](CHANGELOG.md) for user-visible changes. In the pull request, explain the behavior change and which checks you ran.
