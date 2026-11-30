"""Define-XML 2.1 business rules odmlib checks: the SubClass hierarchy.

Run them with :func:`odmlib.business_rules.create_rule_checker`::

    checker = create_rule_checker("define_2_1")
    checker.check(define_odm)

This is deliberately small. The published CDISC Define-XML 2.1 conformance rules (225
of them) belong to tools built on odmlib, such as defineutils' ``defineconform``; see
the "Business Rules" section of CLAUDE.md for the boundary. These two check the
content of the model: the ``def:SubClass/@ParentClass`` hierarchy, which the XSD
cannot express because ``def:SubClass`` is an empty element (``define-ns.xsd:336-349``).
The same checks run for ODM 2.0 as ``ODM20-SC01``/``SC02``.

==========  ==========  ========  ====================================================
ID          Element     Severity  Rule
==========  ==========  ========  ====================================================
DEF21-SC01  SubClass    error     ParentClass names the Class or another of its SubClasses
DEF21-SC02  Class       error     the ParentClass links contain no cycle
==========  ==========  ========  ====================================================

.. versionadded:: 0.3.0
"""
from __future__ import annotations

from typing import Tuple

from odmlib.business_rules import ERROR, Rule, check_subclass_cycles, check_subclass_parent

_CITATION = ("Define-XML 2.1 def:SubClass/@ParentClass (\"For a nested or multi-level "
             "SubClass, the ParentClass attribute is used to define the hierarchy\"); "
             "define-ns.xsd:336-349")

RULES: Tuple[Rule, ...] = (
    Rule(
        id="DEF21-SC01", element="SubClass", severity=ERROR,
        summary=("def:SubClass/@ParentClass names the enclosing def:Class/@Name or "
                 "another def:SubClass/@Name of that Class"),
        citation=_CITATION,
        check=check_subclass_parent,
    ),
    Rule(
        id="DEF21-SC02", element="Class", severity=ERROR,
        summary="The def:SubClass hierarchy defined by ParentClass has no cycles",
        citation=_CITATION,
        check=check_subclass_cycles,
    ),
)
