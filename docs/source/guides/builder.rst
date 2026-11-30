Building Documents with ODMBuilder
==================================

``ODMBuilder`` is a chainable API for writing new ODM documents with less code than
direct model construction. It keeps track of the current Study, MetaDataVersion,
ItemGroupDef, ItemDef and so on, so each ``add_*`` call lands in the right parent, and it
builds the shape the active model needs: ``GlobalVariables`` for ODM 1.3.2, scalar
``StudyName``/``ProtocolName`` and ``TranslatedText/@Type`` for ODM 2.0.

It supports two models:

- ``odm_1_3_2`` (the default);
- ``odm_2_0``, which also has the ODM 2.0 metadata methods added in 0.3.0.

Build Define-XML documents with the model classes (see :doc:`creating_documents`).

ODM 1.3.2
---------

.. code-block:: python

    from odmlib import ODMBuilder

    odm = (
        ODMBuilder("odm_1_3_2")
        .set_file(FileOID="ODM.VS.001", FileType="Snapshot", Granularity="Metadata",
                  CreationDateTime="2026-06-30T00:00:00", ODMVersion="1.3.2")
        .add_study("ST.VS", "Vital Signs Demo", "A small demo study", "PROTO-VS")
        .add_metadata_version(OID="MDV.1", Name="Vital Signs MDV")
        .add_study_event_def(OID="SE.SCREEN", Name="Screening", Repeating="No",
                             Type="Scheduled")
        .add_form_ref(FormOID="F.VS", Mandatory="Yes")            # -> the StudyEventDef
        .add_form_def(OID="F.VS", Name="Vital Signs", Repeating="No")
        .add_item_group_ref(ItemGroupOID="IG.VS", Mandatory="Yes")  # -> the FormDef
        .add_item_group_def(OID="IG.VS", Name="Vital Signs", Repeating="Yes")
        .add_item_ref(ItemOID="IT.VSORRES", Mandatory="Yes", OrderNumber=1)
        .add_item_ref(ItemOID="IT.VSPOS", Mandatory="No", OrderNumber=2)
        .add_item_def(OID="IT.VSORRES", Name="Result", DataType="float")
        .with_question("What was the measured result?")
        .add_item_def(OID="IT.VSPOS", Name="Position", DataType="text", Length=8)
        .with_codelist_ref("CL.POS")
        .add_code_list(OID="CL.POS", Name="Position", DataType="text", items=[
            {"CodedValue": "SITTING", "Decode": "Sitting"},
            {"CodedValue": "STANDING", "Decode": "Standing"},
        ])
        .build()
    )

An item in ``add_code_list(items=...)`` with a ``"Decode"`` becomes a CodeListItem;
without one it becomes an EnumeratedItem.

ODM 2.0
-------

ODM 2.0 has no FormDef: a form is an ``ItemGroupDef`` with ``Type="Form"``, and a
StudyEventDef references it with ``add_item_group_ref()``. A form holds sections through
``add_nested_item_group_ref()``.

