"""Opt-in business-rule checking: spec rules the XSD cannot express.

The XSD, odmlib's descriptors, the OID checker and the Cerberus schemas check
structure. Some rules are stated only in the specification prose, or are XSD
constraints that odmlib's descriptors cannot represent (an ``xs:choice``, an exact
cardinality). This module checks those, on request. Loading never runs it, so load
strictness is unchanged.

A rule set is a sequence of :class:`Rule` objects, one module per model
(``odmlib.odm_2_0.rules.business_rules``). :class:`BusinessRuleChecker` runs a rule
set over an element tree::

    from odmlib.business_rules import create_rule_checker

    checker = create_rule_checker("odm_2_0")
    if not checker.check(odm):
        for finding in checker.findings:
            print(finding)

    odm.verify_business_rules(checker)            # fail-fast: raises the first error
    errors = odm.validate(collect_errors=True, rule_checker=checker)   # fourth layer

**Scope.** odmlib checks rules about the *content* of the model: what the XSD cannot
express, or what the spec states for an element and the metadata it refers to.
Published conformance rule sets, and checks on the file as written (line numbers,
element order, undeclared content), belong to tools built on odmlib, such as
defineutils' ``defineconform``.

A check reads only ``element.__dict__``, never the descriptors, so it never creates
children in the tree it inspects and works on a permissively loaded tree.

.. versionadded:: 0.3.0
"""
from __future__ import annotations

import importlib
import warnings
from dataclasses import dataclass, field
from typing import Any, Callable, Dict, Iterable, Iterator, List, Optional, Tuple

import odmlib.odm_element as OE
from odmlib.exceptions import (
    OdmlibBusinessRuleError,
    OdmlibBusinessRuleWarning,
    OdmlibTypeError,
)

ERROR = "error"
WARNING = "warning"
SEVERITIES = (ERROR, WARNING)

#: Attributes that identify an element in a finding's path, most specific first.
_KEY_ATTRS = ("OID", "ID", "SubjectKey", "StudyEventOID", "ItemGroupOID", "ItemOID",
              "TransitionOID", "Name")
_REPEAT_KEYS = ("StudyEventRepeatKey", "ItemGroupRepeatKey")

#: Containers whose StudyOID/MetaDataVersionOID say which metadata their data uses.
_DATA_CONTAINERS = ("ClinicalData", "ReferenceData")


@dataclass(frozen=True)
class Skip:
    """Yielded by a check that cannot be evaluated, typically for want of metadata.

    The checker records it in :attr:`BusinessRuleChecker.skipped`; it is not a finding.
    """

    reason: str


@dataclass(frozen=True)
class Rule:
    """One business rule.

    Attributes:
        id: Unique identifier, e.g. ``"ODM20-M02"``.
        element: The class name the rule applies to (``"ItemData"``). The checker
            runs ``check`` on every element of that class.
        severity: ``"error"`` or ``"warning"``; the default for this rule's findings.
        summary: One line stating the rule.
        citation: Where the rule comes from (spec section, XSD file and lines, or an
            odm-v2 ``discrepancies.md`` ID).
        check: ``check(element, ctx)`` yields one item per problem found:

            * a ``str`` -- a finding with the rule's severity;
            * a ``(severity, str)`` tuple -- a finding with that severity;
            * a :class:`Skip` -- the rule could not be evaluated for this element.

            It must read only ``element.__dict__`` (see the module docstring).
    """

    id: str
    element: str
    severity: str
    summary: str
    citation: str
    check: Callable[[Any, "RuleContext"], Iterable[Any]]

    def __post_init__(self) -> None:
        if self.severity not in SEVERITIES:
            raise OdmlibTypeError(
                f"Rule {self.id}: severity must be one of {SEVERITIES}, "
                f"got {self.severity!r}")
        if not self.id or not self.citation:
            raise OdmlibTypeError(f"Rule {self.id!r} needs an id and a citation")


@dataclass(frozen=True)
class Finding:
    """A rule violation found by :class:`BusinessRuleChecker`.

    Attributes:
        rule_id, severity, message, citation: From the rule and its check.
        element_type: Class name of the offending element.
        element_path: Where it is, e.g.
            ``"ODM > ClinicalData > SubjectData(SubjectKey=001) > ItemGroupData(ItemGroupOID=IG.VS)"``.
    """

    rule_id: str
    severity: str
    message: str
    citation: str
    element_type: str
    element_path: str

    def __str__(self) -> str:
        return f"{self.rule_id} ({self.severity}): {self.message} [{self.element_path}]"

    def to_exception(self) -> OdmlibBusinessRuleError:
        """This finding as an :class:`~odmlib.exceptions.OdmlibBusinessRuleError`."""
        return OdmlibBusinessRuleError(
            self.message, rule_id=self.rule_id, citation=self.citation,
            severity=self.severity, element_path=self.element_path,
            element_type=self.element_type)

    def to_warning(self) -> OdmlibBusinessRuleWarning:
        """This finding as an :class:`~odmlib.exceptions.OdmlibBusinessRuleWarning`."""
        return OdmlibBusinessRuleWarning(
            self.message, rule_id=self.rule_id, citation=self.citation,
            severity=self.severity, element_path=self.element_path,
            element_type=self.element_type)


