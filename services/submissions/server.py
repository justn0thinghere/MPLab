from __future__ import annotations

import json
import os
import re
import sys
from http import HTTPStatus
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any, Optional
from urllib.parse import parse_qs, urlsplit

# Allow ``python3 services/submissions/server.py`` (the repo uses the
# ``services.*`` package path for imports, see assessor.py / test files).
_REPO_ROOT = Path(__file__).resolve().parents[2]
if str(_REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(_REPO_ROOT))

from services.submissions import db  # noqa: E402
from services.submissions.db import SubmissionStore  # noqa: E402

try:  # M3's module pulls in services.assessment; keep the server bootable without it.
    from services.submissions import assessor  # noqa: E402
except Exception as _exc:  # pragma: no cover - only when Group 5 code is missing/broken
    assessor = None
    _ASSESSOR_IMPORT_ERROR: Optional[str] = f"{type(_exc).__name__}: {_exc}"
else:
    _ASSESSOR_IMPORT_ERROR = None

DEFAULT_PORT = 8004
DEFAULT_HOST = "127.0.0.1"
PORT_ENV_VAR = "SUBMISSIONS_PORT"
HOST_ENV_VAR = "SUBMISSIONS_HOST"

# Group 5 (POST /api/assess) can be slow: clients must wait at least this long.
ASSESS_CLIENT_TIMEOUT_SECONDS = 65
MAX_BODY_BYTES = 1024 * 1024  # 1 MiB is plenty for source code

_SUBMISSION_PATH = re.compile(r"^/api/submissions/([^/]+)$")
_RETEST_PATH = re.compile(r"^/api/submissions/([^/]+)/retest$")
_FEEDBACK_PATH = re.compile(r"^/api/submissions/([^/]+)/feedback$")
_TRUE = ("1", "true", "yes")
_FALSE = ("0", "false", "no", "")


class ApiError(Exception):
    """Raised by handlers; converted to the single JSON error format."""

    def __init__(self, http_status: int, code: str, message: str):
        super().__init__(message)
        self.http_status = http_status
        self.code = code
        self.message = message


# ---------------------------------------------------------------------------
# Small request helpers
# ---------------------------------------------------------------------------
def _parse_submission_id(raw: str) -> int:
    if not raw.isdigit() or int(raw) <= 0:
        raise ApiError(400, "error", "submission id must be a positive integer")
    return int(raw)


def _query_first(query: dict[str, list[str]], key: str) -> Optional[str]:
    values = query.get(key)
    return values[0] if values else None


def _query_bool(query: dict[str, list[str]], key: str) -> bool:
    raw = _query_first(query, key)
    if raw is None:
        return False
    raw = raw.strip().lower()
    if raw in _TRUE:
        return True
    if raw in _FALSE:
        return False
    raise ApiError(400, "error", f"{key} must be true or false")


def _query_role(query: dict[str, list[str]]) -> str:
    role = (_query_first(query, "role") or "student").strip().lower()
    if role not in ("student", "lecturer"):
        raise ApiError(400, "error", "role must be 'student' or 'lecturer'")
    return role


def _map_store_error(exc: Exception) -> ApiError:
    """db.py exceptions -> HTTP (see the 'Errors' section of db.py)."""
    if isinstance(exc, db.NotFoundError):
        return ApiError(404, "not_found", str(exc))
    if isinstance(exc, db.QuestionArchivedError):
        return ApiError(409, "error", str(exc))
    if isinstance(exc, db.ValidationError):
        return ApiError(400, "error", str(exc))
    return ApiError(500, "internal_error", str(exc))


# ---------------------------------------------------------------------------
# Route handlers. Each takes (store, ...) and returns (http_status, body).
# ---------------------------------------------------------------------------
def handle_health(store: SubmissionStore) -> tuple[int, dict[str, Any]]:
    return 200, {
        "status": "ok",
        "service": "submissions",
        "assessor_available": assessor is not None,
    }


