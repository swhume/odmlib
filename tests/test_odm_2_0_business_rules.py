"""The opt-in business-rule checker and the ODM v2.0 rule set (0.3.0 plan, P5).

``odmlib.business_rules`` is the engine; ``odmlib.odm_2_0.rules.business_rules`` holds
the ODM v2.0 rules: spec rules the XSD cannot express, and two XSD constraints odmlib's
descriptors cannot represent. This module checks:

* one passing and one failing case per rule;
* the engine: fail-fast and collect modes, ``select``/``ignore``, ``metadata=``,
  ``warnings_as_errors``, and that a check never changes the tree it reads;
* that ``validate()`` and loading behave exactly as before without a rule checker;
* the vendored ODM v2.0 documents. Two upstream examples omit repeat keys on Static
  item groups; they are pinned in ``KNOWN_RULE_FINDINGS`` and compared for equality,
  as ``test_vendored_fixtures.py`` does for OID findings.
"""
import collections
import os
import warnings
from unittest import TestCase

import odmlib
import odmlib.loader as LD
import odmlib.ns_registry as NS
import odmlib.odm_2_0.model as ODM2
import odmlib.odm_loader as OL
from odmlib.business_rules import (
    BusinessRuleChecker, Finding, Rule, Skip, create_rule_checker)
from odmlib.exceptions import (
    OdmlibBusinessRuleError, OdmlibBusinessRuleWarning, OdmlibErrorLimitError,
    OdmlibTypeError, OdmlibValidationError, OdmlibWarning)
from odmlib.odm_2_0.rules.business_rules import RULES

try:
    from .test_odm_2_0_clinical_data import full_document
    from .test_vendored_fixtures import FIXTURE_DIR, FIXTURES, _xml_path
except ImportError:                     # run from inside tests/
    from test_odm_2_0_clinical_data import full_document
    from test_vendored_fixtures import FIXTURE_DIR, FIXTURES, _xml_path

ODM20 = "http://www.cdisc.org/ns/odm/v2.0"
XHTML_DIV = '<div xmlns="http://www.w3.org/1999/xhtml"><p>Weight</p></div>'

#: Rule findings in the vendored documents, as ``{file: {rule ID: count}}``. Both are
#: upstream content: ItemGroupData of a ``Repeating="Static"`` ItemGroupDef with no
#: ItemGroupRepeatKey. The spec's own Static example and Demographics_RACE give one.
KNOWN_RULE_FINDINGS = {
    "github/Columbia_Suicidal_Scale/Columbia-Suicide_Severity_Scale_ODMv2.xml": {
        "ODM20-M01": 3,
    },
    "github/Matrix_CRF_From_TAUG_Dyslipidemia_1_0/Hypercholesterolemia_CV_Risk_factors_FH_CRF_alternative_ValueLists.xml": {
        "ODM20-M01": 24,
    },
}


# ---------------------------------------------------------------------------
# Builders
# ---------------------------------------------------------------------------

def _tt(text="Weight", type_="text/plain", **attrs):
    return ODM2.TranslatedText(_content=text, Type=type_, lang="en", **attrs)


def _study(*item_group_defs, protocol=None):
    mdv = ODM2.MetaDataVersion(OID="MDV.1", Name="Metadata")
    if protocol is not None:
        mdv.Protocol = protocol                 # before ItemGroupDef: model order
    mdv.ItemGroupDef = list(item_group_defs)
    return ODM2.Study(OID="ST.1", StudyName="Study", ProtocolName="P-1", MetaDataVersion=[mdv])


def _igd(oid, repeating):
    return ODM2.ItemGroupDef(OID=oid, Name=oid, Repeating=repeating, Type="Section")


def _metadata(protocol=None):
    return _study(_igd("IG.ONCE", "No"), _igd("IG.REP", "Simple"), _igd("IG.STATIC", "Static"),
                  protocol=protocol)


def _data(*groups, study_oid="ST.1", mdv_oid="MDV.1"):
    event = ODM2.StudyEventData(StudyEventOID="SE.1")
    event.ItemGroupData = list(groups)
    subject = ODM2.SubjectData(SubjectKey="001", StudyEventData=[event])
    return ODM2.ClinicalData(StudyOID=study_oid, MetaDataVersionOID=mdv_oid,
                             SubjectData=[subject])


