Creating ODM Documents
======================

odmlib uses a **bottom-up** construction pattern: create leaf elements
first, then pass them to parent elements.

Basic ODM 1.3.2 Document
--------------------------

.. code-block:: python

    import odmlib.odm_1_3_2.model as ODM
    import odmlib.ns_registry as NS

    # Step 1: Set up namespaces
    NS.NamespaceRegistry(prefix="odm",
        uri="http://www.cdisc.org/ns/odm/v1.3",
        is_default=True, is_reset=True)

    # Step 2: Build global variables
    gv = ODM.GlobalVariables(
        StudyName=ODM.StudyName(_content="Vital Signs Study"),
        StudyDescription=ODM.StudyDescription(_content="VS collection study"),
        ProtocolName=ODM.ProtocolName(_content="VS-001"),
    )

    # Step 3: Create metadata
    mdv = ODM.MetaDataVersion(OID="MDV.001", Name="Version 1")

    # Step 4: Create item definitions
    age_item = ODM.ItemDef(
        OID="IT.AGE", Name="Age", DataType="integer", Length=3
    )
    mdv.ItemDef.append(age_item)

    # Step 5: Create item group definition
    dm_igd = ODM.ItemGroupDef(OID="IG.DM", Name="Demographics", Repeating="No")
    dm_igd.ItemRef.append(ODM.ItemRef(
        ItemOID="IT.AGE", Mandatory="Yes", OrderNumber=1
    ))
    mdv.ItemGroupDef.append(dm_igd)

    # Step 6: Assemble study and ODM root
    study = ODM.Study(OID="S.001", GlobalVariables=gv, MetaDataVersion=[mdv])
    odm = ODM.ODM(
        FileOID="F.001",
        FileType="Snapshot",
        CreationDateTime="2024-01-15T12:00:00",
        Study=[study]
    )

    # Step 7: Write to file
    odm.write_xml("study.xml")
    odm.write_json("study.json")

Adding Code Lists
-----------------

.. code-block:: python

    # Create a code list for Sex
    decode_m = ODM.Decode(
        TranslatedText=[ODM.TranslatedText(_content="Male", lang="en")]
    )
    decode_f = ODM.Decode(
        TranslatedText=[ODM.TranslatedText(_content="Female", lang="en")]
    )
    cl_sex = ODM.CodeList(OID="CL.SEX", Name="Sex", DataType="text")
    cl_sex.CodeListItem.append(ODM.CodeListItem(CodedValue="M", Decode=decode_m))
    cl_sex.CodeListItem.append(ODM.CodeListItem(CodedValue="F", Decode=decode_f))
    mdv.CodeList.append(cl_sex)

    # Reference the code list from an item
    sex_item = ODM.ItemDef(OID="IT.SEX", Name="Sex", DataType="text", Length=1)
    sex_item.CodeListRef = ODM.CodeListRef(CodeListOID="CL.SEX")
    mdv.ItemDef.append(sex_item)

Adding Descriptions
-------------------

Most elements accept an optional ``Description`` child with translated text:

.. code-block:: python

    tt = ODM.TranslatedText(_content="Subject age in years", lang="en")
    desc = ODM.Description(TranslatedText=[tt])
    age_item.Description = desc

Using the Builder API
---------------------

odmlib also provides a fluent builder for ODM 1.3.2 and ODM 2.0 documents:

.. code-block:: python

    from odmlib import ODMBuilder

    odm = (ODMBuilder("odm_1_3_2")
        .set_file(FileOID="F.001", FileType="Snapshot",
                  CreationDateTime="2024-01-01T00:00:00")
        .add_study("S.001", "My Study", "A study", "PROT-001")
        .add_metadata_version(OID="MDV.001", Name="Version 1")
        .add_item_group_def(OID="IG.DM", Name="Demographics", Repeating="No")
        .add_item_ref(ItemOID="IT.AGE", Mandatory="Yes", OrderNumber=1)
        .add_item_def(OID="IT.AGE", Name="Age", DataType="integer")
        .build()
    )

See :doc:`builder` for both models, the ODM 2.0 metadata methods, and which element
each call targets.

Creating ODM 2.0 Clinical Data
------------------------------

``ODMBuilder`` builds metadata only, so build clinical data from the ``odm_2_0`` model
classes. The shape is ODM 2.0's, not 1.3.2's: a ``StudyEventData`` holds
``ItemGroupData`` directly (there is no ``FormData``), an ``ItemGroupData`` can nest
``ItemGroupData``, and values are ``Value`` children:

.. code-block:: python

    import odmlib.odm_2_0.model as ODM2

    vitals = ODM2.ItemGroupData(ItemGroupOID="IG.VS", ItemGroupRepeatKey="1")
    vitals.ItemData = [
        ODM2.ItemData(ItemOID="IT.SYSBP", Value=[ODM2.Value(_content="120")]),
        ODM2.ItemData(ItemOID="IT.DIABP", IsNull="Yes"),        # no Value with IsNull
    ]
    form = ODM2.ItemGroupData(ItemGroupOID="IG.VS_FORM")
    form.ItemData.append(ODM2.ItemData(ItemOID="IT.VSDAT",
                                       Value=[ODM2.Value(_content="2026-03-01")]))
    form.ItemGroupData.append(vitals)          # written after VSDAT: append order is kept

    event = ODM2.StudyEventData(StudyEventOID="SE.SCREEN", ItemGroupData=[form])
    subject = ODM2.SubjectData(SubjectKey="001", StudyEventData=[event])
    clinical = ODM2.ClinicalData(StudyOID="ST.1", MetaDataVersionOID="MDV.1",
                                 SubjectData=[subject])

The nested ``ItemGroupData`` and the ``ItemData`` of one group share a single order: each
``append`` goes last, whichever list it is on, and ``form.children("ItemGroupData",
"ItemData")`` reads it back. Give a repeating group (``Repeating`` other than ``No`` in
its ItemGroupDef) an ``ItemGroupRepeatKey``, and a non-repeating one none; the business
rule ODM20-M01 checks this when the metadata is available.

Add the ``ClinicalData`` to an ``ODM`` alongside the ``Study`` that defines its OIDs, then
validate with the OID checker and the business rules (:doc:`validation`).
``ReferenceData`` (for example lab normal ranges) and ``Association`` (exactly two
``KeySet``\ s and an ``Annotation``) are built the same way.

Creating a Define-XML 2.1 Document
------------------------------------

.. code-block:: python

    import odmlib.define_2_1.model as DEF
    import odmlib.ns_registry as NS

    NS.NamespaceRegistry(prefix="odm",
        uri="http://www.cdisc.org/ns/odm/v1.3",
        is_default=True, is_reset=True)
    NS.NamespaceRegistry(prefix="def",
        uri="http://www.cdisc.org/ns/def/v2.1")
    # def:leaf carries xlink:href; xlink is declared automatically if you
    # do not register it
    NS.NamespaceRegistry(prefix="xlink",
        uri="http://www.w3.org/1999/xlink")

    # Define-XML uses a single Study (ODMObject, not list)
    # See the Define-XML 2.1 model for additional attributes

.. warning::

   ``is_reset=True`` clears **every** registered prefix, including the ones each
   model package registers when it is imported. Since v0.3.0 a prefix with one
   URI in every odmlib model (``xs``, ``xlink``, ``nciodm``, ``data``, ``arm``)
   is declared automatically when it is missing. A version-dependent prefix --
   ``def`` here -- must be registered: if it is missing, serialization emits an
   :class:`~odmlib.exceptions.OdmlibInteroperabilityWarning` and the result
   cannot be re-parsed.

Serialization Options
---------------------

All odmlib elements support multiple output formats:

.. code-block:: python

    # Write XML to file
    odm.write_xml("output.xml")

    # Write JSON to file
    odm.write_json("output.json")

    # Get XML as string
    xml_str = odm.to_xml_string()

    # Get Python dict
    doc_dict = odm.to_dict()

    # Get JSON string
    json_str = odm.to_json()

JSON round trips
~~~~~~~~~~~~~~~~

A document survives XML → objects → JSON → objects → XML with one difference. The ODM 2.0
JSON representation keeps one array per element type, so where the XSD lets two child
types alternate, their relative order is lost and they come back grouped by type, in
model order. The groups are ``ItemGroupDef`` (``ItemRef``/``ItemGroupRef``),
``StudyEventGroupDef`` (``StudyEventRef``/``StudyEventGroupRef``), ``WorkflowDef``
(``Transition``/``Branching``) and ``ItemGroupData`` (``ItemData``/``ItemGroupData``).

If the order of a form's items and sections matters, put it in the data: set
``OrderNumber`` on every ``ItemRef`` and ``ItemGroupRef``, which the JSON keeps.
``tests/test_json_roundtrip.py`` holds odmlib to exactly this: every other difference
between the XML and JSON paths is treated as a bug.