def _run_assessment(store: SubmissionStore, submission_id: int) -> Optional[str]:
    """Assess + persist one submission.

    Returns ``None`` on success, or a warning message when the assessment
    service is unavailable (the submission then stays ``not_tested``).
    Raises ``ApiError`` for programming/config errors.

    TODO(M3): ``assessor.assess_and_save`` does the work (Group 5 call with a
    >= 65 s client timeout, ``save_assessment``). Refine error mapping or the
    mock/live selection here if the assessor contract changes.
    """
    if assessor is None:
        return f"assessor unavailable: {_ASSESSOR_IMPORT_ERROR}"
    try:
        assessor.assess_and_save(store, submission_id)
    except assessor.AssessmentServiceError as exc:  # includes AssessmentUnavailableError
        return str(exc)
    except db.SubmissionError as exc:
        raise _map_store_error(exc) from exc
    except ValueError as exc:  # bad MPLAB_ASSESS_MODE / MPLAB_MOCK_OUTCOME
        raise ApiError(500, "internal_error", str(exc)) from exc
    return None


def handle_create_submission(store: SubmissionStore, body: dict[str, Any]) -> tuple[int, dict[str, Any]]:
    """POST /api/submissions -- save (not_tested), assess, return student-safe view.

    TODO(M4): ``store.create_submission`` already validates the payload, the
    question (404 unknown / 409 archived / 400 language mismatch) and assigns
    ``attempt_number``. Adjust here if the db.py signature changes.
    """
    try:
        created = store.create_submission(
            body.get("student_id"),
            body.get("question_id"),
            body.get("language"),
            body.get("source_code"),
        )
    except db.SubmissionError as exc:
        raise _map_store_error(exc) from exc

    warning = _run_assessment(store, created["id"])

    try:
        # Always re-read as 'student' so hidden tests stay masked.
        submission = store.get_submission(created["id"], role="student")
    except db.SubmissionError as exc:
        raise _map_store_error(exc) from exc

    payload: dict[str, Any] = {"status": "ok", "submission": submission}
    if warning:
        # Work is saved; lecturer can use "Run tests again" later.
        payload["assessment_error"] = warning
    return 201, payload


def handle_list_submissions(store: SubmissionStore, query: dict[str, list[str]]) -> tuple[int, dict[str, Any]]:
    """GET /api/submissions -- filters: student_id, question_id, status,
    latest_only, include_results (optional ``role`` masks hidden tests; default student).

    TODO(M4): ``store.list_submissions`` does the filtering; add pagination
    here if the lecturer list needs it.
    """
    question_id: Optional[int] = None
    raw_qid = _query_first(query, "question_id")
    if raw_qid is not None:
        if not raw_qid.isdigit() or int(raw_qid) <= 0:
            raise ApiError(400, "error", "question_id must be a positive integer")
        question_id = int(raw_qid)
    try:
        items = store.list_submissions(
            student_id=_query_first(query, "student_id"),
            question_id=question_id,
            status=_query_first(query, "status"),
            latest_only=_query_bool(query, "latest_only"),
            include_results=_query_bool(query, "include_results"),
            role=_query_role(query),
        )
    except db.SubmissionError as exc:
        raise _map_store_error(exc) from exc
    return 200, {"status": "ok", "count": len(items), "submissions": items}


def handle_get_submission(store: SubmissionStore, submission_id: int, query: dict[str, list[str]]) -> tuple[int, dict[str, Any]]:
    """GET /api/submissions/{id}?role=student|lecturer (student masks hidden tests)."""
    role = _query_role(query)
    try:
        submission = store.get_submission(submission_id, role=role)
    except db.SubmissionError as exc:
        raise _map_store_error(exc) from exc
    return 200, {"status": "ok", "submission": submission}


