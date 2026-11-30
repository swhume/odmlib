"""The SubClass hierarchy, lossless and checkable (0.3.0 plan, P6.1; decision D1).

Define-XML 2.1 and ODM 2.0 model a dataset's class hierarchy flat: ``SubClass`` is an
empty element, and ``SubClass/@ParentClass`` names the parent of a nested SubClass. The
model stays flat, as the XSD is. This module checks:

* the Define-XML 2.1 value sets for ``Class.Name``, ``SubClass.Name`` and
  ``SubClass.ParentClass``: the XSD's CT terms, in the open form;
* ``Class.subclass_tree()`` and ``SubClass.parent_chain()`` on both models;
* the business rules DEF21-SC01/SC02 (ODM20-SC01/SC02 are in
  ``test_odm_2_0_business_rules.py``);
* 2-level and 3-level hierarchies through XML, JSON and DefineFlattener/DefineBuilder
  round trips, every output XSD-valid.
"""
import os
import re
import tempfile
from unittest import TestCase

import odmlib.define_2_1.model as DEF
import odmlib.define_loader as DL
import odmlib.loader as LD
import odmlib.ns_registry as NS
import odmlib.odm_2_0.model as ODM2
import odmlib.odm_loader as OL
from odmlib.business_rules import create_rule_checker
from odmlib.dataset_json_1_1 import DefineBuilder, DefineFlattener
from odmlib.exceptions import OdmlibValidationError
from odmlib.odm_parser import ODMSchemaValidator
from odmlib import mode
from odmlib.valueset import ValueSet, ValueSetLoader

DATA_DIR = os.path.join(os.path.dirname(os.path.realpath(__file__)), "data")
ENUM_XSD = os.path.join(os.path.dirname(DATA_DIR), "..", "odmlib", "schemas", "define",
                        "2.1", "define-enumerations.xsd")
ODM20 = "http://www.cdisc.org/ns/odm/v2.0"
DEF21 = "http://www.cdisc.org/ns/def/v2.1"

#: XSD-valid Define-XML 2.1 fixtures (definev21-adam.xml is not; it fails the XSD as published).
VALID_DEFINE = os.path.join(DATA_DIR, "defineV21-SDTM-metadata.xml")
#: Define-XML 2.1 fixtures and whether they need a permissive load (define-360i is a
#: template full of __PLACEHOLDER__ values, as tests/_roundtrip.py records).
DEFINE_FIXTURES = {"defineV21-SDTM.xml": False, "defineV21-SDTM-metadata.xml": False,
                   "defineV21-SEND-class.xml": False, "definev21-adam.xml": False,
                   "define-360i.xml": True}

BDS = "BASIC DATA STRUCTURE"
TTE = "TIME-TO-EVENT"
MD_TTE = "MEDICAL DEVICE TIME-TO-EVENT"

TWO_LEVEL = ((TTE, None),)
THREE_LEVEL = ((TTE, None), (MD_TTE, TTE))


def _xsd_enumeration(name):
    with open(os.path.normpath(ENUM_XSD), encoding="utf-8") as handle:
        text = handle.read()
    start = text.index(f'<xs:simpleType name="{name}">')
    return re.findall(r'<xs:enumeration value="([^"]+)"',
                      text[start:text.index("</xs:simpleType>", start)])


def _klass(model, levels, name=BDS):
    subs = [model.SubClass(Name=n, **({"ParentClass": p} if p else {})) for n, p in levels]
    return model.Class(Name=name, SubClass=subs)


def _load_define(path):
    loader = LD.ODMLoader(DL.XMLDefineLoader(model_package="define_2_1"))
    loader.open_odm_document(path)
    return loader.root()


def _define_with(levels):
    """The valid SDTM metadata fixture, its first ItemGroupDef given *levels*."""
    odm = _load_define(VALID_DEFINE)
    igd = odm.Study.MetaDataVersion.ItemGroupDef[0]
    igd.Class = _klass(DEF, levels)
    return odm, igd.OID


def _igd(odm, oid):
    return next(i for i in odm.Study.MetaDataVersion.ItemGroupDef if i.OID == oid)


def _reset(prefix_uri=DEF21):
    NS.NamespaceRegistry(prefix="odm", uri="http://www.cdisc.org/ns/odm/v1.3",
                         is_default=True, is_reset=True)
    NS.NamespaceRegistry(prefix="def", uri=prefix_uri)


# ---------------------------------------------------------------------------
# Value sets
# ---------------------------------------------------------------------------

