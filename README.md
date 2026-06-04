# python-typing-fintech

A small demo exploring how to adopt static typing (mypy / Pyright) in a Python
trading-style backend, written up for a research task on typing adoption in
fintech systems.

## What's here

- `src/trading/` — order/position models and a simple order book
- `src/risk/` — a rule-based risk engine using `Protocol` for pluggable rules
- `src/utils/` — `TypedDict`-based config loading

Everything passes `mypy --strict` and the test suite runs at ~98% coverage.

## Notes on the patterns

A few things that come up repeatedly when typing this kind of code:

- **`Decimal`, not `float`** for any money or quantity value. The annotations
  make it obvious at the boundary when a float leaks in from external data.
- **`Enum` for domain states** (order side, status, asset class). Inheriting
  from `str` keeps JSON serialization simple.
- **`Protocol` for extension points** like risk rules and price sources, so the
  core model doesn't depend on concrete implementations.
- **`TypedDict` for config** instead of raw dicts, which otherwise turn into
  `Any` and silence the checker.

On adoption strategy: gradual typing is the realistic path for an existing
codebase. Annotate the public interfaces first (models, service boundaries),
run mypy in CI from the start even if it only checks a few modules, then tighten
strictness per-module via `[[tool.mypy.overrides]]`. Pyright is nice for
real-time editor feedback; mypy works well as the CI gate.

## Running it

```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -e ".[dev]"

mypy src/
pytest --cov=src --cov-report=term-missing
```

## References

- [PEP 484](https://peps.python.org/pep-0484/), [PEP 544](https://peps.python.org/pep-0544/)
- [mypy docs](https://mypy.readthedocs.io/), [Pyright docs](https://microsoft.github.io/pyright/)
- [Typed Python in 2024 – Meta Engineering](https://engineering.fb.com/2024/12/09/developer-tools/typed-python-2024-survey-meta/)