@dataclass(frozen=True)
class SkippedCheck:
    """A rule that could not be evaluated on one element (see :class:`Skip`)."""

    rule_id: str
    element_path: str
    reason: str


class RuleContext:
    """What a check may consult besides the element itself.

    Attributes:
        root: The element the checker was run on.
        ancestors: The elements from ``root`` down to the current element's parent.
    """

    def __init__(self, root: Any, metadata_sources: Tuple[Any, ...]) -> None:
        self.root = root
        self.ancestors: Tuple[Any, ...] = ()
        self._metadata_sources = metadata_sources
        self._index: Optional[Dict[Tuple[Optional[str], str], Dict[str, Any]]] = None

    @property
    def parent(self) -> Any:
        """The current element's parent, or ``None`` at the root."""
        return self.ancestors[-1] if self.ancestors else None

    def nearest(self, *class_names: str) -> Any:
        """The closest ancestor whose class name is one of *class_names*, or ``None``."""
        for ancestor in reversed(self.ancestors):
            if type(ancestor).__name__ in class_names:
                return ancestor
        return None

    def data_context(self) -> Tuple[Optional[str], Optional[str]]:
        """``(StudyOID, MetaDataVersionOID)`` of the enclosing ClinicalData or ReferenceData."""
        container = self.nearest(*_DATA_CONTAINERS)
        if container is None:
            return None, None
        return container.__dict__.get("StudyOID"), container.__dict__.get("MetaDataVersionOID")

    def metadata(self, study_oid: Optional[str], mdv_oid: Optional[str]) -> Optional[Dict[str, Any]]:
        """``{OID: definition}`` for one MetaDataVersion, or ``None`` if it is not available.

        Looks in the checked document first, then in the checker's ``metadata``. A
        MetaDataVersion given without its Study matches any StudyOID. ``Include`` is
        not followed.
        """
        if mdv_oid is None:
            return None
        if self._index is None:
            self._index = {}
            for source in (self.root,) + self._metadata_sources:
                for key, defs in _index_metadata(source).items():
                    self._index.setdefault(key, defs)
        found = self._index.get((study_oid, mdv_oid))
        return found if found is not None else self._index.get((None, mdv_oid))

    def definition(self, study_oid: Optional[str], mdv_oid: Optional[str], oid: Optional[str]) -> Any:
        """The definition with *oid* in that MetaDataVersion, or ``None``."""
        defs = self.metadata(study_oid, mdv_oid)
        if defs is None or oid is None:
            return None
        return defs.get(oid)