class TestDefine21ValueSets(TestCase):

    def test_value_sets_are_the_xsd_terms_in_open_form(self):
        classes = _xsd_enumeration("ItemGroupClass")
        subclasses = _xsd_enumeration("ItemGroupSubClass")
        expected = {"Class.Name": classes, "SubClass.Name": subclasses,
                    "SubClass.ParentClass": classes + subclasses}
        for key, values in expected.items():
            with self.subTest(key=key):
                entry = ValueSet.value_set(key, version="define_2_1")
                self.assertEqual(entry, {"_values": values, "_open": True})

    def test_inert_item_group_def_class_key_is_gone(self):
        """Define 2.1 has a def:Class element, not the Define 2.0 ItemGroupDef/@def:Class."""
        valuesets = ValueSetLoader.load_valuesets()
        self.assertNotIn("ItemGroupDef.Class", valuesets["define_2_1"])
        self.assertIn("ItemGroupDef.Class", valuesets["define_2_0"])

    def test_ct_and_newer_terms_both_load(self):
        """Open: a term newer than the bundled CT is not rejected (the XSD is the backstop)."""
        klass = _klass(DEF, THREE_LEVEL)
        self.assertEqual(klass.SubClass[1].ParentClass, TTE)
        newer = DEF.Class(Name="FUTURE CLASS",
                          SubClass=[DEF.SubClass(Name="FUTURE SUB", ParentClass="FUTURE CLASS")])
        self.assertEqual(newer.SubClass[0].Name, "FUTURE SUB")


# ---------------------------------------------------------------------------
# subclass_tree() and parent_chain(), on both models
# ---------------------------------------------------------------------------

class TestHierarchyHelpers(TestCase):

    MODELS = (("define_2_1", DEF), ("odm_2_0", ODM2))

    def test_two_and_three_level_trees(self):
        for label, model in self.MODELS:
            with self.subTest(model=label):
                self.assertEqual(_klass(model, TWO_LEVEL).subclass_tree(), {BDS: {TTE: {}}})
                self.assertEqual(_klass(model, THREE_LEVEL).subclass_tree(),
                                 {BDS: {TTE: {MD_TTE: {}}}})

    def test_parent_class_naming_the_class_is_a_direct_child(self):
        klass = _klass(DEF, ((TTE, BDS), ("ADVERSE EVENT", None)))
        self.assertEqual(klass.subclass_tree(), {BDS: {TTE: {}, "ADVERSE EVENT": {}}})

    def test_children_keep_document_order(self):
        klass = _klass(ODM2, ((MD_TTE, TTE), (TTE, None)))
        self.assertEqual(klass.subclass_tree(), {BDS: {TTE: {MD_TTE: {}}}})

    def test_parent_chain(self):
        for label, model in self.MODELS:
            with self.subTest(model=label):
                klass = _klass(model, THREE_LEVEL)
                self.assertEqual(klass.SubClass[1].parent_chain(klass), [MD_TTE, TTE, BDS])
                self.assertEqual(klass.SubClass[0].parent_chain(klass), [TTE, BDS])

    def test_class_without_subclasses(self):
        klass = DEF.Class(Name="EVENTS")
        self.assertEqual(klass.subclass_tree(), {"EVENTS": {}})
        self.assertNotIn("SubClass", klass.__dict__)      # read-only: no list auto-created

    def test_inconsistent_hierarchies_raise(self):
        cases = {
            "unknown parent": ((TTE, "FINDINGS"),),
            "cycle": ((TTE, MD_TTE), (MD_TTE, TTE)),
            "self parent": ((TTE, TTE),),
            "duplicate name": ((TTE, None), (TTE, BDS)),
        }
        for label, model in self.MODELS:
            for case, levels in cases.items():
                with self.subTest(model=label, case=case):
                    klass = _klass(model, levels)
                    with self.assertRaises(OdmlibValidationError) as raised:
                        klass.subclass_tree()
                    self.assertIn("create_rule_checker", str(raised.exception))
                    with self.assertRaises(OdmlibValidationError):
                        klass.SubClass[0].parent_chain(klass)

    def test_parent_chain_needs_the_enclosing_class(self):
        klass = _klass(DEF, THREE_LEVEL)
        stranger = DEF.SubClass(Name=TTE)
        with self.assertRaises(OdmlibValidationError):
            stranger.parent_chain(klass)


# ---------------------------------------------------------------------------
# Business rules DEF21-SC01 / DEF21-SC02
# ---------------------------------------------------------------------------

