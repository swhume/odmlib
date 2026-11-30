"""CDASHIG as an ODM 2.0 ``Standard/@Name`` (0.3.0 plan, P6.2; decision D2).

The ODM 2.0 XSD's ``StandardName`` enumeration is closed and has no CDASHIG, but the
spec types ``Name`` as text drawn from an extensible CT codelist, and a CDASH CRF needs
to cite its standard. odmlib adds CDASHIG to its value set only. The bundled XSD stays
the official one, so this module pins both sides of the gap:

* odmlib builds, loads and round-trips ``Standard(Name="CDASHIG")``;
* ``ODMSchemaValidator`` rejects the same document, and only because of the name.

The waiver is recorded in ``VALUESET_VALUE_FINDINGS`` in
``tests/test_odm_2_0_xsd_alignment.py`` and in ``ODM20_SPEC_ISSUES.md``.
"""
from unittest import TestCase

import odmlib.loader as LD
import odmlib.ns_registry as NS
import odmlib.odm_2_0.model as ODM2
import odmlib.odm_loader as OL
from odmlib.exceptions import OdmlibTypeError
from odmlib.odm_parser import ODMSchemaValidator

ODM20 = "http://www.cdisc.org/ns/odm/v2.0"


def _document(standard_name):
    standard = ODM2.Standard(OID="STD.1", Name=standard_name, Type="IG", Version="2.3",
                             Status="Final")
    mdv = ODM2.MetaDataVersion(OID="MDV.1", Name="CRFs",
                               Standards=ODM2.Standards(Standard=[standard]))
    study = ODM2.Study(OID="ST.1", StudyName="Study", ProtocolName="P-1",
                       MetaDataVersion=[mdv])
    return ODM2.ODM(FileType="Snapshot", FileOID="ODM.CDASH", ODMVersion="2.0",
                    CreationDateTime="2026-11-30T12:00:00", Study=[study])


class TestCdashig(TestCase):

    @classmethod
    def setUpClass(cls):
        cls.validator = ODMSchemaValidator(standard="odm", version="2.0")

    def setUp(self):
        NS.NamespaceRegistry(prefix="odm", uri=ODM20, is_default=True, is_reset=True)

    def _xsd_errors(self, xml):
        return [str(e).splitlines()[0] for e in self.validator.xsd.iter_errors(xml)]

    def test_cdashig_builds(self):
        standard = ODM2.Standard(OID="STD.1", Name="CDASHIG", Type="IG", Version="2.3",
                                 Status="Final")
        self.assertEqual(standard.Name, "CDASHIG")

    def test_other_names_are_still_checked(self):
        with self.assertRaises(OdmlibTypeError):
            ODM2.Standard(OID="STD.1", Name="CDASH", Type="IG", Version="2.3",
                          Status="Final")

    def test_cdashig_round_trips_through_xml_and_json(self):
        document = _document("CDASHIG")
        xml = document.to_xml_string()
        xml_loader = LD.ODMLoader(OL.XMLODMLoader(model_package="odm_2_0"))
        from_xml = xml_loader.create_odmlib(xml_loader.load_odm_string(xml), "ODM")
        self.assertEqual(from_xml.to_xml_string(), xml)
        json_loader = LD.ODMLoader(OL.JSONODMLoader(model_package="odm_2_0"))
        from_json = json_loader.create_odmlib(
            json_loader.load_odm_string(document.to_json()), "ODM")
        self.assertEqual(from_json.to_dict(), document.to_dict())
        self.assertEqual(
            from_json.Study[0].MetaDataVersion[0].Standards.Standard[0].Name, "CDASHIG")

    def test_official_xsd_rejects_cdashig(self):
        """The known gap: the bundled XSD's StandardName enumeration has no CDASHIG."""
        errors = self._xsd_errors(_document("CDASHIG").to_xml_string())
        self.assertEqual(len(errors), 1, errors)
        self.assertIn("CDASHIG", errors[0])

    def test_the_same_document_with_sdtmig_is_xsd_valid(self):
        """So the CDASHIG failure above is the name and nothing else."""
        self.assertEqual(self._xsd_errors(_document("SDTMIG").to_xml_string()), [])
