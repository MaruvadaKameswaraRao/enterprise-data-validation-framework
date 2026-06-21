# Architecture

```text
JSON / JSONL Input
       |
       v
Schema Loader
       |
       v
Validation Engine
       |
       +--> Field-level Errors
       +--> Record-level Status
       +--> Summary Metrics
       |
       v
HTML Report Generator
```

## Components

- `gui_app.py`: Original GUI-enabled validation application with loading, validation, reporting, and Tkinter UI.
- `cli.py`: Command-line wrapper for automation, CI, and batch execution.
- `samples/`: Example schema and records for quick local validation.
- `tests/`: Unit tests for passing and failing validation scenarios.

## Design Goals

- Validate JSON and JSONL data against JSON Schema.
- Provide field-level and record-level error visibility.
- Generate readable HTML reports for analysts, testers, and engineering teams.
- Support both GUI execution and CLI automation.
