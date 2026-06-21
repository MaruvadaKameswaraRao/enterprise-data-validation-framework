# Enterprise Data Validation Framework

A schema-driven validation framework for JSON and JSONL datasets with field-level error reporting, HTML reports, CLI automation, and GUI support.

This project is designed for data quality checks, migration validation, ingestion testing, and enterprise data platform verification.

## Why This Project Exists

Data pipelines often fail because upstream payloads drift from expected contracts. This framework validates incoming JSON/JSONL data against JSON Schema, classifies failures, and generates stakeholder-friendly HTML reports.

## Features

- JSON Schema validation
- JSON and JSONL input support
- Required field validation
- Type and enum validation
- Additional property detection
- Nested field validation
- Record-level pass/fail status
- Field-level error reporting
- HTML validation report
- CLI execution for automation
- GUI application for desktop users
- GitHub Actions CI
- Docker support

## Repository Structure

```text
enterprise-data-validation-framework
├── src/data_validation_framework
│   ├── gui_app.py
│   ├── cli.py
│   └── __main__.py
├── samples
│   ├── customer_schema.json
│   ├── valid_records.json
│   └── invalid_records.json
├── tests
│   └── test_validation.py
├── docs
│   └── architecture.md
├── .github/workflows/ci.yml
├── Dockerfile
├── Makefile
├── pyproject.toml
└── README.md
```

## Quick Start

```bash
python -m pip install -e .[dev]
make test
make sample
```

Generated reports are written under `reports/`.

## CLI Usage

```bash
python -m data_validation_framework \
  --schema samples/customer_schema.json \
  --data samples/valid_records.json \
  --output reports/validation_report.html \
  --summary-json reports/summary.json
```

Fail the process when validation errors are found:

```bash
python -m data_validation_framework \
  --schema samples/customer_schema.json \
  --data samples/invalid_records.json \
  --output reports/invalid_report.html \
  --fail-on-error
```

## Docker Usage

```bash
docker build -t enterprise-data-validator .

docker run --rm -v "$PWD:/app" enterprise-data-validator \
  --schema samples/customer_schema.json \
  --data samples/valid_records.json \
  --output reports/docker_report.html
```

## GUI Usage

```bash
python src/data_validation_framework/gui_app.py
```

The GUI allows users to select a schema file, data file, and report output path, then run validation with a progress bar.

## Example Output

The HTML report includes:

- Total records
- Passed records
- Failed records
- Total fields validated
- Passed fields
- Failed fields
- Record-level validation results
- Field-level error messages

## Portfolio Positioning

This project demonstrates:

- Data quality engineering
- Schema-driven validation
- JSON/JSONL ingestion testing
- Enterprise reporting
- CLI automation
- Python application packaging
- CI/CD readiness

## License

MIT
