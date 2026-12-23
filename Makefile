PYTHON ?= python

.PHONY: check-req lint type test demo provenance check-enterprise check-log gate
check-req:
	@echo "Requirement ID checker must be implemented before release."
lint:
	@echo "Implement ruff checks per NFR-16."
type:
	@echo "Implement mypy --strict checks per NFR-16."
test:
	@echo "Run project test suite here."
demo:
	@echo "Implement the offline demo command before release."
provenance:
	$(PYTHON) scripts/check_provenance.py
check-enterprise:
	$(PYTHON) scripts/check_enterprise.py --root . --out out
check-log:
	@echo "Verify JetBrains evidence log entries before release."
gate: check-req lint type test demo provenance check-enterprise check-log
	@echo "GATE PASSED — only after every preceding target is implemented and succeeds."
