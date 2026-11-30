"""ODM v2.0 business rules: spec rules the ODM v2.0 XSD cannot express.

Run them with :func:`odmlib.business_rules.create_rule_checker`::

    checker = create_rule_checker("odm_2_0")
    checker.check(odm)

Sources: the ODM v2.0 specification (CDISC wiki export 2026-10-16/18) and the bundled
XSD. ``Dnnn``/``Mnn`` IDs refer to the spec-vs-XSD findings in the odm-v2 skill's
``reference/discrepancies.md``; ``ODM20_SPEC_ISSUES.md`` in the odmlib repository says
how odmlib handles each one.

======================  ==========================  ========  =============================
ID                      Element                     Severity  Rule
======================  ==========================  ========  =============================
ODM20-M01               ItemGroupData               error     repeat key iff ItemGroupDef repeats
ODM20-M02               ItemData                    error     no ``Value`` when ``IsNull="Yes"``
ODM20-D001              AbsoluteTimingConstraint    error     one of StudyEventGroupOID/StudyEventOID
ODM20-D105              TransitionTimingConstraint  warning   MethodOID with TimepointTarget
ODM20-D107              TranslatedText              error     ``Type`` and ``div`` agree
ODM20-X01               FormalExpression            error     one of Code/ExternalCodeLib
ODM20-X02               Association                 error     exactly two KeySets
ODM20-SC01              SubClass                    error     ParentClass names Class or a SubClass
ODM20-SC02              Class                       error     no ParentClass cycle
======================  ==========================  ========  =============================

.. versionadded:: 0.3.0
"""
from __future__ import annotations

from typing import Any, Iterator, Tuple, Union

from odmlib.business_rules import (
    ERROR,
    WARNING,
    Rule,
    RuleContext,
    Skip,
    check_subclass_cycles,
    check_subclass_parent,
)

PLAIN_TEXT = "text/plain"
XHTML = "application/xhtml+xml"
TRANSLATED_TEXT_TYPES = (PLAIN_TEXT, XHTML)

_Yield = Iterator[Union[str, Tuple[str, str], Skip]]


def _present(elem: Any, name: str) -> bool:
    """True if attribute or child *name* is set (an empty list counts as absent)."""
    value = elem.__dict__.get(name)
    return value is not None and value != []


def check_repeat_key(igd: Any, ctx: RuleContext) -> _Yield:
    """ODM20-M01: ``ItemGroupRepeatKey`` is present exactly when the ItemGroupDef repeats."""
    study_oid, mdv_oid = ctx.data_context()
    oid = igd.__dict__.get("ItemGroupOID")
    if ctx.metadata(study_oid, mdv_oid) is None:
        yield Skip(f"no metadata for StudyOID={study_oid}, MetaDataVersionOID={mdv_oid}; "
                   "pass metadata= to the checker for a data-only file")
        return
    definition = ctx.definition(study_oid, mdv_oid, oid)
    if definition is None or type(definition).__name__ != "ItemGroupDef":
        yield Skip(f"no ItemGroupDef {oid} in MetaDataVersion {mdv_oid} "
                   "(the OID checker reports the dangling reference)")
        return
    repeating = definition.__dict__.get("Repeating")
    if repeating is None:
        yield Skip(f"ItemGroupDef {oid} has no Repeating attribute")
        return
    has_key = _present(igd, "ItemGroupRepeatKey")
    if repeating == "No" and has_key:
        yield (f"ItemGroupRepeatKey={igd.__dict__['ItemGroupRepeatKey']!r} is set, but "
               f"ItemGroupDef {oid} has Repeating=\"No\"")
    elif repeating != "No" and not has_key and not _present(igd, "ItemGroupDataSeq"):
        # ItemGroupDataSeq and ItemGroupRepeatKey are mutually exclusive (BR 6), so a
        # dataset row numbered by ItemGroupDataSeq needs no repeat key.
        yield (f"ItemGroupRepeatKey is missing: ItemGroupDef {oid} has "
               f"Repeating=\"{repeating}\"")


def check_null_with_value(item: Any, ctx: RuleContext) -> _Yield:
    """ODM20-M02: an ItemData with ``IsNull="Yes"`` has no ``Value``."""
    if item.__dict__.get("IsNull") == "Yes" and _present(item, "Value"):
        yield (f"ItemData {item.__dict__.get('ItemOID')} has IsNull=\"Yes\" and "
               f"{len(item.__dict__['Value'])} Value element(s)")


def check_absolute_timing_target(atc: Any, ctx: RuleContext) -> _Yield:
    """ODM20-D001: exactly one of ``StudyEventGroupOID`` / ``StudyEventOID``."""
    has_group = _present(atc, "StudyEventGroupOID")
    has_event = _present(atc, "StudyEventOID")
    if has_group and has_event:
        yield "has both StudyEventGroupOID and StudyEventOID; give exactly one"
    elif not has_group and not has_event:
        yield "has neither StudyEventGroupOID nor StudyEventOID; give exactly one"


def check_transition_method(ttc: Any, ctx: RuleContext) -> _Yield:
    """ODM20-D105: ``MethodOID`` together with ``TimepointTarget``."""
    if _present(ttc, "MethodOID") and _present(ttc, "TimepointTarget"):
        yield ("has both MethodOID and TimepointTarget. The spec allows one or the other, "
               "but the XSD requires TimepointTarget, so MethodOID cannot be used "
               "without breaking the spec rule")


