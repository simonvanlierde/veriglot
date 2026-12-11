"""A local web UI for reviewing findings: stdlib HTTP server, one static page, a small JSON API.

The server calls ``check_catalogs`` and ``apply_decisions`` like the CLI does and keeps no
review state: catalogs are read again for every request, so edits made elsewhere show up.
It listens on 127.0.0.1 only, accepts only its own ``Host`` values (DNS rebinding), needs a
per-run token on every ``/api`` request and sends no CORS headers.
"""

import csv
import hmac
import io
import json
import secrets
import threading
from dataclasses import asdict
from http import HTTPStatus
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from importlib import resources
from typing import TYPE_CHECKING, Any

from veriglot.apply import DecisionRow, Outcome, apply_decisions
from veriglot.catalog import load_catalog
from veriglot.csvio import read_decisions, read_findings, write_findings
from veriglot.review import MODEL_ONLY_KINDS, Finding, check_catalogs, fingerprint

if TYPE_CHECKING:
    from collections.abc import Callable
    from pathlib import Path

SCHEMA_VERSION = 1
# A review-model CSV of 2,142 findings is 0.9 MB, and JSON escaping adds to that.
MAX_BODY = 8 * 1024 * 1024
TOKEN_HEADER = "X-Veriglot-Token"  # noqa: S105 - a header name, not a secret
_STATIC = {
    "/": ("index.html", "text/html; charset=utf-8"),
    "/app.js": ("app.js", "text/javascript; charset=utf-8"),
    "/style.css": ("style.css", "text/css; charset=utf-8"),
}
_UNREADABLE = "the catalog could not be read or written"
_DECISIONS = frozenset({"accept", "edit", "reject", ""})
_CSP = (
    "default-src 'none'; script-src 'self'; style-src 'self'; connect-src 'self'; base-uri 'none'; form-action 'none'"
)


class _HttpError(Exception):
    def __init__(self, status: HTTPStatus, message: str) -> None:
        super().__init__(message)
        self.status = status


class ReviewServer(ThreadingHTTPServer):
    """Serves one source catalog and its target catalogs on the loopback interface."""

    def __init__(self, source: Path, targets: dict[str, Path], read_only: tuple[str, ...], token: str, port: int):
        super().__init__(("127.0.0.1", port), _Handler)
        self.source, self.targets, self.read_only, self.token = source, targets, read_only, token
        self.lock = threading.Lock()
        self.hosts = {f"127.0.0.1:{self.server_port}", f"localhost:{self.server_port}"}

    @property
    def url(self) -> str:
        """The address to open: the token rides in the fragment, which browsers never send."""
        return f"http://127.0.0.1:{self.server_port}/#token={self.token}"

    def findings(self) -> tuple[list[Finding], list[dict[str, str]]]:
        """Findings for every readable target, from the files as they are now, and the unreadable locales."""
        source = load_catalog(self.source)
        found: list[Finding] = []
        errors: list[dict[str, str]] = []
        for locale, path in self.targets.items():
            try:
                found += check_catalogs(source, load_catalog(path), self.read_only)
            except OSError, ValueError, RuntimeError:
                errors.append({"locale": locale, "message": _UNREADABLE})
        return found, errors

    def model_findings(self, rows: list[Finding]) -> list[tuple[Finding, bool]]:
        """The model's own findings among ``rows``, each with True when its texts changed since the review.

        Rows of a kind the checks report are left out: the page has the checks' current findings,
        and a CSV row does not say whether a check or the model reported it. So is a row whose id
        does not match its locale, key and kind (apply reads the id), and a repeated id.
        """
        source = load_catalog(self.source)
        targets = {}
        for locale, path in self.targets.items():
            try:
                targets[locale] = load_catalog(path)
            except OSError, ValueError, RuntimeError:
                continue  # findings() reports the locale as unreadable
        out, seen = [], set()
        for f in rows:
            if f.kind not in MODEL_ONLY_KINDS or f.locale not in targets or f.id in seen:
                continue
            if f.id != f"{f.locale}:{f.key}:{f.kind}":
                continue
            seen.add(f.id)
            src, now = source.entries.get(f.key), targets[f.locale].entries.get(f.key)
            current = fingerprint(src.text if src else "", now.text if now else "")
            out.append((f, current != f.fingerprint))
        return out

    def decide(self, rows: list[DecisionRow], *, dry_run: bool) -> tuple[list[Outcome], bool]:
        """Apply rows per locale; a locale that cannot be read or written rejects only its own rows."""
        source = load_catalog(self.source)
        outcomes: dict[int, Outcome] = {}
        written = False
        with self.lock:
            for locale, path in self.targets.items():
                mine = [i for i, r in enumerate(rows) if r.id.partition(":")[0] == locale]
                try:
                    target = load_catalog(path)
                    report = apply_decisions(
                        source, target, [rows[i] for i in mine], read_only=self.read_only, dry_run=dry_run
                    )
                except OSError, ValueError, RuntimeError:
                    outcomes |= {i: Outcome(rows[i].id, "rejected", "unreadable", _UNREADABLE) for i in mine}
                    continue
                written |= report.written
                outcomes |= dict(zip(mine, report.outcomes, strict=True))
        unknown = "no catalog for this locale"
        return [outcomes.get(i) or Outcome(r.id, "rejected", "unknown", unknown) for i, r in enumerate(rows)], written


