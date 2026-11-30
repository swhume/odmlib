"""Build ODM v2.0 CRF metadata with the fluent builder (odmlib 0.3.0+).

Demonstrates the ODM 2.0 builder methods:
  * a form as an ItemGroupDef Type="Form", with a nested section (add_nested_item_group_ref)
  * Standards, a CommentDef, a Leaf and DocumentRef page references
  * ItemDef Prompt / Definition / CRFCompletionInstructions, and Coding
  * value-level metadata: WhereClauseDef, ValueListDef, ValueListRef, WhereClauseRef
  * Origin on an ItemRef (ODM 2.0 has no ItemDef/Origin)
  * a CodeList whose items have no Decode (ODM 2.0 has no EnumeratedItem)
  * validating before writing: order + OID integrity + business rules, then the XSD

These methods work only with model_package="odm_2_0"; under ODM 1.3.2 or Define-XML they
raise RuntimeError. The builder appends in call order and build() puts every element's
children in model order, so the calls need not follow the schema.

Run:  python build_odm_v2.py
Writes: ./odmlib_skill_output/crf_odm_v2.xml (under the current working directory)
"""
import os
import sys

import odmlib
from odmlib import ODMBuilder, create_oid_checker, create_rule_checker
from odmlib.odm_parser import ODMSchemaValidator

# Write beside the caller, never beside this script — an installed skill directory
# is read-only on most deployment surfaces.
OUTDIR = os.path.join(os.getcwd(), "odmlib_skill_output")
os.makedirs(OUTDIR, exist_ok=True)
NCI = "http://www.cdisc.org"


def build():
    return (
        ODMBuilder(model_package="odm_2_0")
        .set_file(FileOID="ODM.VS.CRF", FileType="Snapshot", Granularity="Metadata",
                  CreationDateTime="2026-11-30T00:00:00", ODMVersion="2.0")
        .add_study("ST.VS", "Vital Signs Demo", "A small ODM 2.0 CRF", "PROTO-VS")
        .add_metadata_version(OID="MDV.1", Name="Vital Signs CRFs")
        # Standards: SDTMIG is in the XSD's StandardName list (CDASHIG is accepted by
        # odmlib too, but the official XSD rejects it).
        .add_standard(OID="STD.SDTMIG", Name="SDTMIG", Type="IG", Version="3.4",
                      Status="Final")
        .add_standard(OID="STD.CT", Name="CDISC/NCI", Type="CT", Version="2024-03-29",
                      Status="Final", PublishingSet="SDTM")
        .add_leaf(ID="LF.ACRF", href="acrf.pdf", title="Annotated CRF")
        .add_comment_def(OID="COM.VS", text="Measured after 5 minutes at rest")
        .with_document_ref("LF.ACRF", pages=[3])           # -> the CommentDef just added
        # The visit references the form; the form nests a section.
        .add_study_event_def(OID="SE.SCREEN", Name="Screening", Repeating="No",
                             Type="Scheduled")
        .add_item_group_ref(ItemGroupOID="IG.VS_FORM", Mandatory="Yes")  # -> StudyEventDef
        .add_item_group_def(OID="IG.VS_FORM", Name="Vital Signs", Repeating="No",
                            Type="Form")
        .add_item_ref(ItemOID="IT.VSDAT", Mandatory="Yes", OrderNumber=1)
        .add_nested_item_group_ref(ItemGroupOID="IG.VS", Mandatory="Yes", OrderNumber=2)
        .add_item_group_def(OID="IG.VS", Name="Measurements", Repeating="Simple",
                            Type="Section", CommentOID="COM.VS")
        .add_item_ref(ItemOID="IT.VSTESTCD", Mandatory="Yes", OrderNumber=1)
        .add_item_ref(ItemOID="IT.VSORRES", Mandatory="Yes", OrderNumber=2)
        .with_origin("Collected", "Investigator")          # -> the ItemRef just added
        .add_item_def(OID="IT.VSDAT", Name="VSDAT", DataType="date")
        .with_prompt("Date")
        .add_item_def(OID="IT.VSTESTCD", Name="VSTESTCD", DataType="text")
        .with_codelist_ref("CL.VSTESTCD")
        .add_item_def(OID="IT.VSORRES", Name="VSORRES", DataType="text")
        .with_question("What was the result?")
        .with_prompt("Result")
        .with_definition("The result of the measurement as originally collected.")
        .with_completion_instructions("Record the value exactly as measured.")
        .with_value_list_ref("VL.VSORRES")
        .with_coding("C70856", NCI)
        .add_item_def(OID="IT.SYSBP", Name="SYSBP", DataType="integer")
        .add_item_def(OID="IT.DIABP", Name="DIABP", DataType="integer")
        # Items without "Decode" become CodeListItems with no Decode in ODM 2.0.
        .add_code_list(OID="CL.VSTESTCD", Name="Vital Signs Test Code", DataType="text",
                       items=[{"CodedValue": "SYSBP",
                               "Coding": [{"Code": "C25298", "System": NCI}]},
                              {"CodedValue": "DIABP",
                               "Coding": [{"Code": "C25299", "System": NCI}]}])
        # Value-level metadata: VSORRES means SYSBP or DIABP depending on VSTESTCD.
        .add_where_clause_def("WC.SYSBP", [
            {"ItemOID": "IT.VSTESTCD", "Comparator": "EQ", "CheckValue": "SYSBP"}])
        .add_where_clause_def("WC.DIABP", [
            {"ItemOID": "IT.VSTESTCD", "Comparator": "EQ", "CheckValue": "DIABP"}])
        .add_value_list_def("VL.VSORRES", description="Results by test code")
        .add_item_ref(ItemOID="IT.SYSBP", Mandatory="No", OrderNumber=1)  # -> ValueListDef
        .with_where_clause_ref("WC.SYSBP")
        .add_item_ref(ItemOID="IT.DIABP", Mandatory="No", OrderNumber=2)
        .with_where_clause_ref("WC.DIABP")
        .build()
    )


def check(odm):
    """Order + OID integrity + the ODM 2.0 business rules, every problem at once."""
    errors = odm.validate(collect_errors=True,
                          oid_checker=create_oid_checker("odm_2_0"),
                          rule_checker=create_rule_checker("odm_2_0"))
    for e in errors:
        print("   -", str(e).splitlines()[0])
    return not errors


if __name__ == "__main__":
    print("odmlib", odmlib.__version__)
    odm = build()
    form = odm.Study[0].MetaDataVersion[0].ItemGroupDef[0]
    print("form children in written order:",
          [type(c).__name__ for c in form.children("ItemRef", "ItemGroupRef")])
    if not check(odm):
        sys.exit(1)
    print("  valid (order + OID integrity + business rules)")

    out = os.path.join(OUTDIR, "crf_odm_v2.xml")
    odm.write_xml(out)
    print(f"Wrote {out} ({os.path.getsize(out)} bytes)")

    schema_errors = list(ODMSchemaValidator(standard="odm", version="2.0").xsd.iter_errors(out))
    for e in schema_errors[:5]:
        print("   -", e.reason)
    if schema_errors:
        sys.exit(1)
    print("  XSD: valid against the bundled ODM 2.0 schema")
