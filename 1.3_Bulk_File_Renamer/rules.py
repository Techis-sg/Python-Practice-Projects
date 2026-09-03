"""Rule engine: map a file's metadata to a destination subfolder.

Rules are declarative class instances rather than raw expressions, which
is an explicit OWASP choice: untrusted rule input is **never** evaluated
via ``eval()``/``exec()`` or string-executed code. Folder destinations
are produced by safe, constrained formatters.

A rule is a predicate plus a destination template. The first rule whose
predicate matches wins (first-match-wins), evaluated in declaration
order. Templates support a fixed set of tokens derived from
:class:`FileMeta`.
"""

from __future__ import annotations

import re
from abc import ABC, abstractmethod
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path

from models import FileMeta

# Token -> FileMeta attribute mapping for destination templates.
_TOKEN_ATTRS = {
    "ext": "ext",
    "year": "year",
    "month": "month",
    "dirname": "dirname",
}

# Template token pattern, e.g. "{year}/{month}" or a literal "/".
_TEMPLATE_TOKEN_RE = re.compile(r"\{(year|month|ext|dirname)\}")


class RuleError(Exception):
    """Raised for malformed rule configuration."""


@dataclass(frozen=True)
class Rule:
    """A single mapping of a predicate to a destination template.

    Attributes:
        name: Human-readable label used in reports.
        template: Destination path template relative to the target root,
            e.g. ``photos/{year}/{month}`` or ``docs/{ext}``.
        matcher: A callable predicate over :class:`FileMeta` returning
            whether this rule applies to the file.
    """

    name: str
    template: str
    matcher: "_Matcher"


class _Matcher(ABC):
    """Abstract predicate over :class:`FileMeta`."""

    @abstractmethod
    def matches(self, meta: FileMeta) -> bool:
        """Return True if the rule applies to ``meta``."""
        raise NotImplementedError


class ExtensionMatcher(_Matcher):
    """Matches by lowercase file extension."""

    def __init__(self, *extensions: str) -> None:
        self._exts = {e.lower().lstrip(".") for e in extensions}

    def matches(self, meta: FileMeta) -> bool:
        return meta.ext in self._exts


class BeforeDateMatcher(_Matcher):
    """Matches files taken/dated before a given local date."""

    def __init__(self, year: int, month: int = 1, day: int = 1) -> None:
        self._cutoff = datetime(year, month, day, tzinfo=timezone.utc)

    def matches(self, meta: FileMeta) -> bool:
        return meta.taken < self._cutoff


def build_rules(rules: dict[str, dict], default_template: str) -> list[Rule]:
    """Validate raw rule config and produce ordered :class:`Rule` objects.

    Supported rule kinds (``matcher`` value):
        - ``ext``: ``{"extensions": ["jpg", "png"]}``
        - ``before``: ``{"date": "2020-01-01"}``

    Args:
        rules: Ordered mapping of rule-name -> rule spec.
        default_template: Destination template for files matching no rule.

    Returns:
        Ordered list of rules.

    Raises:
        RuleError: If any rule spec is malformed.
    """
    built: list[Rule] = []
    for name, spec in rules.items():
        if not isinstance(spec, dict):
            raise RuleError(f"Rule {name!r} must be a dict")
        template = spec.get("template", default_template)
        _validate_template(template)
        matcher = _build_matcher(name, spec)
        built.append(Rule(name=name, template=template, matcher=matcher))

    # A catch-all default rule appended last so unmatched files still map
    # somewhere deterministic instead of erroring.
    if default_template:
        _validate_template(default_template)
        built.append(Rule(name="__default__", template=default_template, matcher=_AlwaysMatcher()))
    return built


def apply_rules(rules: list[Rule], meta: FileMeta) -> str:
    """Return the destination subfolder (POSIX-relative) for ``meta``.

    Args:
        rules: Ordered rules from :func:`build_rules`.
        meta: File metadata to classify.

    Returns:
        A normalized relative folder path, or empty string for root.
    """
    for rule in rules:
        if rule.matcher.matches(meta):
            return render_template(rule.template, meta)
    return ""


def render_template(template: str, meta: FileMeta) -> str:
    """Render a destination template to a safe relative path.

    Only the fixed token set is substituted; any residual ``{...}``
    fragment is rejected so an unknown token never silently becomes a
    folder name containing braces (OWASP - misconfiguration).

    Args:
        template: Template string with ``{token}`` placeholders.
        meta: File metadata providing token values.

    Returns:
        POSIX-normalized relative path.

    Raises:
        RuleError: If the template contains an unknown token.
    """
    year = meta.taken.year
    month = f"{meta.taken.month:02d}"

    def repl(match: re.Match) -> str:
        token = match.group(1)
        if token == "year":
            return str(year)
        if token == "month":
            return month
        if token == "ext":
            return meta.ext or "none"
        if token == "dirname":
            return meta.dirname or "root"
        return match.group(0)

    rendered = _TEMPLATE_TOKEN_RE.sub(repl, template)
    if "{" in rendered or "}" in rendered:
        raise RuleError(f"Unknown template token in {template!r}")

    # Normalize separators and drop empty segments (handles both "/" and
    # "\" from config), then reject traversal attempts.
    segments = [s for s in Path(rendered).parts if s not in {"", "."}]
    if any(seg in {"..", "~"} for seg in segments):
        raise RuleError(f"Template escapes target root: {template!r}")
    return "/".join(segments)


class _AlwaysMatcher(_Matcher):
    """Matches every file (used for the default catch-all rule)."""

    def matches(self, meta: FileMeta) -> bool:
        return True


def _validate_template(template: str) -> None:
    """Reject empty or control-character-bearing templates.

    Static folder names (e.g. ``docs``) and tokenized templates (e.g.
    ``photos/{year}/{month}``) are both allowed; unknown ``{...}``
    tokens are rejected later during rendering.
    """
    if not isinstance(template, str) or not template:
        raise RuleError("Rules template must be a non-empty string")
    if "{" in template and "}" not in template:
        raise RuleError(f"Template {template!r} has unbalanced braces")
    # Reject control characters, which could corrupt terminal/report output
    # or produce surprising paths (OWASP - output/format integrity).
    if re.search(r"[\x00-\x1f\x7f]", template):
        raise RuleError(f"Template {template!r} contains control characters")

    # Fail fast on path traversal in static templates; tokenized values
    # are re-checked at render time.
    segments = [s for s in re.split(r"[/\\]", template) if s]
    if any(p in {"..", "~"} for p in segments):
        raise RuleError(f"Template {template!r} escapes the target root")


def _build_matcher(name: str, spec: dict) -> _Matcher:
    """Construct a matcher from a rule spec, validating keys."""
    matcher = spec.get("matcher")
    if matcher == "ext":
        exts = spec.get("extensions")
        if not isinstance(exts, (list, tuple)) or not exts:
            raise RuleError(f"Rule {name!r}: 'ext' matcher needs non-empty extensions")
        return ExtensionMatcher(*exts)

    if matcher == "before":
        raw = spec.get("date")
        try:
            parsed = datetime.strptime(str(raw), "%Y-%m-%d")
        except (ValueError, TypeError) as exc:
            raise RuleError(f"Rule {name!r}: invalid 'before' date {raw!r}") from exc
        return BeforeDateMatcher(parsed.year, parsed.month, parsed.day)

    raise RuleError(f"Rule {name!r}: unknown matcher {matcher!r} (use 'ext' or 'before')")