def make_server(
    source: Path,
    targets: list[Path],
    read_only: tuple[str, ...] = (),
    *,
    port: int = 0,
    token: str | None = None,
) -> ReviewServer:
    """Load the catalogs (so a bad file fails now) and bind 127.0.0.1:``port`` (0: any free port).

    Raises:
        ValueError: two targets share a locale.
    """
    by_locale: dict[str, Path] = {}
    load_catalog(source)
    for path in targets:
        if path.resolve() == source.resolve():
            continue
        locale = load_catalog(path).locale
        if locale in by_locale:
            msg = f"{path} and {by_locale[locale]} are both locale {locale!r}"
            raise ValueError(msg)
        by_locale[locale] = path
    return ReviewServer(source, by_locale, read_only, token or secrets.token_urlsafe(24), port)


class _Handler(BaseHTTPRequestHandler):
    server: ReviewServer  # ty: ignore[invalid-mutable-override]
    protocol_version = "HTTP/1.1"
    timeout = 10  # seconds a client may stall on a read

    def do_GET(self) -> None:
        self._serve(self._get)

    def do_POST(self) -> None:
        self._serve(self._post)

    def log_message(self, format: str, *args: Any) -> None:  # noqa: A002, ANN401 - http.server API
        """Keep the terminal quiet: the URL is the only output."""

    def _serve(self, route: Any) -> None:  # noqa: ANN401
        try:
            path = self._authorize()
            status, ctype, body = route(path)
        except _HttpError as exc:
            status, ctype, body = exc.status, "application/json", _json({"error": str(exc)})
            self.close_connection = True  # an unread request body may still be on the wire
        except OSError, ValueError, RuntimeError:
            # The text of these errors holds file paths, so it stays out of the reply.
            status, ctype, body = (
                HTTPStatus.INTERNAL_SERVER_ERROR,
                "application/json",
                _json({"error": "internal error"}),
            )
        self.send_response(status)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("Content-Security-Policy", _CSP)
        self.send_header("Referrer-Policy", "no-referrer")
        self.end_headers()
        self.wfile.write(body)

    def _authorize(self) -> str:
        if self.headers.get("Host") not in self.server.hosts:
            raise _HttpError(HTTPStatus.FORBIDDEN, "unexpected Host header")
        path = self.path.split("?", 1)[0]
        sent = self.headers.get(TOKEN_HEADER, "").encode()
        if path.startswith("/api/") and not hmac.compare_digest(sent, self.server.token.encode()):
            raise _HttpError(HTTPStatus.FORBIDDEN, "missing or wrong token")
        return path

    def _get(self, path: str) -> tuple[HTTPStatus, str, bytes]:
        if path in _STATIC:
            name, ctype = _STATIC[path]
            return HTTPStatus.OK, ctype, resources.files("veriglot.web").joinpath(name).read_bytes()
        if path == "/api/findings":
            found, errors = self.server.findings()
            payload = {
                "errors": errors,
                "schema_version": SCHEMA_VERSION,
                "locales": list(self.server.targets),
                "read_only": list(self.server.read_only),
                "findings": [{**f.to_dict(), "origin": "check"} for f in found],
            }
            return HTTPStatus.OK, "application/json", _json(payload)
        raise _HttpError(HTTPStatus.NOT_FOUND, "not found")

    def _post(self, path: str) -> tuple[HTTPStatus, str, bytes]:
        if path not in {"/api/decisions", "/api/export", "/api/import"}:
            raise _HttpError(HTTPStatus.NOT_FOUND, "not found")
        body = self._body()
        if path == "/api/decisions":
            rows = _rows(body.get("rows"))
            dry_run = body.get("dry_run", False)
            if not isinstance(dry_run, bool):
                raise _HttpError(HTTPStatus.BAD_REQUEST, "dry_run must be true or false")
            outcomes, written = self.server.decide(rows, dry_run=dry_run)
            payload = {"schema_version": SCHEMA_VERSION, "written": written, "outcomes": [asdict(o) for o in outcomes]}
            return HTTPStatus.OK, "application/json", _json(payload)
        if path == "/api/export":
            decisions = {r.id: r for r in _rows(body.get("decisions"))}
            if any(r.decision not in _DECISIONS for r in decisions.values()):
                raise _HttpError(HTTPStatus.BAD_REQUEST, "decision must be accept, edit, reject or empty")
            model = [f for f, _ in self._model(body)] if "csv" in body else []
            out = io.StringIO()
            write_findings(self.server.findings()[0] + model, out, decisions)
            return HTTPStatus.OK, "text/csv; charset=utf-8", out.getvalue().encode()
        rows = _read_csv(body, read_decisions)
        model = [{**f.to_dict(), "origin": "model", "stale": stale} for f, stale in self._model(body)]
        payload = {"schema_version": SCHEMA_VERSION, "rows": [asdict(r) for r in rows], "findings": model}
        return HTTPStatus.OK, "application/json", _json(payload)

    def _model(self, body: dict[str, Any]) -> list[tuple[Finding, bool]]:
        return self.server.model_findings(_read_csv(body, read_findings))

    def _body(self) -> dict[str, Any]:
        try:
            length = int(self.headers.get("Content-Length", ""))
        except ValueError:
            raise _HttpError(HTTPStatus.LENGTH_REQUIRED, "Content-Length required") from None
        if length < 0:
            raise _HttpError(HTTPStatus.BAD_REQUEST, "negative Content-Length")
        if length > MAX_BODY:
            raise _HttpError(HTTPStatus.REQUEST_ENTITY_TOO_LARGE, f"body over {MAX_BODY} bytes")
        try:
            body = json.loads(self.rfile.read(length))
        except TimeoutError as exc:
            raise _HttpError(HTTPStatus.REQUEST_TIMEOUT, "request body did not arrive") from exc
        except (ValueError, RecursionError) as exc:  # ValueError includes UnicodeDecodeError
            raise _HttpError(HTTPStatus.BAD_REQUEST, "body is not JSON") from exc
        if not isinstance(body, dict):
            raise _HttpError(HTTPStatus.BAD_REQUEST, "body must be a JSON object")
        return body


