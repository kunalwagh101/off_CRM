import json
from pathlib import Path

from scripts.qa.audit_failure_evidence import failure_evidence


def test_failure_evidence_keeps_structured_trace_without_raw_content(tmp_path: Path):
    log = tmp_path / 'server.log'
    record = {'event': 'failure', 'operation': 'http.request',
              'error_id': 'E-' + 'A' * 24, 'route': '/api/v1/sales/dashboard',
              'exception': 'OperationalError', 'message': 'secret-token',
              'traceback': [{'file': 'outreach/sales.py', 'line': 231,
                             'function': 'dashboard', 'locals': 'secret-token'},
                            {'file': '/secret/path', 'line': 1, 'function': 'bad'}]}
    log.write_text('unstructured secret-token\n' + json.dumps(record) + '\n', encoding='utf-8')
    rows = failure_evidence(log)
    assert rows == [{'error_id': 'E-' + 'A' * 24, 'route': '/api/v1/sales/dashboard',
                     'exception': 'OperationalError', 'traceback': [
                         {'file': 'outreach/sales.py', 'line': 231, 'function': 'dashboard'}]}]
    assert 'secret-token' not in json.dumps(rows)


def test_failure_evidence_ignores_invalid_records_and_bounds_output(tmp_path: Path):
    log = tmp_path / 'server.log'
    record = {'event': 'failure', 'operation': 'http.request',
              'error_id': 'E-' + 'B' * 24, 'route': '/api/v1/sales/dashboard',
              'exception': 'RuntimeError'}
    log.write_text('[]\n{bad\n' + json.dumps(dict(record, route='/api/v1/x?token=secret')) + '\n' +
                   '\n'.join(json.dumps(record) for _ in range(30)), encoding='utf-8')
    rows = failure_evidence(log)
    assert len(rows) == 10
    assert all(row['route'] == '/api/v1/sales/dashboard' for row in rows)
    assert failure_evidence(tmp_path / 'missing') == []