class TestDefine21Rules(TestCase):

    def _ids(self, element):
        checker = create_rule_checker("define_2_1")
        checker.check(element)
        return [f.rule_id for f in checker.findings]

    def test_rule_set(self):
        checker = create_rule_checker("define_2_1")
        self.assertEqual([r.id for r in checker.rules], ["DEF21-SC01", "DEF21-SC02"])
        for rule in checker.rules:
            with self.subTest(rule=rule.id):
                self.assertIn("define-ns.xsd", rule.citation)

    def test_consistent_hierarchy_passes(self):
        odm, _ = _define_with(THREE_LEVEL)
        self.assertEqual(self._ids(odm), [])

    def test_sc01_parent_class_outside_the_class(self):
        odm, _ = _define_with(((TTE, "FINDINGS"),))
        checker = create_rule_checker("define_2_1")
        checker.check(odm)
        self.assertEqual([f.rule_id for f in checker.findings], ["DEF21-SC01"])
        self.assertTrue(checker.findings[0].element_path.endswith(f"SubClass(Name={TTE})"))

    def test_sc02_cycle(self):
        odm, _ = _define_with(((TTE, MD_TTE), (MD_TTE, TTE)))
        self.assertEqual(self._ids(odm), ["DEF21-SC02"])

    def test_define_fixtures_have_no_findings(self):
        for name, permissive in DEFINE_FIXTURES.items():
            with self.subTest(fixture=name):
                if permissive:
                    with mode.permissive():
                        odm = _load_define(os.path.join(DATA_DIR, name))
                else:
                    odm = _load_define(os.path.join(DATA_DIR, name))
                self.assertEqual(self._ids(odm), [])


# ---------------------------------------------------------------------------
# Round trips: XML, JSON, flatten/build -- every output XSD-valid
# ---------------------------------------------------------------------------

class TestDefine21RoundTrips(TestCase):

    @classmethod
    def setUpClass(cls):
        cls.validator = ODMSchemaValidator(standard="define", version="2.1")

    def setUp(self):
        _reset()

    def _assert_xsd_valid(self, xml):
        errors = [str(e).splitlines()[0] for e in self.validator.xsd.iter_errors(xml)]
        self.assertEqual(errors, [])

    def test_xml_round_trip(self):
        for levels in (TWO_LEVEL, THREE_LEVEL):
            with self.subTest(levels=len(levels) + 1):
                odm, oid = _define_with(levels)
                xml = odm.to_xml_string()
                self._assert_xsd_valid(xml)
                loader = LD.ODMLoader(DL.XMLDefineLoader(model_package="define_2_1"))
                loaded = loader.create_odmlib(loader.load_odm_string(xml))
                self.assertEqual(loaded.to_xml_string(), xml)
                self.assertEqual(_igd(loaded, oid).Class.subclass_tree(),
                                 _igd(odm, oid).Class.subclass_tree())

    def test_json_round_trip(self):
        for levels in (TWO_LEVEL, THREE_LEVEL):
            with self.subTest(levels=len(levels) + 1):
                odm, oid = _define_with(levels)
                loader = LD.ODMLoader(DL.JSONDefineLoader(model_package="define_2_1"))
                loaded = loader.create_odmlib(loader.load_odm_string(odm.to_json()), "ODM")
                self.assertEqual(loaded.to_dict(), odm.to_dict())
                self.assertEqual(_igd(loaded, oid).Class.subclass_tree(),
                                 _igd(odm, oid).Class.subclass_tree())
                self._assert_xsd_valid(loaded.to_xml_string())

    def test_flatten_build_keeps_the_hierarchy(self):
        for levels in (TWO_LEVEL, THREE_LEVEL):
            with self.subTest(levels=len(levels) + 1):
                odm, oid = _define_with(levels)
                flat = DefineFlattener(odm).flatten_all()
                self.assertEqual(len(flat), 14)
                self.assertEqual(
                    [row for row in flat["subclasses"].rows if row[0] == oid],
                    [[oid, i + 1, n, p] for i, (n, p) in enumerate(levels)])
                rebuilt = DefineBuilder(flat).build()
                self.assertEqual(_igd(rebuilt, oid).Class.subclass_tree(),
                                 _igd(odm, oid).Class.subclass_tree())
                self._assert_xsd_valid(rebuilt.to_xml_string())

    def test_flatten_build_through_files(self):
        odm, oid = _define_with(THREE_LEVEL)
        with tempfile.TemporaryDirectory() as folder:
            paths = DefineFlattener(odm).write_all(folder)
            self.assertIn(os.path.join(folder, "subclasses.json"), paths)
            rebuilt = DefineBuilder(DefineBuilder.read_all(folder)).build()
        self.assertEqual(_igd(rebuilt, oid).Class.subclass_tree(), {BDS: {TTE: {MD_TTE: {}}}})

    def test_datasets_subclass_column_is_kept(self):
        """Compatibility: SubClassName still carries the first SubClass's Name."""
        odm, oid = _define_with(THREE_LEVEL)
        datasets = DefineFlattener(odm).flatten_datasets()
        names = [c.name for c in datasets.columns]
        row = next(r for r in datasets.rows if r[0] == oid)
        self.assertEqual(row[names.index("SubClassName")], TTE)

    def test_without_the_subclasses_dataset_the_builder_behaves_as_before(self):
        odm, oid = _define_with(THREE_LEVEL)
        flat = DefineFlattener(odm).flatten_all()
        del flat["subclasses"]
        klass = _igd(DefineBuilder(flat).build(), oid).Class
        self.assertEqual([(s.Name, s.ParentClass) for s in klass.SubClass], [(TTE, None)])

    def test_read_all_skips_a_missing_subclasses_file(self):
        odm, oid = _define_with(THREE_LEVEL)
        with tempfile.TemporaryDirectory() as folder:
            DefineFlattener(odm).write_all(folder)
            os.remove(os.path.join(folder, "subclasses.json"))
            datasets = DefineBuilder.read_all(folder)
        self.assertNotIn("subclasses", datasets)
        self.assertEqual(len(_igd(DefineBuilder(datasets).build(), oid).Class.SubClass), 1)

    def test_subclass_rows_need_a_class(self):
        odm, oid = _define_with(THREE_LEVEL)
        flat = DefineFlattener(odm).flatten_all()
        datasets = flat["datasets"]
        column = [c.name for c in datasets.columns].index("ClassName")
        for row in datasets.rows:
            if row[0] == oid:
                row[column] = None
        with self.assertRaises(OdmlibValidationError) as raised:
            DefineBuilder(flat).build()
        self.assertIn(oid, str(raised.exception))

    def test_rows_for_an_unknown_item_group_are_ignored(self):
        odm, _ = _define_with(TWO_LEVEL)
        flat = DefineFlattener(odm).flatten_all()
        flat["subclasses"].rows.append(["IG.NOT.THERE", 1, TTE, None])
        flat["subclasses"].records += 1
        DefineBuilder(flat).build()