def _read_csv[T](body: dict[str, Any], reader: Callable[[io.StringIO], list[T]]) -> list[T]:
    text = body.get("csv")
    if not isinstance(text, str):
        raise _HttpError(HTTPStatus.BAD_REQUEST, "csv must be a string")
    try:
        return reader(io.StringIO(text.removeprefix(chr(0xFEFF)), newline=""))
    except (ValueError, csv.Error) as exc:
        raise _HttpError(HTTPStatus.BAD_REQUEST, str(exc)) from exc


def _rows(raw: object) -> list[DecisionRow]:
    if not isinstance(raw, list):
        raise _HttpError(HTTPStatus.BAD_REQUEST, "rows must be a list")
    rows = []
    for item in raw:
        if not isinstance(item, dict) or not isinstance(item.get("id"), str):
            raise _HttpError(HTTPStatus.BAD_REQUEST, "each row needs a string id")
        fields = {k: item.get(k) for k in ("fingerprint", "decision", "proposed", "edited", "note")}
        text_ok = all(v is None or isinstance(v, str) for v in fields.values())
        if not text_ok or not isinstance(fields["fingerprint"], str):
            raise _HttpError(HTTPStatus.BAD_REQUEST, "row fields must be strings")
        rows.append(
            DecisionRow(
                id=item["id"],
                fingerprint=fields["fingerprint"] or "",
                decision=fields["decision"] or "",
                proposed=fields["proposed"],
                edited=fields["edited"],
                note=fields["note"] or "",
            )
        )
    return rows


def _json(payload: object) -> bytes:
    return json.dumps(payload, ensure_ascii=False).encode()
