.PHONY: install test validate sample clean

install:
	python -m pip install -e .[dev]

test:
	pytest -q

sample:
	python -m data_validation_framework --schema samples/customer_schema.json --data samples/valid_records.json --output reports/valid_report.html --summary-json reports/valid_summary.json

validate:
	python -m data_validation_framework --schema samples/customer_schema.json --data samples/invalid_records.json --output reports/invalid_report.html --summary-json reports/invalid_summary.json || true

clean:
	rm -rf reports .pytest_cache build dist *.egg-info