def _odm(*, study=None, clinical=None):
    odm = ODM2.ODM(FileType="Snapshot", FileOID="ODM.P5", ODMVersion="2.0",
                   CreationDateTime="2026-11-30T12:00:00")
    if study is not None:
        odm.Study = [study]
    if clinical is not None:
        odm.ClinicalData = [clinical]
    return odm


def _group(oid, key=None, **attrs):
    if key is not None:
        attrs["ItemGroupRepeatKey"] = key
    return ODM2.ItemGroupData(ItemGroupOID=oid, **attrs)


def _class(name, *subclasses):
    return ODM2.Class(Name=name, SubClass=[ODM2.SubClass(Name=n, **({"ParentClass": p} if p else {}))
                                           for n, p in subclasses])


def _ids(checker):
    return [f.rule_id for f in checker.findings]


def _check(element, **kwargs):
    checker = create_rule_checker("odm_2_0", **kwargs)
    checker.check(element)
    return checker


def _snapshot(element):
    """Every element's ``__dict__`` keys, depth first: shows an auto-created child."""
    out, stack = [], [element]
    while stack:
        elem = stack.pop()
        out.append((type(elem).__name__, tuple(elem.__dict__)))
        for value in elem.__dict__.values():
            if isinstance(value, ODM2.OE.ODMElement):
                stack.append(value)
            elif isinstance(value, list):
                stack.extend(v for v in value if isinstance(v, ODM2.OE.ODMElement))
    return out


def _load_fixture(fixture):
    loader = LD.ODMLoader(OL.XMLODMLoader(model_package="odm_2_0"))
    root = loader.open_odm_document(os.path.join(FIXTURE_DIR, _xml_path(fixture)))
    return loader.create_odmlib(root, fixture["root"])


class _ODM20(TestCase):

    def setUp(self):
        NS.NamespaceRegistry(prefix="odm", uri=ODM20, is_default=True, is_reset=True)


# ---------------------------------------------------------------------------
# One passing and one failing case per rule
# ---------------------------------------------------------------------------