def check_translated_text_type(tt: Any, ctx: RuleContext) -> _Yield:
    """ODM20-D107: ``Type`` is a spec value, and agrees with the ``div`` markup."""
    text_type = tt.__dict__.get("Type")
    if text_type is None:
        return                       # required by the XSD; the load reports it
    has_div = _present(tt, "div")
    if text_type not in TRANSLATED_TEXT_TYPES:
        yield (ERROR, f"Type={text_type!r} is not one of "
                      f"{', '.join(repr(t) for t in TRANSLATED_TEXT_TYPES)}")
    if has_div and text_type != XHTML:
        yield (ERROR, f"holds xhtml:div markup but Type={text_type!r}; "
                      f"markup requires Type=\"{XHTML}\"")
    elif text_type == XHTML and not has_div:
        yield (WARNING, f"Type=\"{XHTML}\" but the text has no xhtml:div markup")


def check_formal_expression_choice(fe: Any, ctx: RuleContext) -> _Yield:
    """ODM20-X01: exactly one of ``Code`` / ``ExternalCodeLib`` (the XSD's ``xs:choice``)."""
    has_code = _present(fe, "Code")
    has_lib = _present(fe, "ExternalCodeLib")
    if has_code and has_lib:
        yield "has both Code and ExternalCodeLib; the XSD allows exactly one"
    elif not has_code and not has_lib:
        yield "has neither Code nor ExternalCodeLib; the XSD requires exactly one"


def check_association_keysets(assoc: Any, ctx: RuleContext) -> _Yield:
    """ODM20-X02: an Association has exactly two KeySets."""
    count = len(assoc.__dict__.get("KeySet") or ())
    if count != 2:
        yield f"has {count} KeySet element(s); the XSD requires exactly two (start and end)"


RULES: Tuple[Rule, ...] = (
    Rule(
        id="ODM20-M01", element="ItemGroupData", severity=ERROR,
        summary=("ItemGroupRepeatKey is required when the ItemGroupDef's Repeating is not "
                 "No (unless ItemGroupDataSeq numbers the row), and absent when it is No"),
        citation=("ODM v2.0 ItemGroupData/@ItemGroupRepeatKey (Usage; BR 3, BR 6); the spec "
                  "still says \"Yes\", a 1.3.2 value (discrepancies.md M01)"),
        check=check_repeat_key,
    ),
    Rule(
        id="ODM20-M02", element="ItemData", severity=ERROR,
        summary="An ItemData with IsNull=\"Yes\" has no Value child",
        citation="ODM v2.0 ItemData/@IsNull (Usage); discrepancies.md M02",
        check=check_null_with_value,
    ),
    Rule(
        id="ODM20-D001", element="AbsoluteTimingConstraint", severity=ERROR,
        summary="Exactly one of StudyEventGroupOID and StudyEventOID is given",
        citation=("ODM v2.0 AbsoluteTimingConstraint, Attributes "
                  "(StudyEventGroupOID|StudyEventOID); discrepancies.md D001"),
        check=check_absolute_timing_target,
    ),
    Rule(
        id="ODM20-D105", element="TransitionTimingConstraint", severity=WARNING,
        summary=("MethodOID is used; the spec forbids it together with TimepointTarget, "
                 "which the XSD requires"),
        citation=("ODM v2.0 TransitionTimingConstraint/@MethodOID BR 4 and "
                  "@TimepointTarget BR 7; discrepancies.md D105"),
        check=check_transition_method,
    ),
    Rule(
        id="ODM20-D107", element="TranslatedText", severity=ERROR,
        summary=("Type is text/plain or application/xhtml+xml, and xhtml:div markup "
                 "requires application/xhtml+xml (a warning when that Type has no markup)"),
        citation="ODM v2.0 TranslatedText/@Type; discrepancies.md D107",
        check=check_translated_text_type,
    ),
    Rule(
        id="ODM20-X01", element="FormalExpression", severity=ERROR,
        summary="Exactly one of Code and ExternalCodeLib is given",
        citation="ODM-study.xsd:829-834 (xs:choice in ODMcomplexTypeDefinition-FormalExpression)",
        check=check_formal_expression_choice,
    ),
    Rule(
        id="ODM20-X02", element="Association", severity=ERROR,
        summary="An Association has exactly two KeySets",
        citation="ODM-foundation.xsd:595-604 (ODMcomplexTypeDefinition-Association)",
        check=check_association_keysets,
    ),
    Rule(
        id="ODM20-SC01", element="SubClass", severity=ERROR,
        summary=("SubClass/@ParentClass names the enclosing Class/@Name or another "
                 "SubClass/@Name of that Class"),
        citation="ODM v2.0 SubClass/@ParentClass (\"used to define the hierarchy\")",
        check=check_subclass_parent,
    ),
    Rule(
        id="ODM20-SC02", element="Class", severity=ERROR,
        summary="The SubClass hierarchy defined by ParentClass has no cycles",
        citation="ODM v2.0 SubClass/@ParentClass (\"used to define the hierarchy\")",
        check=check_subclass_cycles,
    ),
)