class TestODM20RoundTrips(TestCase):

    @classmethod
    def setUpClass(cls):
        cls.validator = ODMSchemaValidator(standard="odm", version="2.0")

    def setUp(self):
        NS.NamespaceRegistry(prefix="odm", uri=ODM20, is_default=True, is_reset=True)

    def _document(self, levels):
        igd = ODM2.ItemGroupDef(OID="IG.ADTTE", Name="ADTTE", Repeating="No", Type="Dataset",
                                Class=_klass(ODM2, levels))
        mdv = ODM2.MetaDataVersion(OID="MDV.1", Name="Analysis", ItemGroupDef=[igd])
        study = ODM2.Study(OID="ST.1", StudyName="S", ProtocolName="P", MetaDataVersion=[mdv])
        return ODM2.ODM(FileType="Snapshot", FileOID="ODM.SC", ODMVersion="2.0",
                        CreationDateTime="2026-11-30T12:00:00", Study=[study])

    def test_xml_and_json_round_trips(self):
        for levels in (TWO_LEVEL, THREE_LEVEL):
            with self.subTest(levels=len(levels) + 1):
                document = self._document(levels)
                xml = document.to_xml_string()
                errors = [str(e).splitlines()[0] for e in self.validator.xsd.iter_errors(xml)]
                self.assertEqual(errors, [])
                xml_loader = LD.ODMLoader(OL.XMLODMLoader(model_package="odm_2_0"))
                from_xml = xml_loader.create_odmlib(xml_loader.load_odm_string(xml), "ODM")
                self.assertEqual(from_xml.to_xml_string(), xml)
                json_loader = LD.ODMLoader(OL.JSONODMLoader(model_package="odm_2_0"))
                from_json = json_loader.create_odmlib(
                    json_loader.load_odm_string(document.to_json()), "ODM")
                self.assertEqual(from_json.to_dict(), document.to_dict())
                klass = from_json.Study[0].MetaDataVersion[0].ItemGroupDef[0].Class
                self.assertEqual(klass.subclass_tree(),
                                 document.Study[0].MetaDataVersion[0].ItemGroupDef[0]
                                 .Class.subclass_tree())
                checker = create_rule_checker("odm_2_0")
                self.assertTrue(checker.check(from_xml))
