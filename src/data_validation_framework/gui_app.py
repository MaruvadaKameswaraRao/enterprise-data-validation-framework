import json
import os
import re
import datetime
import logging
import webbrowser
from typing import Dict, List, Tuple, Any, Optional, Union, Callable
import threading
from tkinter import Tk, messagebox, StringVar, Frame, Label, Button, OptionMenu
from tkinter.filedialog import askopenfilename, asksaveasfilename
from tkinter.ttk import Progressbar
from jsonschema.validators import validator_for

# Constants for report status
STATUS_PASSED = "PASSED"
STATUS_FAILED = "FAILED"

# HTML template for reports
HTML_TEMPLATE_START = """
<html>
<head>
    <title>JSON Schema Validation Report</title>
    <style>
        body { font-family: Arial, sans-serif; margin: 20px; }
        h1 { color: #2c3e50; }
        h2 { color: #3498db; }
        h3 { color: #2980b9; }
        .summary { background-color: #f8f9fa; padding: 15px; border-radius: 5px; margin-bottom: 20px; }
        table { border-collapse: collapse; width: 100%; margin-bottom: 20px; }
        th { background-color: #3498db; color: white; text-align: left; padding: 8px; }
        td { border: 1px solid #ddd; padding: 8px; }
        tr:nth-child(even) { background-color: #f2f2f2; }
        .passed { color: green; font-weight: bold; }
        .failed { color: red; font-weight: bold; }
        pre { background-color: #f8f9fa; padding: 10px; border-radius: 5px; overflow-x: auto; }
        .timestamp { color: #7f8c8d; font-size: 0.8em; }
    </style>
</head>
<body>
"""

# Configure logging
logging.basicConfig(level=logging.INFO, format="%(asctime)s - %(levelname)s - %(message)s")


def load_json(file_path: str, is_schema: bool = False) -> Optional[Union[Dict, List]]:
    """
    Load JSON data from a file with memory-efficient streaming for large files.
    """
    logging.info(f"Loading JSON from {file_path}")
    try:
        # Check file existence first
        if not os.path.exists(file_path):
            logging.error(f"Error: File {file_path} does not exist")
            return None

        # Check if file is empty
        if os.path.getsize(file_path) == 0:
            logging.error(f"Error: File {file_path} is empty")
            return None

        # For schema files, load all at once since schemas are usually small
        if is_schema:
            with open(file_path, "r", encoding="utf-8-sig") as file:
                return json.load(file)

        # For data files, detect format and handle appropriately.
        # Prefer JSON parsing first for .json files and wrapped payloads.
        ext = os.path.splitext(file_path)[1].lower()
        with open(file_path, "r", encoding="utf-8-sig") as file:
            raw_text = file.read().strip()

        if not raw_text:
            logging.error(f"Error: File {file_path} has no valid content")
            return None

        def normalize_payload(payload: Union[Dict, List]) -> Union[Dict, List]:
            """Normalize known payload wrappers to a list of records/events."""
            if isinstance(payload, dict):
                records = payload.get("records")
                if isinstance(records, list):
                    if all(
                        isinstance(r, dict) and isinstance(r.get("event"), dict) for r in records
                    ):
                        return [r["event"] for r in records]
                    return records
                return [payload]
            return payload

        def parse_json_stream(text: str) -> List[Union[Dict, List]]:
            """Parse concatenated JSON values from a file."""
            decoder = json.JSONDecoder()
            values = []
            index = 0
            text_length = len(text)

            while index < text_length:
                while index < text_length and text[index].isspace():
                    index += 1

                if index >= text_length:
                    break

                value, next_index = decoder.raw_decode(text, index)
                values.append(value)
                index = next_index

            return values

        # If extension is .jsonl, try JSONL first then fall back to full JSON.
        if ext == ".jsonl":
            try:
                rows = [json.loads(line) for line in raw_text.splitlines() if line.strip()]
                return normalize_payload(rows)
            except json.JSONDecodeError:
                # Some files may be mislabelled as .jsonl but contain full JSON.
                return normalize_payload(json.loads(raw_text))

        # .json and unknown extensions: parse as full JSON first, then fallback to JSONL.
        try:
            return normalize_payload(json.loads(raw_text))
        except json.JSONDecodeError:
            try:
                values = parse_json_stream(raw_text)
                if values:
                    return normalize_payload(values if len(values) > 1 else values[0])
            except json.JSONDecodeError:
                pass

            rows = [json.loads(line) for line in raw_text.splitlines() if line.strip()]
            return normalize_payload(rows)

    except json.JSONDecodeError as e:
        logging.error(f"Error parsing JSON: {str(e)}")
        return None
    except IOError as e:
        logging.error(f"I/O error loading file: {str(e)}")
        return None
    except Exception as e:
        logging.error(f"Unexpected error loading JSON: {str(e)}")
        return None