class BusinessRuleChecker:
    """Runs a set of :class:`Rule` objects over an element tree.

    Unlike an OID checker, it holds no state between runs that affects the result:
    each run resets :attr:`findings` and :attr:`skipped`, so one instance can check
    many documents.

    Args:
        rules: The rule set, e.g. ``odmlib.odm_2_0.rules.business_rules.RULES``.
        select: Rule IDs to run; all rules when ``None``.
        ignore: Rule IDs not to run.
        metadata: An ``ODM``, ``Study`` or ``MetaDataVersion`` (or a list of them)
            to use when the checked document lacks the metadata a rule needs, as a
            ClinicalData-only file does. The document's own metadata is used first.
        warnings_as_errors: Treat warning findings as errors. Their ``severity``
            still says ``"warning"``.

    Raises:
        OdmlibTypeError: Duplicate rule IDs, or an unknown ID in ``select``/``ignore``.

    Attributes:
        rules: The rules that run, after ``select`` and ``ignore``.
        findings: Every finding of the last run, in document order.
        skipped: Every :class:`SkippedCheck` of the last run.
    """

    def __init__(self, rules: Iterable[Rule], *, select: Optional[Iterable[str]] = None,
                 ignore: Optional[Iterable[str]] = None, metadata: Any = None,
                 warnings_as_errors: bool = False) -> None:
        all_rules = tuple(rules)
        known: Dict[str, Rule] = {}
        for rule in all_rules:
            if rule.id in known:
                raise OdmlibTypeError(f"Duplicate business rule ID {rule.id!r}")
            known[rule.id] = rule
        selected = _id_set(select, known, "select")
        ignored = _id_set(ignore, known, "ignore") or set()
        self.rules: Tuple[Rule, ...] = tuple(
            r for r in all_rules
            if (selected is None or r.id in selected) and r.id not in ignored)
        self.warnings_as_errors = warnings_as_errors
        self._metadata: Tuple[Any, ...] = _metadata_sources(metadata)
        self._by_element: Dict[str, List[Rule]] = {}
        for rule in self.rules:
            self._by_element.setdefault(rule.element, []).append(rule)
        self.findings: List[Finding] = []
        self.skipped: List[SkippedCheck] = []

    def is_error(self, finding: Finding) -> bool:
        """True if *finding* counts as an error (its severity, or ``warnings_as_errors``)."""
        return finding.severity == ERROR or self.warnings_as_errors

    @property
    def errors(self) -> List[Finding]:
        """The findings of the last run that count as errors."""
        return [f for f in self.findings if self.is_error(f)]

    @property
    def warnings(self) -> List[Finding]:
        """The findings of the last run that are only warnings."""
        return [f for f in self.findings if not self.is_error(f)]

    def check(self, root: Any) -> bool:
        """Run every rule over *root* and its descendants, collecting all findings.

        Raises nothing for a finding and issues no Python warnings: read
        :attr:`findings` (or :attr:`errors` / :attr:`warnings`) and :attr:`skipped`.

        Returns:
            True when no finding counts as an error.
        """
        for _ in self._iter_findings(root):
            pass
        return not self.errors

    def verify(self, root: Any) -> bool:
        """Fail-fast run: raise the first error, warn for each warning met before it.

        Called by :meth:`~odmlib.odm_element.ODMElement.verify_business_rules`.

        Raises:
            OdmlibBusinessRuleError: The first finding, in document order, that
                counts as an error.
        """
        for finding in self._iter_findings(root):
            if self.is_error(finding):
                raise finding.to_exception()
            warnings.warn(finding.to_warning(), stacklevel=3)
        return True

    def _iter_findings(self, root: Any) -> Iterator[Finding]:
        """Walk *root*, recording and yielding each finding in document order."""
        self.findings = []
        self.skipped = []
        ctx = RuleContext(root, self._metadata)
        yield from self._walk(root, ctx, [], [_path_label(root, None)])

    def _walk(self, elem: Any, ctx: RuleContext, ancestors: List[Any],
              path: List[str]) -> Iterator[Finding]:
        ctx.ancestors = tuple(ancestors)
        element_type = type(elem).__name__
        for rule in self._by_element.get(element_type, ()):
            for item in rule.check(elem, ctx):
                if isinstance(item, Skip):
                    self.skipped.append(SkippedCheck(rule.id, " > ".join(path), item.reason))
                    continue
                severity, message = (item if isinstance(item, tuple)
                                     else (rule.severity, item))
                finding = Finding(rule.id, severity, message, rule.citation,
                                  element_type, " > ".join(path))
                self.findings.append(finding)
                yield finding
        ancestors.append(elem)
        for value in list(elem.__dict__.values()):
            if isinstance(value, OE.ODMElement):
                children = [value]
            elif isinstance(value, list):
                children = [v for v in value if isinstance(v, OE.ODMElement)]
            else:
                continue
            for position, child in enumerate(children, 1):
                path.append(_path_label(child, position if len(children) > 1 else None))
                yield from self._walk(child, ctx, ancestors, path)
                path.pop()
        ancestors.pop()
        ctx.ancestors = tuple(ancestors)


def create_rule_checker(model_package: str, **kwargs: Any) -> BusinessRuleChecker:
    """A :class:`BusinessRuleChecker` with the rule set of *model_package*.

    Args:
        model_package: An odmlib model package with a rule set, e.g. ``"odm_2_0"``.
        **kwargs: Passed to :class:`BusinessRuleChecker` (``select``, ``ignore``,
            ``metadata``, ``warnings_as_errors``).

    Raises:
        OdmlibTypeError: The package has no business-rule set.
    """
    try:
        module = importlib.import_module(f"odmlib.{model_package}.rules.business_rules")
    except ModuleNotFoundError as ex:
        raise OdmlibTypeError(
            f"odmlib has no business rules for model package {model_package!r}",
            hint="Rule sets exist for: odm_2_0",
        ) from ex
    return BusinessRuleChecker(module.RULES, **kwargs)


# ---------------------------------------------------------------------------
# Shared checks: the same rule in more than one model (ODM 2.0, Define-XML 2.1)
# ---------------------------------------------------------------------------

