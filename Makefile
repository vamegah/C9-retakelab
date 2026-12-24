PYTHON ?= python

.PHONY: check-req lint type typecheck test coverage security secret-scan demo provenance check-enterprise check-log gate
check-req: check-enterprise

lint:
	$(PYTHON) -m ruff check src tests scripts/check_enterprise.py scripts/generate_synthetic_fixture.py
	$(PYTHON) -m ruff format --check src tests scripts/check_enterprise.py scripts/generate_synthetic_fixture.py

type:
	$(PYTHON) -m mypy --strict src/core src/service

typecheck: type

test:
	$(PYTHON) -m pytest -q -p no:cacheprovider --cov=src/core --cov-fail-under=80

coverage: test

security:
	$(PYTHON) -m bandit -q -r src
	pip-audit -r requirements.txt
	pip-audit -r requirements-dev.txt

secret-scan:
	gitleaks detect --source . --no-banner --redact

demo:
	$(PYTHON) -c "raise SystemExit('Offline demo is pending the documentation and demo phase.')"

provenance:
	$(PYTHON) scripts/check_provenance.py

check-enterprise:
	$(PYTHON) scripts/check_enterprise.py --root .

check-log:
	$(PYTHON) -c "raise SystemExit('JetBrains evidence log verification is pending the documentation phase.')"

gate: check-enterprise lint typecheck test security secret-scan
	@echo "Foundation checks passed; later-phase project acceptance is not asserted."