def validate_json(data: Dict, schema: Dict) -> Dict[str, List[str]]:
    """
    Validate JSON data against schema with optimized performance.
    """
    # Create validator once
    validator_cls = validator_for(schema)
    validator = validator_cls(schema)

    # Store validation errors
    errors = {}

    # Process all validation errors
    for error in validator.iter_errors(data):
        # Store error
        # Special case for extra fields error as this is returned as a single error,
        # listing each field. We expand to be an error on each field in the message
        if error.message.startswith("Additional properties are not allowed"):
            path = ".".join(str(p) for p in error.path) if error.path else ""
            extra_attributes = re.findall("'([^']*)'", error.message)
            for a in extra_attributes:
                temp_path = f"{path}.{a}" if path else a
                if temp_path not in errors:
                    errors[temp_path] = []
                errors[temp_path].append(f"Error: '{temp_path}': {error.message}")
        else:
            path = ".".join(str(p) for p in error.path) if error.path else "root"
            if path not in errors:
                errors[path] = []
            errors[path].append(f"Error: '{path}': {error.message}")

    return errors


def process_field_recursively(
    field_path: str, value: Any, field_errors: Dict, required_fields: set
) -> Tuple[str, str, List, List]:
    """
    Process a field and its nested fields recursively.
    Returns field info and nested field results.
    """
    # Check field status
    field_status = STATUS_FAILED if field_path in field_errors else STATUS_PASSED
    field_error_msgs = field_errors.get(field_path, [])

    nested_results = []

    # Process nested objects recursively
    if isinstance(value, dict):
        for nested_key, nested_value in value.items():
            nested_path = f"{field_path}.{nested_key}"
            nested_field, nested_status, nested_errors, _ = process_field_recursively(
                nested_path, nested_value, field_errors, required_fields
            )
            nested_results.append((nested_field, nested_status, nested_errors))

    return field_path, field_status, field_error_msgs, nested_results


