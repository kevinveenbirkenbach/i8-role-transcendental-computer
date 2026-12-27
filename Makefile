ROLE := roles/svc-virt-transcendental-computer
export PYTHONPATH := $(ROLE)/files/python:$(ROLE)/files/kinds/film
export PYTHONDONTWRITEBYTECODE := 1
.PHONY: lint test-e2e test-install test-integration test-unit

lint:
	ruff check .
	ruff format --check .
	git ls-files -z '*.sh' $(ROLE)/files/transcendental-computer | xargs -0 shellcheck

test-e2e:
	bash $(ROLE)/tests/e2e/ssh/test.sh

test-install:
	$(MAKE) --keep-going --jobs=1 test-install-debian test-install-ubuntu test-install-arch test-install-role

test-install-%:
	bash $(ROLE)/tests/e2e/install/test.sh $*

test-integration:
	python3 -m unittest discover -s $(ROLE)/tests/integration/python -t $(ROLE)/tests/integration/python

test-unit:
	python3 -m unittest discover -s $(ROLE)/tests/unit/python -t $(ROLE)/tests/unit/python