def handle_retest(store: SubmissionStore, submission_id: int) -> tuple[int, dict[str, Any]]:
    """POST /api/submissions/{id}/retest -- re-run stored code (lecturer view returned).

    TODO(M3): ``assessor.assess_and_save`` replaces ``submission_results`` and
    updates ``graded_at`` / ``score``. Unlike POST /api/submissions, failure
    is surfaced to the lecturer as 502/503 (the old results stay untouched).
    """
    try:
        store.get_submission(submission_id, role="lecturer", include_results=False)  # 404 early
    except db.SubmissionError as exc:
        raise _map_store_error(exc) from exc
    if assessor is None:
        raise ApiError(501, "not_implemented", f"assessor unavailable: {_ASSESSOR_IMPORT_ERROR}")
    try:
        assessor.assess_and_save(store, submission_id)
    except assessor.AssessmentUnavailableError as exc:
        code = exc.status_code if exc.status_code in (502, 503, 504) else 502
        raise ApiError(code, "error", f"Assessment service unavailable: {exc}") from exc
    except assessor.AssessmentServiceError as exc:
        code = exc.status_code if exc.status_code in (400, 404, 409) else 502
        raise ApiError(code, "not_found" if code == 404 else "error", str(exc)) from exc
    except db.SubmissionError as exc:
        raise _map_store_error(exc) from exc
    except ValueError as exc:
        raise ApiError(500, "internal_error", str(exc)) from exc
    try:
        submission = store.get_submission(submission_id, role="lecturer")
    except db.SubmissionError as exc:
        raise _map_store_error(exc) from exc
    return 200, {"status": "ok", "submission": submission}


def handle_feedback(store: SubmissionStore, submission_id: int, body: dict[str, Any]) -> tuple[int, dict[str, Any]]:
    """PATCH /api/submissions/{id}/feedback -- {mark, feedback}; sets review_status=reviewed.

    TODO(M4): ``store.save_feedback`` validates ``0 <= mark <= max_mark``
    (falls back to the question's max_mark, else 400).
    """
    if "mark" not in body:
        raise ApiError(400, "error", "mark is required")
    try:
        submission = store.save_feedback(submission_id, body.get("mark"), body.get("feedback"))
    except db.SubmissionError as exc:
        raise _map_store_error(exc) from exc
    return 200, {"status": "ok", "submission": submission}