.. code-block:: python

    from odmlib import ODMBuilder

    NCI = "http://www.cdisc.org"
    odm = (
        ODMBuilder("odm_2_0")
        .set_file(FileOID="ODM.VS.CRF", FileType="Snapshot", Granularity="Metadata",
                  CreationDateTime="2026-11-30T00:00:00", ODMVersion="2.0")
        .add_study("ST.VS", "Vital Signs Demo", "A small ODM 2.0 CRF", "PROTO-VS")
        .add_metadata_version(OID="MDV.1", Name="Vital Signs CRFs")
        .add_standard(OID="STD.SDTMIG", Name="SDTMIG", Type="IG", Version="3.4",
                      Status="Final")
        .add_leaf(ID="LF.ACRF", href="acrf.pdf", title="Annotated CRF")
        .add_comment_def(OID="COM.VS", text="Measured after 5 minutes at rest")
        .with_document_ref("LF.ACRF", pages=[3])            # -> the CommentDef
        .add_study_event_def(OID="SE.SCREEN", Name="Screening", Repeating="No",
                             Type="Scheduled")
        .add_item_group_ref(ItemGroupOID="IG.VS_FORM", Mandatory="Yes")
        .add_item_group_def(OID="IG.VS_FORM", Name="Vital Signs", Repeating="No",
                            Type="Form")
        .add_item_ref(ItemOID="IT.VSDAT", Mandatory="Yes", OrderNumber=1)
        .add_nested_item_group_ref(ItemGroupOID="IG.VS", Mandatory="Yes", OrderNumber=2)
        .add_item_group_def(OID="IG.VS", Name="Measurements", Repeating="Simple",
                            Type="Section", CommentOID="COM.VS")
        .add_item_ref(ItemOID="IT.VSTESTCD", Mandatory="Yes", OrderNumber=1)
        .add_item_ref(ItemOID="IT.VSORRES", Mandatory="Yes", OrderNumber=2)
        .with_origin("Collected", "Investigator")           # -> the ItemRef
        .add_item_def(OID="IT.VSDAT", Name="VSDAT", DataType="date")
        .with_prompt("Date")
        .add_item_def(OID="IT.VSTESTCD", Name="VSTESTCD", DataType="text")
        .with_codelist_ref("CL.VSTESTCD")
        .add_item_def(OID="IT.VSORRES", Name="VSORRES", DataType="text")
        .with_question("What was the result?")
        .with_definition("The result of the measurement as originally collected.")
        .with_completion_instructions("Record the value exactly as measured.")
        .with_value_list_ref("VL.VSORRES")
        .add_item_def(OID="IT.SYSBP", Name="SYSBP", DataType="integer")
        .add_code_list(OID="CL.VSTESTCD", Name="Test Code", DataType="text", items=[
            {"CodedValue": "SYSBP", "Coding": [{"Code": "C25298", "System": NCI}]},
        ])
        .add_where_clause_def("WC.SYSBP", [
            {"ItemOID": "IT.VSTESTCD", "Comparator": "EQ", "CheckValue": "SYSBP"}])
        .add_value_list_def("VL.VSORRES", description="Results by test code")
        .add_item_ref(ItemOID="IT.SYSBP", Mandatory="No")   # -> the ValueListDef
        .with_where_clause_ref("WC.SYSBP")
        .build()
    )

ODM 2.0 has no EnumeratedItem, so an item without ``"Decode"`` becomes a CodeListItem
with no Decode. Under ``odm_2_0`` an item may also carry ``"Coding"``.

The ODM 2.0 methods
~~~~~~~~~~~~~~~~~~~

These methods are for ``odm_2_0`` only. Under ``odm_1_3_2``, ``define_2_0`` or
``define_2_1`` they raise ``RuntimeError``.

=================================  ===========================================================
Method                             Adds
=================================  ===========================================================
``add_standard``                   a Standard to ``MetaDataVersion/Standards``
``add_comment_def``                a CommentDef (its text becomes the Description)
``add_leaf``                       a Leaf (an external document) with its Title
``add_where_clause_def``           a WhereClauseDef with one or more RangeChecks
``add_value_list_def``             a ValueListDef; its ItemRefs come from ``add_item_ref``
``add_nested_item_group_ref``      an ItemGroupRef in the current ItemGroupDef
``with_document_ref``              a DocumentRef, with optional PDF page references
``with_value_list_ref``            the ValueListRef of the current ItemDef
``with_where_clause_ref``          a WhereClauseRef on the current ItemRef
``with_coding``                    a Coding
``with_origin``                    an Origin, with optional Description and SourceItems
``with_prompt``                    the Prompt of the current ItemDef
``with_definition``                the Definition of the current ItemDef
``with_completion_instructions``   the CRFCompletionInstructions of the current ItemDef
=================================  ===========================================================

Which element a call targets
----------------------------

Each ``add_*`` call creates an element and makes it the current one of its kind:

