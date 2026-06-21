from data_validation_framework.gui_app import generate_report, load_json


def test_valid_records_pass():
    schema = load_json("samples/customer_schema.json", is_schema=True)
    data = load_json("samples/valid_records.json")
    _, summary = generate_report(data, schema)
    assert summary["total_records"] == 2
    assert summary["records_failed"] == 0
    assert summary["records_passed"] == 2


def test_invalid_records_fail():
    schema = load_json("samples/customer_schema.json", is_schema=True)
    data = load_json("samples/invalid_records.json")
    _, summary = generate_report(data, schema)
    assert summary["total_records"] == 1
    assert summary["records_failed"] == 1