class TestM01RepeatKey(_ODM20):

    def test_keys_match_repeating(self):
        clinical = _data(_group("IG.ONCE"), _group("IG.REP", "1"), _group("IG.STATIC", "2"))
        checker = _check(_odm(study=_metadata(), clinical=clinical))
        self.assertEqual(checker.findings, [])
        self.assertEqual(checker.skipped, [])

    def test_missing_key_on_repeating_group(self):
        checker = _check(_odm(study=_metadata(), clinical=_data(_group("IG.STATIC"))))
        self.assertEqual(_ids(checker), ["ODM20-M01"])
        self.assertIn('Repeating="Static"', checker.findings[0].message)

    def test_key_on_non_repeating_group(self):
        checker = _check(_odm(study=_metadata(), clinical=_data(_group("IG.ONCE", "1"))))
        self.assertEqual(_ids(checker), ["ODM20-M01"])
        self.assertIn('Repeating="No"', checker.findings[0].message)

    def test_item_group_data_seq_stands_in_for_the_key(self):
        """BR 6: ItemGroupDataSeq and ItemGroupRepeatKey are mutually exclusive."""
        clinical = ODM2.ClinicalData(StudyOID="ST.1", MetaDataVersionOID="MDV.1")
        clinical.ItemGroupData = [_group("IG.REP", ItemGroupDataSeq=1)]
        self.assertEqual(_check(_odm(study=_metadata(), clinical=clinical)).findings, [])

    def test_nested_groups_are_checked(self):
        outer = _group("IG.ONCE")
        outer.ItemGroupData.append(_group("IG.REP"))
        checker = _check(_odm(study=_metadata(), clinical=_data(outer)))
        self.assertEqual(_ids(checker), ["ODM20-M01"])
        self.assertTrue(checker.findings[0].element_path.endswith(
            "ItemGroupData(ItemGroupOID=IG.ONCE) > ItemGroupData(ItemGroupOID=IG.REP)"))

    def test_skipped_without_metadata(self):
        checker = _check(_odm(clinical=_data(_group("IG.STATIC"), _group("IG.ONCE", "1"))))
        self.assertEqual(checker.findings, [])
        self.assertEqual([s.rule_id for s in checker.skipped], ["ODM20-M01", "ODM20-M01"])
        self.assertIn("metadata=", checker.skipped[0].reason)
        self.assertTrue(checker.check(_odm(clinical=_data(_group("IG.STATIC")))))

    def test_m01_uses_metadata_kwarg_when_doc_has_none(self):
        data_only = _odm(clinical=_data(_group("IG.STATIC")))
        for metadata in (_metadata(), _metadata().MetaDataVersion[0],
                         _odm(study=_metadata()), [_metadata()]):
            with self.subTest(metadata=type(metadata).__name__):
                checker = _check(data_only, metadata=metadata)
                self.assertEqual(_ids(checker), ["ODM20-M01"])
                self.assertEqual(checker.skipped, [])

    def test_metadata_kwarg_must_be_elements(self):
        for bad in ("MDV.1", 42, ["MDV.1"]):
            with self.subTest(bad=bad):
                with self.assertRaises(OdmlibTypeError):
                    create_rule_checker("odm_2_0", metadata=bad)

    def test_documents_own_metadata_wins_over_kwarg(self):
        document = _odm(study=_metadata(), clinical=_data(_group("IG.STATIC", "1")))
        other = _study(_igd("IG.STATIC", "No"))
        self.assertEqual(_check(document, metadata=other).findings, [])

    def test_metadata_is_matched_by_study_and_version(self):
        clinical = _data(_group("IG.STATIC"), mdv_oid="MDV.OTHER")
        checker = _check(_odm(study=_metadata(), clinical=clinical))
        self.assertEqual(checker.findings, [])
        self.assertEqual(len(checker.skipped), 1)

    def test_dangling_item_group_oid_is_skipped_not_reported(self):
        checker = _check(_odm(study=_metadata(), clinical=_data(_group("IG.NONE"))))
        self.assertEqual(checker.findings, [])
        self.assertIn("dangling", checker.skipped[0].reason)

    def test_reference_data_is_checked(self):
        reference = ODM2.ReferenceData(StudyOID="ST.1", MetaDataVersionOID="MDV.1")
        reference.ItemGroupData = [_group("IG.REP")]
        odm = _odm(study=_metadata())
        odm.ReferenceData = [reference]
        self.assertEqual(_ids(_check(odm)), ["ODM20-M01"])


class TestM02NullWithValue(_ODM20):

    def test_null_or_value(self):
        group = _group("IG.ONCE")
        group.ItemData = [ODM2.ItemData(ItemOID="IT.A", IsNull="Yes"),
                          ODM2.ItemData(ItemOID="IT.B", Value=[ODM2.Value(_content="1")])]
        self.assertEqual(_check(group).findings, [])

    def test_null_with_value(self):
        item = ODM2.ItemData(ItemOID="IT.A", IsNull="Yes", Value=[ODM2.Value(_content="1")])
        checker = _check(item)
        self.assertEqual(_ids(checker), ["ODM20-M02"])
        self.assertEqual(checker.findings[0].severity, "error")


class TestD001AbsoluteTiming(_ODM20):

    def _atc(self, **refs):
        return ODM2.AbsoluteTimingConstraint(OID="ATC.1", Name="T", TimepointTarget="2026-01-01T09",
                                             **refs)

    def test_exactly_one_target(self):
        for refs in ({"StudyEventOID": "SE.1"}, {"StudyEventGroupOID": "SEG.1"}):
            with self.subTest(refs=refs):
                self.assertEqual(_check(self._atc(**refs)).findings, [])

    def test_both_or_neither(self):
        for refs, word in (({"StudyEventOID": "SE.1", "StudyEventGroupOID": "SEG.1"}, "both"),
                           ({}, "neither")):
            with self.subTest(refs=refs):
                checker = _check(self._atc(**refs))
                self.assertEqual(_ids(checker), ["ODM20-D001"])
                self.assertIn(word, checker.findings[0].message)


