"""Parse CSV into validated records, keeping row numbers for the preview."""
import csv
import io
import re
from urllib.parse import unquote, urlsplit, urlunsplit

from engine.merge_sort import merge_sort

DEFAULT_STRENGTH = 5
MAX_FILE = 2_000_000
MAX_ROWS = 5000


def linkedin_url(value):
    url = urlsplit(value.strip())
    host = url.hostname or ""
    path = unquote(url.path).strip("/").casefold()
    if (url.scheme not in ("http", "https") or url.username or url.password
            or not re.fullmatch(r"(?:[a-z]{2,3}\.|www\.)?linkedin\.com", host)
            or not re.fullmatch(r"in/[\w~-]+", path)):
        raise ValueError("Enter a LinkedIn profile URL ending in /in/your-profile")
    return "https://www.linkedin.com/" + path


def optional_linkedin_url(value):
    try:
        return linkedin_url(value)
    except ValueError:
        return None


def profile_url(value):
    if not value:
        return None
    if len(value) > 2048:
        raise ValueError("Profile URL exceeds 2,048 characters")
    if any(c.isspace() or ord(c) < 32 for c in value):
        raise ValueError("Profile URL contains whitespace or control characters")
    url = urlsplit(value)
    if url.scheme not in ("http", "https") or not url.hostname or url.username or url.password:
        raise ValueError("Profile URL must be an HTTP(S) URL without credentials")
    return optional_linkedin_url(value) or urlunsplit((url.scheme, url.netloc.lower(), url.path.rstrip("/"), url.query, ""))


def csv_rows(raw, required, name, errors, recognizable=None):
    try:
        if len(raw.encode("utf-8")) > MAX_FILE:
            raise ValueError("File exceeds 2 MB")
        # LinkedIn can include prose before the CSV. Find the header on a physical line,
        # then parse the actual table with CSV quoting and multiline records enabled.
        lines = raw.lstrip("\ufeff").splitlines(keepends=True)
        for index, line in enumerate(lines[:50]):
            try:
                header = [v.strip().casefold() for v in next(csv.reader([line], strict=True))]
            except csv.Error:
                continue
            if required <= set(header) and (not recognizable or recognizable & set(header)):
                break
        else:
            raise ValueError("Expected CSV header with " + ", ".join(merge_sort(list(recognizable or required))))
        if len(header) != len(set(header)):
            raise ValueError("Duplicate column headings")
        reader = csv.reader(io.StringIO("".join(lines[index + 1:]), newline=""), strict=True)
        for count in range(MAX_ROWS + 1):
            row_number = index + 2 + reader.line_num
            row = next(reader, None)
            if row is None:
                return
            if count == MAX_ROWS:
                raise ValueError("File exceeds 5,000 rows")
            if not any(v.strip() for v in row):
                continue
            if len(row) != len(header):
                errors.append(f"{name} row {row_number}: expected {len(header)} columns, got {len(row)}")
                continue
            yield row_number, dict(zip(header, (v.strip() for v in row)))
    except (csv.Error, ValueError) as exc:
        errors.append(f"{name}: {exc}")


def parse_import(kind, people_csv, edges_csv):
    errors, people, edges = [], [], []
    missing = dict.fromkeys(("company", "position", "profile_url"), 0)
    linkedin = kind == "linkedin"
    if linkedin:
        missing["connected_on"] = 0
    required = set() if linkedin else {"person_id", "name"}
    recognized = {"first name", "last name"} if linkedin else None
    ids = set()
    for row, values in csv_rows(people_csv, required, "People", errors, recognized):
        try:
            key = str(row) if linkedin else values["person_id"]
            name = (" ".join(values.get(k, "") for k in ("first name", "last name")).strip()
                    if linkedin else values["name"])
            if not key or not name or len(key) > 200 or len(name) > 200:
                raise ValueError("Name and ID are required and must be at most 200 characters")
            if key in ids:
                raise ValueError(f"Repeated person_id {key!r}")
            url = (values.get("profile url") or values.get("url")) if linkedin else values.get("profile_url")
            record = {"key": key, "row": row, "name": name, "company": values.get("company") or None,
                      "position": values.get("position") or None,
                      "profile_url": profile_url(url),
                      "connected_on": (values.get("connected on") or None) if linkedin else None}
            for field in ("company", "position", "connected_on"):
                if len(record[field] or "") > 200:
                    raise ValueError(f"{field.replace('_', ' ').capitalize()} exceeds 200 characters")
            ids.add(key)
            people.append(record)
            for field in missing:
                missing[field] += record[field] is None
        except ValueError as exc:
            errors.append(f"People row {row}: {exc}")
    if edges_csv.strip() and not linkedin:
        for row, values in csv_rows(edges_csv, {"source_id", "target_id"}, "Relationships", errors):
            try:
                a, b = values["source_id"], values["target_id"]
                if a not in ids or b not in ids or a == b:
                    raise ValueError("Both endpoints must be distinct person IDs in the people file")
                edges.append((a, b, row))
            except ValueError as exc:
                errors.append(f"Relationships row {row}: {exc}")
    return people, edges, missing, errors