- ``add_item_ref`` appends to the most recent **ItemGroupDef or ValueListDef**.
- ``add_item_group_ref`` appends to the current FormDef (ODM 1.3.2) or StudyEventDef
  (ODM 2.0). ``add_nested_item_group_ref`` appends to the current ItemGroupDef.
- ``with_question``, ``with_codelist_ref``, ``with_range_check``, ``with_value_list_ref``,
  ``with_prompt``, ``with_definition`` and ``with_completion_instructions`` change the
  most recent **ItemDef**.
- ``with_description`` and ``with_alias`` change the most recent ItemDef, or, if an
  ItemGroupDef came after it, that ItemGroupDef.
- ``with_where_clause_ref`` changes the most recent **ItemRef**.
- ``with_origin`` changes the most recent **ItemRef or ItemGroupDef**. ODM 2.0 has no
  ``ItemDef/Origin``.
- ``with_document_ref`` changes the most recent **CommentDef, MethodDef or Origin**.
- ``with_coding`` changes the most recent **ItemDef, ItemGroupDef, CodeListItem or
  StudyEventDef**. After ``add_code_list`` it codes that list's last item; code the other
  items with ``"Coding"`` in their item dicts.

``add_study`` and ``add_metadata_version`` start a new scope: definitions from the
previous Study or MetaDataVersion no longer receive calls.

Call order does not matter for the result. The builder appends children in call order,
and ``build()`` puts every element's children in model order, so the document passes
``verify_order()`` even if, say, ``add_item_def`` came before ``add_item_group_def``.

Elements without a method
-------------------------

For anything without a dedicated method, build the element with the model classes and
attach it:

- ``attach(parent, element)`` attaches to an explicit parent. ``builder.current`` gives
  the current ``study``, ``mdv``, ``item_group_def``, ``item_def``, ``form_def``,
  ``study_event_def``, ``value_list_def`` and ``item_ref``.
- ``attach_to_current(element)`` attaches to the most recently added element that can
  hold it, falling back to older ones and finally the MetaDataVersion and Study.

.. code-block:: python

    import odmlib.odm_2_0.model as ODM2

    builder = (ODMBuilder("odm_2_0")
               .add_study("ST.1", "Study", "Description", "P-1")
               .add_metadata_version(OID="MDV.1", Name="V1")
               .add_item_group_def(OID="IG.AE", Name="Adverse Events", Repeating="Simple",
                                   Type="Dataset"))
    builder.attach_to_current(ODM2.Class(Name="EVENTS"))    # -> the ItemGroupDef

Validate before writing
-----------------------

The builder checks each element as it is created (required attributes, data types, value
sets), but it does not check references between elements. A duplicate OID, or an ItemRef
whose ItemDef was never added, builds without complaint. Validate the result:

.. code-block:: python

    from odmlib import create_oid_checker, create_rule_checker

    errors = odm.validate(collect_errors=True,
                          oid_checker=create_oid_checker("odm_2_0"),
                          rule_checker=create_rule_checker("odm_2_0"))
    for error in errors:
        print(error)

    from odmlib.odm_parser import ODMSchemaValidator
    odm.write_xml("crf.xml")
    ODMSchemaValidator(standard="odm", version="2.0").validate_file("crf.xml")

The skill example ``.claude/skills/odmlib/examples/build_odm_v2.py`` builds a complete
ODM 2.0 CRF this way.

Errors
------

- ``RuntimeError``: a call came before the element it needs (``add_item_ref`` before any
  ItemGroupDef or ValueListDef), a 1.3.2-only method was used under ``odm_2_0``
  (``add_form_def``, ``add_measurement_unit``; the message names the ODM 2.0
  replacement), or an ODM 2.0 method was used under another model.
- ``OdmlibTypeError``: ``attach``/``attach_to_current`` was given something that is not
  an element, or no parent can hold it.
- ``OdmlibValidationError``: ``add_where_clause_def`` was given no range checks.
- Errors from the model classes, such as ``OdmlibRequiredAttributeError`` or a value-set
  ``OdmlibTypeError``, pass through unchanged.