class TestD105TransitionMethod(_ODM20):

    def _ttc(self, **attrs):
        return ODM2.TransitionTimingConstraint(OID="TTC.1", Name="T", TransitionOID="TR.1",
                                               TimepointTarget="P1D", **attrs)

    def test_timepoint_target_alone(self):
        self.assertEqual(_check(self._ttc()).findings, [])

    def test_method_is_a_warning(self):
        checker = _check(self._ttc(MethodOID="MT.1"))
        self.assertEqual(_ids(checker), ["ODM20-D105"])
        self.assertEqual(checker.findings[0].severity, "warning")
        self.assertEqual(checker.errors, [])
        self.assertTrue(checker.check(self._ttc(MethodOID="MT.1")))


class TestD107TranslatedTextType(_ODM20):

    def test_valid_types(self):
        for tt in (_tt(), _tt(None, "application/xhtml+xml", div=XHTML_DIV)):
            with self.subTest(type=tt.Type):
                self.assertEqual(_check(tt).findings, [])

    def test_unknown_type_is_an_error(self):
        checker = _check(_tt(type_="text/html"))
        self.assertEqual([(f.rule_id, f.severity) for f in checker.findings],
                         [("ODM20-D107", "error")])

    def test_markup_needs_the_xhtml_type(self):
        checker = _check(_tt(None, div=XHTML_DIV))
        self.assertEqual([(f.rule_id, f.severity) for f in checker.findings],
                         [("ODM20-D107", "error")])
        self.assertIn("markup", checker.findings[0].message)

    def test_xhtml_type_without_markup_is_a_warning(self):
        checker = _check(_tt(type_="application/xhtml+xml"))
        self.assertEqual([(f.rule_id, f.severity) for f in checker.findings],
                         [("ODM20-D107", "warning")])


class TestX01FormalExpression(_ODM20):

    def test_code_or_library(self):
        for fe in (ODM2.FormalExpression(Context="Python", Code=ODM2.Code(_content="x > 1")),
                   ODM2.FormalExpression(ExternalCodeLib=ODM2.ExternalCodeLib(Library="lib"))):
            with self.subTest(fe=list(fe.__dict__)):
                self.assertEqual(_check(fe).findings, [])

    def test_both_or_neither(self):
        both = ODM2.FormalExpression(Code=ODM2.Code(_content="x"),
                                     ExternalCodeLib=ODM2.ExternalCodeLib(Library="lib"))
        for fe in (both, ODM2.FormalExpression(Context="Python")):
            with self.subTest(fe=list(fe.__dict__)):
                self.assertEqual(_ids(_check(fe)), ["ODM20-X01"])


class TestX02AssociationKeySets(_ODM20):

    def _association(self, count):
        return ODM2.Association(
            StudyOID="ST.1", MetaDataVersionOID="MDV.1",
            KeySet=[ODM2.KeySet(StudyOID="ST.1", SubjectKey=str(i)) for i in range(count)],
            Annotation=ODM2.Annotation(SeqNum=1))

    def test_two_keysets(self):
        self.assertEqual(_check(self._association(2)).findings, [])

    def test_one_or_three_keysets(self):
        for count in (1, 3):
            with self.subTest(count=count):
                checker = _check(self._association(count))
                self.assertEqual(_ids(checker), ["ODM20-X02"])
                self.assertIn(f"has {count} KeySet", checker.findings[0].message)


class TestSubClassHierarchy(_ODM20):

    def test_consistent_three_level_hierarchy(self):
        klass = _class("BASIC DATA STRUCTURE", ("TIME-TO-EVENT", None),
                       ("MEDICAL DEVICE TIME-TO-EVENT", "TIME-TO-EVENT"),
                       ("ADVERSE EVENT", "BASIC DATA STRUCTURE"))
        self.assertEqual(_check(klass).findings, [])

    def test_sc01_parent_class_not_in_the_class(self):
        klass = _class("BASIC DATA STRUCTURE", ("TIME-TO-EVENT", "FINDINGS"))
        checker = _check(klass)
        self.assertEqual(_ids(checker), ["ODM20-SC01"])
        self.assertIn("'FINDINGS'", checker.findings[0].message)
        self.assertTrue(checker.findings[0].element_path.endswith("SubClass(Name=TIME-TO-EVENT)"))

    def test_sc02_cycle(self):
        klass = _class("BASIC DATA STRUCTURE", ("TIME-TO-EVENT", "ADVERSE EVENT"),
                       ("ADVERSE EVENT", "TIME-TO-EVENT"))
        checker = _check(klass)
        self.assertEqual(_ids(checker), ["ODM20-SC02"])
        self.assertIn("cycle", checker.findings[0].message)

    def test_self_parent_breaks_both_rules(self):
        checker = _check(_class("BASIC DATA STRUCTURE", ("TIME-TO-EVENT", "TIME-TO-EVENT")))
        self.assertEqual(sorted(_ids(checker)), ["ODM20-SC01", "ODM20-SC02"])


