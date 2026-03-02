"""
Error logging, mismatch reporting, and HTML/CSV report generation.
"""

import csv
import json
import logging
import os
from dataclasses import asdict, dataclass, field
from datetime import datetime
from typing import Any, Dict, List, Optional

logger = logging.getLogger(__name__)


@dataclass
class MismatchRecord:
    test_area: str                  # e.g. "schema", "row_count", "checksum"
    table_name: str
    column_name: Optional[str]
    oracle_value: Any
    postgres_value: Any
    severity: str = "ERROR"         # ERROR | WARNING | INFO
    detail: str = ""


@dataclass
class ValidationReport:
    run_id: str = field(default_factory=lambda: datetime.utcnow().strftime("%Y%m%d_%H%M%S"))
    start_time: str = field(default_factory=lambda: datetime.utcnow().isoformat())
    end_time: Optional[str] = None
    total_checks: int = 0
    passed: int = 0
    failed: int = 0
    warnings: int = 0
    mismatches: List[MismatchRecord] = field(default_factory=list)

    def add_mismatch(self, record: MismatchRecord):
        self.mismatches.append(record)
        if record.severity == "ERROR":
            self.failed += 1
        elif record.severity == "WARNING":
            self.warnings += 1
        self.total_checks += 1

    def add_pass(self):
        self.passed += 1
        self.total_checks += 1

    def finalize(self):
        self.end_time = datetime.utcnow().isoformat()

    @property
    def summary(self) -> Dict:
        return {
            "run_id": self.run_id,
            "start": self.start_time,
            "end": self.end_time,
            "total": self.total_checks,
            "passed": self.passed,
            "failed": self.failed,
            "warnings": self.warnings,
        }

    # --- Export methods ---

    def to_json(self, report_dir: str) -> str:
        os.makedirs(report_dir, exist_ok=True)
        path = os.path.join(report_dir, f"validation_{self.run_id}.json")
        data = {
            **self.summary,
            "mismatches": [asdict(m) for m in self.mismatches],
        }
        with open(path, "w") as f:
            json.dump(data, f, indent=2, default=str)
        logger.info("JSON report written → %s", path)
        return path

    def to_csv(self, report_dir: str) -> str:
        os.makedirs(report_dir, exist_ok=True)
        path = os.path.join(report_dir, f"mismatches_{self.run_id}.csv")
        with open(path, "w", newline="") as f:
            writer = csv.DictWriter(f, fieldnames=[
                "test_area", "table_name", "column_name",
                "oracle_value", "postgres_value", "severity", "detail",
            ])
            writer.writeheader()
            for m in self.mismatches:
                writer.writerow(asdict(m))
        logger.info("CSV mismatch report written → %s", path)
        return path

    def to_html(self, report_dir: str) -> str:
        os.makedirs(report_dir, exist_ok=True)
        path = os.path.join(report_dir, f"report_{self.run_id}.html")
        rows_html = ""
        for m in self.mismatches:
            color = "#fdd" if m.severity == "ERROR" else "#ffd" if m.severity == "WARNING" else "#fff"
            rows_html += (
                f'<tr style="background:{color}">'
                f"<td>{m.test_area}</td><td>{m.table_name}</td><td>{m.column_name or ''}</td>"
                f"<td>{m.oracle_value}</td><td>{m.postgres_value}</td>"
                f"<td>{m.severity}</td><td>{m.detail}</td></tr>\n"
            )
        html = f"""<!DOCTYPE html>
<html><head><meta charset='utf-8'><title>Migration Validation Report – {self.run_id}</title>
<style>
body {{font-family:Inter,sans-serif;margin:2rem}}
table {{border-collapse:collapse;width:100%}}
th,td {{border:1px solid #ccc;padding:6px 10px;text-align:left;font-size:13px}}
th {{background:#1a1a2e;color:#fff}}
.summary {{display:flex;gap:2rem;margin-bottom:1.5rem}}
.card {{padding:1rem 1.5rem;border-radius:8px;color:#fff;min-width:120px;text-align:center}}
.pass {{background:#27ae60}} .fail {{background:#c0392b}} .warn {{background:#f39c12}}
</style></head><body>
<h1>Migration Validation Report</h1>
<p>Run ID: <code>{self.run_id}</code> &nbsp;|&nbsp; {self.start_time} → {self.end_time}</p>
<div class='summary'>
  <div class='card pass'><div style='font-size:28px;font-weight:700'>{self.passed}</div>Passed</div>
  <div class='card fail'><div style='font-size:28px;font-weight:700'>{self.failed}</div>Failed</div>
  <div class='card warn'><div style='font-size:28px;font-weight:700'>{self.warnings}</div>Warnings</div>
</div>
<table><thead><tr>
<th>Area</th><th>Table</th><th>Column</th><th>Oracle</th><th>Postgres</th><th>Severity</th><th>Detail</th>
</tr></thead><tbody>{rows_html}</tbody></table>
</body></html>"""
        with open(path, "w") as f:
            f.write(html)
        logger.info("HTML report written → %s", path)
        return path