def check_subclass_parent(subclass: Any, ctx: RuleContext) -> Iterator[str]:
    """``SubClass/@ParentClass`` names the enclosing ``Class/@Name`` or a sibling SubClass."""
    parent_class = subclass.__dict__.get("ParentClass")
    klass = ctx.parent
    if parent_class is None or klass is None:
        return
    allowed = {klass.__dict__.get("Name")}
    allowed.update(s.__dict__.get("Name") for s in klass.__dict__.get("SubClass") or ()
                   if s is not subclass)
    if parent_class not in allowed:
        yield (f"SubClass {subclass.__dict__.get('Name')!r} has ParentClass {parent_class!r}, "
               f"which is neither the Class ({klass.__dict__.get('Name')!r}) nor another "
               f"of its SubClasses")


def check_subclass_cycles(klass: Any, ctx: RuleContext) -> Iterator[str]:
    """The ``ParentClass`` links among a Class's SubClasses contain no cycle."""
    parents: Dict[Any, Any] = {}
    for sub in klass.__dict__.get("SubClass") or ():
        name = sub.__dict__.get("Name")
        if name is not None:
            parents.setdefault(name, sub.__dict__.get("ParentClass"))
    reported: set = set()
    for start in parents:
        chain: List[Any] = []
        node = start
        while node in parents and node not in chain:
            chain.append(node)
            node = parents[node]
        if node in chain:
            cycle = chain[chain.index(node):]
            key = frozenset(cycle)
            if key not in reported:
                reported.add(key)
                yield ("SubClass ParentClass links form a cycle: "
                       + " -> ".join(repr(n) for n in cycle + [node]))


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def _metadata_sources(metadata: Any) -> Tuple[Any, ...]:
    """The ``metadata=`` argument as a tuple of elements."""
    if metadata is None:
        return ()
    sources = (metadata,) if isinstance(metadata, OE.ODMElement) else metadata
    if not isinstance(sources, (list, tuple)) or not all(
            isinstance(m, OE.ODMElement) for m in sources):
        raise OdmlibTypeError(
            f"metadata must be an ODM, Study or MetaDataVersion element, or a list of them; "
            f"got {type(metadata).__name__}")
    return tuple(sources)


def _id_set(ids: Optional[Iterable[str]], known: Dict[str, Rule], arg: str) -> Optional[set]:
    if ids is None:
        return None
    wanted = {ids} if isinstance(ids, str) else set(ids)
    unknown = sorted(wanted - set(known))
    if unknown:
        raise OdmlibTypeError(
            f"Unknown business rule ID(s) in {arg}: {', '.join(unknown)}",
            hint=f"Known IDs: {', '.join(sorted(known))}")
    return wanted


def _path_label(elem: Any, position: Optional[int]) -> str:
    """``Name(Key=value)`` for a path segment, read from ``__dict__`` only."""
    name = type(elem).__name__
    attrs = elem.__dict__
    keys = [f"{k}={attrs[k]}" for k in _KEY_ATTRS if attrs.get(k) is not None][:1]
    keys += [f"{k}={attrs[k]}" for k in _REPEAT_KEYS if attrs.get(k) is not None]
    if keys:
        return f"{name}({', '.join(keys)})"
    return f"{name}[{position}]" if position else name


def _index_metadata(source: Any) -> Dict[Tuple[Optional[str], str], Dict[str, Any]]:
    """``{(StudyOID, MDV OID): {OID: definition}}`` for the metadata in *source*."""
    out: Dict[Tuple[Optional[str], str], Dict[str, Any]] = {}
    kind = type(source).__name__
    if kind == "MetaDataVersion":
        pairs = [(None, source)]
    elif kind == "Study":
        pairs = [(source.__dict__.get("OID"), mdv)
                 for mdv in _as_list(source.__dict__.get("MetaDataVersion"))]
    elif kind == "ODM":
        # _as_list: Define-XML's ODM holds a single Study, not a list
        pairs = [(study.__dict__.get("OID"), mdv)
                 for study in _as_list(source.__dict__.get("Study"))
                 for mdv in _as_list(study.__dict__.get("MetaDataVersion"))]
    else:
        pairs = []
    for study_oid, mdv in pairs:
        mdv_oid = mdv.__dict__.get("OID")
        if mdv_oid is not None:
            out[(study_oid, mdv_oid)] = _definitions(mdv)
    return out


def _as_list(value: Any) -> List[Any]:
    if value is None:
        return []
    return [value] if isinstance(value, OE.ODMElement) else list(value)


def _definitions(elem: Any, defs: Optional[Dict[str, Any]] = None) -> Dict[str, Any]:
    """Every element below *elem* that has an OID, by OID (the first one wins)."""
    if defs is None:
        defs = {}
    for value in elem.__dict__.values():
        for child in _as_list(value) if isinstance(value, (list, OE.ODMElement)) else ():
            if not isinstance(child, OE.ODMElement):
                continue
            oid = child.__dict__.get("OID")
            if oid is not None:
                defs.setdefault(oid, child)
            _definitions(child, defs)
    return defs