# ---------------------------------------------------------------------------
# The engine
# ---------------------------------------------------------------------------

def _broken_document():
    """Two rule errors (M01, M02) and one warning (D105), all XSD-valid."""
    group = _group("IG.STATIC")
    group.ItemData = [ODM2.ItemData(ItemOID="IT.A", IsNull="Yes",
                                    Value=[ODM2.Value(_content="1")])]
    timing = ODM2.StudyTiming(OID="STT.1", Name="Timing", TransitionTimingConstraint=[
        ODM2.TransitionTimingConstraint(OID="TTC.1", Name="T", TransitionOID="TR.1",
                                        MethodOID="MT.1", TimepointTarget="P1D")])
    protocol = ODM2.Protocol(StudyTimings=ODM2.StudyTimings(StudyTiming=[timing]))
    return _odm(study=_metadata(protocol), clinical=_data(group))


class TestEngine(_ODM20):

    def test_fail_fast_error_carries_rule_id_and_citation(self):
        with warnings.catch_warnings():
            warnings.simplefilter("ignore", OdmlibBusinessRuleWarning)
            with self.assertRaises(OdmlibBusinessRuleError) as raised:
                _broken_document().verify_business_rules(create_rule_checker("odm_2_0"))
        error = raised.exception
        self.assertIsInstance(error, OdmlibValidationError)
        self.assertEqual(error.rule_id, "ODM20-M01")      # first in document order
        self.assertEqual(error.severity, "error")
        self.assertEqual(error.element_type, "ItemGroupData")
        self.assertIn("M01", error.citation)
        self.assertIn("ItemGroupData(ItemGroupOID=IG.STATIC)", error.element_path)
        text = str(error)
        self.assertTrue(text.startswith("ODM20-M01: "))
        self.assertIn("  Context: ODM > ClinicalData", text)
        self.assertIn(f"  Source: {error.citation}", text)

    def test_fail_fast_warns_for_warnings_before_the_first_error(self):
        with self.assertWarns(OdmlibBusinessRuleWarning) as warned:
            with self.assertRaises(OdmlibBusinessRuleError):
                _broken_document().verify_business_rules(create_rule_checker("odm_2_0"))
        self.assertEqual(warned.warning.rule_id, "ODM20-D105")
        self.assertIsInstance(warned.warning, OdmlibWarning)

    def test_verify_business_rules_returns_true_when_clean(self):
        self.assertIs(full_document().verify_business_rules(create_rule_checker("odm_2_0")), True)

    def test_check_collects_everything_without_raising_or_warning(self):
        checker = create_rule_checker("odm_2_0")
        with warnings.catch_warnings():
            warnings.simplefilter("error")
            self.assertFalse(checker.check(_broken_document()))
        self.assertEqual(sorted(_ids(checker)), ["ODM20-D105", "ODM20-M01", "ODM20-M02"])
        self.assertEqual(sorted(f.rule_id for f in checker.errors), ["ODM20-M01", "ODM20-M02"])
        self.assertEqual([f.rule_id for f in checker.warnings], ["ODM20-D105"])
        self.assertTrue(all(isinstance(f, Finding) for f in checker.findings))
        self.assertIn("ODM20-M02 (error): ", str(checker.errors[-1]))

    def test_collect_mode_reports_all(self):
        checker = create_rule_checker("odm_2_0")
        with self.assertWarns(OdmlibBusinessRuleWarning):
            errors = _broken_document().validate(collect_errors=True, rule_checker=checker)
        self.assertEqual(sorted(e.rule_id for e in errors), ["ODM20-M01", "ODM20-M02"])
        self.assertTrue(all(isinstance(e, OdmlibBusinessRuleError) for e in errors))

    def test_collect_mode_respects_max_errors(self):
        with warnings.catch_warnings():
            warnings.simplefilter("ignore", OdmlibBusinessRuleWarning)
            errors = _broken_document().validate(
                collect_errors=True, rule_checker=create_rule_checker("odm_2_0"), max_errors=1)
        self.assertEqual(len(errors), 2)
        self.assertIsInstance(errors[0], OdmlibBusinessRuleError)
        self.assertIsInstance(errors[1], OdmlibErrorLimitError)

    def test_fail_fast_validate_runs_the_rules_last(self):
        with warnings.catch_warnings():
            warnings.simplefilter("ignore", OdmlibBusinessRuleWarning)
            with self.assertRaises(OdmlibBusinessRuleError):
                _broken_document().validate(rule_checker=create_rule_checker("odm_2_0"))

    def test_validate_unchanged_without_rule_checker(self):
        with warnings.catch_warnings():
            warnings.simplefilter("error")
            self.assertIs(_broken_document().validate(), True)
            self.assertEqual(_broken_document().validate(collect_errors=True), [])
            errors = _broken_document().validate(
                collect_errors=True, oid_checker=odmlib.create_oid_checker("odm_2_0"))
        self.assertTrue(errors)                 # dangling SE.1, TR.1, ...: OID errors only
        self.assertFalse([e for e in errors if isinstance(e, OdmlibBusinessRuleError)])

    def test_strict_load_unaffected_by_rules(self):
        xml = _broken_document().to_xml_string()
        loader = LD.ODMLoader(OL.XMLODMLoader(model_package="odm_2_0"))
        with warnings.catch_warnings():
            warnings.simplefilter("error")
            loaded = loader.create_odmlib(loader.load_odm_string(xml), "ODM")
        self.assertEqual(loaded.to_xml_string(), xml)
        self.assertEqual(sorted(_ids(_check(loaded))), ["ODM20-D105", "ODM20-M01", "ODM20-M02"])

    def test_select_ignore(self):
        document = _broken_document()
        self.assertEqual(_ids(_check(document, select=["ODM20-M02"])), ["ODM20-M02"])
        self.assertEqual(_ids(_check(document, select="ODM20-M02")), ["ODM20-M02"])
        self.assertEqual(sorted(_ids(_check(document, ignore=["ODM20-M01", "ODM20-D105"]))),
                         ["ODM20-M02"])
        self.assertEqual(_ids(_check(document, select=["ODM20-M01", "ODM20-M02"],
                                     ignore=["ODM20-M01"])), ["ODM20-M02"])
        self.assertEqual([r.id for r in create_rule_checker("odm_2_0", select=[]).rules], [])
        for kwargs in ({"select": ["ODM20-M99"]}, {"ignore": ["M01"]}):
            with self.subTest(kwargs=kwargs):
                with self.assertRaises(OdmlibTypeError) as raised:
                    create_rule_checker("odm_2_0", **kwargs)
                self.assertIn("Known IDs: ", str(raised.exception))

    def test_warnings_as_errors(self):
        checker = create_rule_checker("odm_2_0", select=["ODM20-D105"], warnings_as_errors=True)
        self.assertFalse(checker.check(_broken_document()))
        self.assertEqual([f.severity for f in checker.errors], ["warning"])
        with self.assertRaises(OdmlibBusinessRuleError) as raised:
            _broken_document().verify_business_rules(checker)
        self.assertEqual((raised.exception.rule_id, raised.exception.severity),
                         ("ODM20-D105", "warning"))

    def test_checker_does_not_mutate_tree(self):
        document = _broken_document()
        document.ClinicalData[0].SubjectData[0].StudyEventData[0].ItemGroupData.append(
            _group("IG.REP", "1"))          # no ItemData, no nested groups
        before_xml, before = document.to_xml_string(), _snapshot(document)
        with warnings.catch_warnings():
            warnings.simplefilter("ignore", OdmlibBusinessRuleWarning)
            _check(document)
            document.validate(collect_errors=True, rule_checker=create_rule_checker("odm_2_0"))
        self.assertEqual(_snapshot(document), before)
        self.assertEqual(document.to_xml_string(), before_xml)

    def test_checker_is_reusable(self):
        checker = create_rule_checker("odm_2_0")
        checker.check(_broken_document())
        first = list(checker.findings)
        self.assertTrue(checker.check(full_document()))
        self.assertEqual((checker.findings, checker.skipped), ([], []))
        checker.check(_broken_document())
        self.assertEqual(checker.findings, first)

    def test_rule_ids_unique_and_cited(self):
        ids = [rule.id for rule in RULES]
        self.assertEqual(len(ids), len(set(ids)))
        self.assertEqual(ids, ["ODM20-M01", "ODM20-M02", "ODM20-D001", "ODM20-D105",
                               "ODM20-D107", "ODM20-X01", "ODM20-X02", "ODM20-SC01",
                               "ODM20-SC02"])
        for rule in RULES:
            with self.subTest(rule=rule.id):
                self.assertTrue(rule.citation.strip())
                self.assertTrue(rule.summary.strip())
                self.assertIn(rule.severity, ("error", "warning"))
                self.assertTrue(hasattr(ODM2, rule.element), rule.element)
                self.assertTrue(callable(rule.check))

    def test_rule_definitions_are_validated(self):
        def check(elem, ctx):
            return ()

        with self.assertRaises(OdmlibTypeError):
            Rule("X-1", "ItemData", "fatal", "summary", "citation", check)
        with self.assertRaises(OdmlibTypeError):
            Rule("X-1", "ItemData", "error", "summary", "", check)
        rule = Rule("X-1", "ItemData", "error", "summary", "citation", check)
        with self.assertRaises(OdmlibTypeError):
            BusinessRuleChecker([rule, rule])

    def test_custom_rule_set(self):
        def odd_keys(subject, ctx):
            if ctx.nearest("ClinicalData") is None:
                yield Skip("not in ClinicalData")
            elif subject.__dict__["SubjectKey"].endswith("1"):
                yield ("warning", f"odd key {subject.__dict__['SubjectKey']}")
        rule = Rule("SPONSOR-1", "SubjectData", "error", "Keys are even", "SOP 7", odd_keys)
        checker = BusinessRuleChecker([rule])
        self.assertTrue(checker.check(_broken_document()))
        self.assertEqual([(f.rule_id, f.severity) for f in checker.findings],
                         [("SPONSOR-1", "warning")])
        checker.check(ODM2.SubjectData(SubjectKey="002"))
        self.assertEqual(([s.reason for s in checker.skipped]), ["not in ClinicalData"])

    def test_create_rule_checker_needs_a_rule_set(self):
        self.assertEqual(len(create_rule_checker("odm_2_0").rules), len(RULES))
        with self.assertRaises(OdmlibTypeError) as raised:
            create_rule_checker("odm_1_3_2")
        self.assertIn("odm_2_0", str(raised.exception))

    def test_exported_from_the_package(self):
        for name in ("BusinessRuleChecker", "create_rule_checker", "OdmlibBusinessRuleError",
                     "OdmlibBusinessRuleWarning"):
            with self.subTest(name=name):
                self.assertIn(name, odmlib.__all__)
                self.assertTrue(hasattr(odmlib, name))