# ---------------------------------------------------------------------------
# HTTP plumbing
# ---------------------------------------------------------------------------
class SubmissionsHandler(BaseHTTPRequestHandler):
    server_version = "MPLabSubmissions/1.0"
    protocol_version = "HTTP/1.1"

    # Set by make_server().
    store: SubmissionStore

    # -- output ---------------------------------------------------------
    def _send_json(self, http_status: int, body: dict[str, Any]) -> None:
        data = json.dumps(body, ensure_ascii=False).encode("utf-8")
        self.send_response(http_status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(data)))
        self._send_cors_headers()
        self.end_headers()
        if self.command != "HEAD":
            self.wfile.write(data)

    def _send_cors_headers(self) -> None:
        # The frontend may be served from another port during development.
        self.send_header("Access-Control-Allow-Origin", "*")
        self.send_header("Access-Control-Allow-Methods", "GET, POST, PATCH, OPTIONS")
        self.send_header("Access-Control-Allow-Headers", "Content-Type")

    def _send_error_json(self, err: ApiError) -> None:
        self._send_json(
            err.http_status,
            {"status": err.code, "error": err.code, "message": err.message},
        )

    # -- input ----------------------------------------------------------
    def _read_json_body(self, required: bool = True) -> dict[str, Any]:
        try:
            length = int(self.headers.get("Content-Length") or 0)
        except ValueError:
            raise ApiError(400, "error", "Invalid Content-Length header")
        if length > MAX_BODY_BYTES:
            raise ApiError(400, "error", f"Request body too large (max {MAX_BODY_BYTES} bytes)")
        raw = self.rfile.read(length) if length else b""
        if not raw.strip():
            if required:
                raise ApiError(400, "error", "Request body must be a JSON object")
            return {}
        try:
            body = json.loads(raw.decode("utf-8"))
        except (UnicodeDecodeError, json.JSONDecodeError):
            raise ApiError(400, "error", "Request body is not valid JSON")
        if not isinstance(body, dict):
            raise ApiError(400, "error", "Request body must be a JSON object")
        return body

    # -- routing --------------------------------------------------------
    def _route(self, method: str) -> tuple[int, dict[str, Any]]:
        parts = urlsplit(self.path)
        path = parts.path.rstrip("/") or "/"
        query = parse_qs(parts.query, keep_blank_values=True)
        store = self.store

        if path == "/health":
            if method == "GET":
                return handle_health(store)
            raise ApiError(405, "error", f"{method} not allowed on {path}")

        if path == "/api/submissions":
            if method == "POST":
                return handle_create_submission(store, self._read_json_body())
            if method == "GET":
                return handle_list_submissions(store, query)
            raise ApiError(405, "error", f"{method} not allowed on {path}")

        match = _RETEST_PATH.match(path)
        if match:
            if method != "POST":
                raise ApiError(405, "error", f"{method} not allowed on {path}")
            return handle_retest(store, _parse_submission_id(match.group(1)))

        match = _FEEDBACK_PATH.match(path)
        if match:
            if method != "PATCH":
                raise ApiError(405, "error", f"{method} not allowed on {path}")
            submission_id = _parse_submission_id(match.group(1))
            return handle_feedback(store, submission_id, self._read_json_body())

        match = _SUBMISSION_PATH.match(path)
        if match:
            if method != "GET":
                raise ApiError(405, "error", f"{method} not allowed on {path}")
            return handle_get_submission(store, _parse_submission_id(match.group(1)), query)

        raise ApiError(404, "not_found", f"No route for {method} {path}")

    def _dispatch(self, method: str) -> None:
        try:
            http_status, body = self._route(method)
            self._send_json(http_status, body)
        except ApiError as err:
            self._send_error_json(err)
        except Exception as exc:  # last resort: never leak a traceback or HTML
            self.log_error("Unhandled error: %r", exc)
            self._send_error_json(ApiError(500, "internal_error", "Unexpected server error"))

    def do_GET(self) -> None:  # noqa: N802
        self._dispatch("GET")

    def do_POST(self) -> None:  # noqa: N802
        self._dispatch("POST")

    def do_PATCH(self) -> None:  # noqa: N802
        self._dispatch("PATCH")

    def do_PUT(self) -> None:  # noqa: N802
        self._dispatch("PUT")

    def do_DELETE(self) -> None:  # noqa: N802
        self._dispatch("DELETE")

    def do_OPTIONS(self) -> None:  # noqa: N802  (CORS preflight)
        self.send_response(HTTPStatus.NO_CONTENT)
        self.send_header("Content-Length", "0")
        self._send_cors_headers()
        self.end_headers()


def make_server(
    host: str = DEFAULT_HOST,
    port: int = DEFAULT_PORT,
    db_path: Optional[str] = None,
) -> ThreadingHTTPServer:
    """Build the server. ``db_path`` defaults to ``MPLAB_DB`` (see db.py)."""
    store = SubmissionStore(db_path)  # creates tables; PRAGMA foreign_keys=ON per connection

    class Handler(SubmissionsHandler):
        pass

    Handler.store = store
    httpd = ThreadingHTTPServer((host, port), Handler)
    httpd.daemon_threads = True
    return httpd


def main() -> None:
    host = os.environ.get(HOST_ENV_VAR, DEFAULT_HOST)
    try:
        port = int(os.environ.get(PORT_ENV_VAR, DEFAULT_PORT))
    except ValueError:
        sys.exit(f"{PORT_ENV_VAR} must be an integer")
    httpd = make_server(host, port)
    print(
        f"Submissions service on http://{host}:{port} (db: {httpd.RequestHandlerClass.store.db_path})",
        flush=True,
    )
    try:
        httpd.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        httpd.server_close()


if __name__ == "__main__":
    main()