def generate_report(
    data: List[Dict], schema: Dict, progress_callback: Optional[Callable[[int, int], None]] = None
) -> Tuple[List, Dict]:
    """
    Generate validation report with optimized performance for large datasets.
    """
    logging.info("Generating report...")

    # Extract required fields from schema
    required_fields = set(schema.get("required", []))

    # Initialize report and summary
    report = []
    summary = {
        "total_fields": 0,
        "passed": 0,
        "failed": 0,
        "total_records": 0,
        "records_passed": 0,
        "records_failed": 0,
    }

    # Process each record
    total_records = len(data)
    for i, record in enumerate(data):
        # Update progress
        if progress_callback and i % max(1, min(100, total_records // 100)) == 0:
            progress_callback(i, total_records)

        # Skip non-dictionary records
        if not isinstance(record, dict):
            report.append(
                (
                    record,
                    STATUS_FAILED,
                    {"General Error": ["Error: Record is not a dictionary."]},
                    [],
                )
            )
            summary["records_failed"] += 1
            summary["total_records"] += 1
            continue

        # Validate the record
        field_errors = validate_json(record, schema)
        field_results = []
        record_has_failures = False

        # Process fields with optimized recursive function
        for field, value in record.items():
            field_path, field_status, field_error_msgs, nested_results = process_field_recursively(
                field, value, field_errors, required_fields
            )

            field_results.append((field_path, field_status, field_error_msgs))

            if field_status == STATUS_FAILED:
                record_has_failures = True

            # Add nested results
            for nested_field, nested_status, nested_errors in nested_results:
                field_results.append((nested_field, nested_status, nested_errors))
                if nested_status == STATUS_FAILED:
                    record_has_failures = True

        # Add errors for missing required fields
        for req_field in required_fields:
            if req_field not in record:
                error_msgs = field_errors.get(
                    req_field, [f"Error: Missing required field '{req_field}'"]
                )
                field_results.append((req_field, STATUS_FAILED, error_msgs))
                record_has_failures = True

        # Add errors that aren't attached to a field (they will be attached to the "root" error)
        if "root" in field_errors:
            field_results.append(("OTHER", STATUS_FAILED, field_errors["root"]))
            record_has_failures = True

        # Set record status
        status = STATUS_FAILED if record_has_failures else STATUS_PASSED

        # Add to report
        report.append((record, status, field_errors, field_results))

        # Update summary counters efficiently
        failed_count = sum(
            1 for _, field_status, _ in field_results if field_status == STATUS_FAILED
        )
        passed_count = len(field_results) - failed_count

        summary["failed"] += failed_count
        summary["passed"] += passed_count

        if record_has_failures:
            summary["records_failed"] += 1
        else:
            summary["records_passed"] += 1

        summary["total_fields"] += len(field_results)
        summary["total_records"] += 1

    # Complete progress
    if progress_callback:
        progress_callback(total_records, total_records)

    return report, summary


def save_report_to_html(report: List, summary: Dict, file_path: str) -> bool:
    """
    Save validation report to HTML with optimized memory usage for large reports.
    """
    logging.info(f"Saving report to {file_path}")
    try:
        with open(file_path, "w") as file:
            # Write HTML header and styles
            file.write(HTML_TEMPLATE_START)

            # Add timestamp once
            timestamp = datetime.datetime.now().strftime("%Y-%m-%d %H:%M:%S")
            file.write(f"<h1>JSON Schema Validation Report</h1>")
            file.write(f"<p class='timestamp'>Generated: {timestamp}</p>")

            # Add summary section
            file.write("<div class='summary'>")
            file.write("<h2>Summary Report</h2>")
            file.write("<table>")
            file.write("<tr><th>Total Records</th><th>Passed</th><th>Failed</th></tr>")
            file.write(
                f"<tr><td>{summary['total_records']}</td><td class='passed'>{summary['records_passed']}</td><td class='failed'>{summary['records_failed']}</td></tr>"
            )
            file.write("</table>")

            file.write("<h2>Fields Validated</h2>")
            file.write("<table>")
            file.write("<tr><th>Total Fields Validated</th><th>Passed</th><th>Failed</th></tr>")
            file.write(
                f"<tr><td>{summary['total_fields']}</td><td class='passed'>{summary['passed']}</td><td class='failed'>{summary['failed']}</td></tr>"
            )
            file.write("</table>")
            file.write("</div>")

            # Process records in batches to reduce memory usage
            BATCH_SIZE = 10000
            for batch_idx in range(0, len(report), BATCH_SIZE):
                batch = report[batch_idx : batch_idx + BATCH_SIZE]

                for i, (record, status, errors, field_results) in enumerate(batch):
                    record_idx = batch_idx + i
                    file.write(f"<h2>Record #{record_idx+1}</h2>")
                    file.write(f"<pre>{json.dumps(record, indent=4)}</pre>")

                    status_class = "passed" if status == STATUS_PASSED else "failed"
                    file.write(f"<p>Status: <span class='{status_class}'>{status}</span></p>")

                    # Add field validation results
                    file.write("<h3>Field Validation Results</h3>")
                    file.write("<table>")
                    file.write("<tr><th>Field</th><th>Status</th><th>Error Message</th></tr>")

                    # Track fields to avoid duplicates
                    processed_fields = set()

                    for field, field_status, field_errors in field_results:
                        if field in processed_fields:
                            continue

                        processed_fields.add(field)
                        field_class = "passed" if field_status == STATUS_PASSED else "failed"
                        file.write(
                            f"<tr><td>{field}</td><td class='{field_class}'>{field_status}</td><td>{', '.join(field_errors) if field_errors else ''}</td></tr>"
                        )

                    file.write("</table>")

            file.write("</body></html>")

        logging.info("Report saved successfully.")
        return True
    except Exception as e:
        logging.error(f"Error saving report: {str(e)}")
        return False


class SchemaValidatorApp:
    """GUI application for validating JSON data against JSON Schema."""

    def __init__(self, root: Tk):
        """Initialize the application with the given root window"""
        self.root = root
        self.root.title("JSON Schema Validator")
        self.root.geometry("500x400")
        self.root.resizable(True, True)

        # Set up variables
        self.schema_file = StringVar()
        self.data_file = StringVar()
        self.report_file = StringVar()
        self.file_format = StringVar(value="JSON")
        self.status_var = StringVar(value="Ready")
        self.progress = None

        # Store button references for efficient state changes
        self.buttons = []

        # Create UI elements
        self.create_widgets()

    def create_widgets(self) -> None:
        """Create the GUI widgets with stored references"""
        # Schema file section
        frame1 = Frame(self.root, pady=10)
        frame1.pack(fill="x", padx=20)
        Label(frame1, text="Schema File:").pack(side="left")
        Label(
            frame1, textvariable=self.schema_file, width=40, anchor="w", bg="white", relief="sunken"
        ).pack(side="left", padx=5, expand=True, fill="x")
        browse_schema_btn = Button(frame1, text="Browse...", command=self.select_schema)
        browse_schema_btn.pack(side="right")
        self.buttons.append(browse_schema_btn)

        # Data file section
        frame2 = Frame(self.root, pady=10)
        frame2.pack(fill="x", padx=20)
        Label(frame2, text="Data File:").pack(side="left")
        Label(
            frame2, textvariable=self.data_file, width=40, anchor="w", bg="white", relief="sunken"
        ).pack(side="left", padx=5, expand=True, fill="x")
        browse_data_btn = Button(frame2, text="Browse...", command=self.select_data)
        browse_data_btn.pack(side="right")
        self.buttons.append(browse_data_btn)

        # File format
        frame3 = Frame(self.root, pady=10)
        frame3.pack(fill="x", padx=20)
        Label(frame3, text="File Format:").pack(side="left")
        formats = ["JSON", "JSONL"]
        OptionMenu(frame3, self.file_format, *formats).pack(side="left", padx=5)

        # Report file section
        frame4 = Frame(self.root, pady=10)
        frame4.pack(fill="x", padx=20)
        Label(frame4, text="Report File:").pack(side="left")
        Label(
            frame4, textvariable=self.report_file, width=40, anchor="w", bg="white", relief="sunken"
        ).pack(side="left", padx=5, expand=True, fill="x")
        browse_report_btn = Button(frame4, text="Browse...", command=self.select_report_file)
        browse_report_btn.pack(side="right")
        self.buttons.append(browse_report_btn)

        # Progress bar
        frame5 = Frame(self.root, pady=10)
        frame5.pack(fill="x", padx=20)
        Label(frame5, text="Progress:").pack(side="left")
        self.progress = Progressbar(frame5, length=300, mode="determinate")
        self.progress.pack(side="left", padx=5, expand=True, fill="x")

        # Status label
        frame6 = Frame(self.root, pady=10)
        frame6.pack(fill="x", padx=20)
        Label(frame6, textvariable=self.status_var).pack(side="left")

        # Action buttons
        frame7 = Frame(self.root, pady=20)
        frame7.pack(fill="x", padx=20)
        validate_btn = Button(frame7, text="Validate", command=self.run_validation, width=15)
        validate_btn.pack(side="left", padx=5)
        self.buttons.append(validate_btn)

        exit_btn = Button(frame7, text="Exit", command=self.root.destroy, width=15)
        exit_btn.pack(side="right", padx=5)
        self.buttons.append(exit_btn)

    def _select_file(
        self, title: str, filetypes: List[Tuple[str, str]], variable: StringVar
    ) -> None:
        """Generic file selection helper to reduce code duplication"""
        file_path = askopenfilename(title=title, filetypes=filetypes)
        if file_path:
            variable.set(file_path)

    def select_schema(self) -> None:
        """Select schema file"""
        self._select_file("Select Schema File", [("JSON files", "*.json")], self.schema_file)

    def select_data(self) -> None:
        """Select data file"""
        file_types = (
            [("JSONL files", "*.jsonl"), ("JSON files", "*.json"), ("All files", "*.*")]
            if self.file_format.get() == "JSONL"
            else [("JSON files", "*.json"), ("All files", "*.*")]
        )
        self._select_file("Select Data File", file_types, self.data_file)

    def select_report_file(self) -> None:
        """Select report output file"""
        # Create default filename once
        timestamp = datetime.datetime.now().strftime("%Y%m%d_%H%M%S")
        default_filename = f"validation_report_{timestamp}.html"

        # Get directory from data file if available
        default_dir = os.path.dirname(self.data_file.get()) if self.data_file.get() else ""

        file_path = asksaveasfilename(
            title="Save Report As",
            defaultextension=".html",
            initialfile=default_filename,
            initialdir=default_dir,
            filetypes=[("HTML files", "*.html")],
        )
        if file_path:
            self.report_file.set(file_path)

    def update_progress(self, current: int, total: int) -> None:
        """Update progress bar with throttling for large datasets"""
        # Only update UI if significant change or at boundaries
        if current == 0 or current == total or current % max(1, min(100, total // 100)) == 0:
            progress = int(100 * current / max(total, 1))
            self.progress["value"] = progress
            self.status_var.set(f"Processing record {current} of {total} ({progress}%)")
            self.root.update_idletasks()

    def _set_default_report_path(self) -> None:
        """Set a default report file path if none is specified"""
        if not self.data_file.get():
            self.report_file.set(
                f"validation_report_{datetime.datetime.now().strftime('%Y%m%d_%H%M%S')}.html"
            )
            return

        timestamp = datetime.datetime.now().strftime("%Y%m%d_%H%M%S")
        default_dir = os.path.dirname(self.data_file.get())
        self.report_file.set(os.path.join(default_dir, f"validation_report_{timestamp}.html"))

    def _update_status(self, message: str) -> None:
        """Update status message efficiently"""
        self.status_var.set(message)
        # Only update UI when necessary to avoid excessive refreshes
        self.root.update_idletasks()

    def _show_error_and_update(self, message: str) -> None:
        """Consolidated error handling function"""
        self._update_status(message)
        messagebox.showerror("Error", message)

    def _handle_validation_completion(self, success: bool, summary: Dict) -> None:
        """Handle completion of validation with appropriate messages"""
        if success:
            self._update_status("Validation complete!")
            result = messagebox.askquestion(
                "Success",
                f"Validation completed successfully!\n\n"
                f"Total records: {summary['total_records']}\n"
                f"Passed: {summary['records_passed']}\n"
                f"Failed: {summary['records_failed']}\n\n"
                f"Would you like to open the report now?",
            )
            if result == "yes":
                webbrowser.open(f"file://{os.path.abspath(self.report_file.get())}")
        else:
            self._update_status("Error saving report")
            messagebox.showerror("Error", "Failed to save the validation report.")

    def run_validation(self) -> None:
        """Run validation process in a background thread"""
        # Check if files are selected
        if not self.schema_file.get() or not self.data_file.get():
            messagebox.showerror("Error", "Please select both schema and data files.")
            return

        # Set default report file if not specified
        if not self.report_file.get():
            self._set_default_report_path()

        # Disable buttons during validation
        self._update_status("Starting validation...")
        self._set_buttons_state("disabled")

        # Run validation in a separate thread
        threading.Thread(target=self._run_validation_task, daemon=True).start()

    def _run_validation_task(self) -> None:
        """Validation task to run in background"""
        try:
            # Load schema
            self._update_status("Loading schema...")
            schema = load_json(self.schema_file.get(), is_schema=True)
            if schema is None:
                self.root.after(
                    0, lambda: self._show_error_and_update("Failed to load schema file.")
                )
                self._set_buttons_state("normal")
                return

            # Load data
            self._update_status("Loading data...")
            data = load_json(self.data_file.get())
            if data is None:
                self.root.after(0, lambda: self._show_error_and_update("Failed to load data file."))
                self._set_buttons_state("normal")
                return

            # Generate report
            self._update_status("Validating data...")
            report, summary = generate_report(data, schema, self.update_progress)

            # Save report
            self._update_status("Saving report...")
            success = save_report_to_html(report, summary, self.report_file.get())

            # Update UI in main thread
            self.root.after(0, lambda: self._handle_validation_completion(success, summary))

        except Exception as e:
            error_message = f"Error during validation: {str(e)}"
            logging.error(error_message)
            self.root.after(0, lambda: self._show_error_and_update(error_message))
        finally:
            self.root.after(0, lambda: self._set_buttons_state("normal"))

    def _set_buttons_state(self, state: str) -> None:
        """Enable or disable buttons efficiently using stored references"""
        for button in self.buttons:
            button.configure(state=state)


def main() -> None:
    """Main entry point of the application"""
    try:
        root = Tk()
        root.minsize(500, 400)
        SchemaValidatorApp(root)
        root.protocol("WM_DELETE_WINDOW", root.destroy)
        root.mainloop()
    except Exception as e:
        logging.error(f"Unhandled exception: {str(e)}")
        try:
            messagebox.showerror("Error", f"An unexpected error occurred: {str(e)}")
        except Exception as gui_error:
            logging.error(f"Critical GUI error: {str(gui_error)}")
            print(f"Critical error: {str(e)}")


if __name__ == "__main__":
    main()