# ---------------------------------------------------------------------------
# Real documents
# ---------------------------------------------------------------------------

class TestDocuments(_ODM20):

    def test_hand_built_p4_document_has_no_findings(self):
        checker = _check(full_document())
        self.assertEqual((checker.findings, checker.skipped), ([], []))

    def test_vendored_goldens_have_no_errors(self):
        """Every vendored document passes, apart from the pinned upstream findings."""
        found = {}
        for fixture in FIXTURES:
            checker = _check(_load_fixture(fixture))
            counts = collections.Counter(f.rule_id for f in checker.findings)
            if counts:
                found[_xml_path(fixture)] = dict(counts)
        unexpected = {k: v for k, v in found.items() if KNOWN_RULE_FINDINGS.get(k) != v}
        stale = {k: v for k, v in KNOWN_RULE_FINDINGS.items() if k not in found}
        self.assertEqual((unexpected, stale), ({}, {}))

    def test_data_only_fixtures_record_their_skips(self):
        """The ClinicalData templates carry no metadata, so M01 is skipped, not passed."""
        fixture = next(f for f in FIXTURES if f["id"] == "clinical-data-snapshot")
        checker = _check(_load_fixture(fixture))
        self.assertEqual(checker.findings, [])
        self.assertEqual([s.rule_id for s in checker.skipped], ["ODM20-M01"])
