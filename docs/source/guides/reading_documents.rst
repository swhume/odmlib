Reading ODM Documents
=====================

odmlib supports loading ODM documents from both XML and JSON formats.

Choosing a Loader
-----------------

Select the appropriate loader based on your file format and standard:

.. list-table::
   :header-rows: 1

   * - Format
     - Standard
     - Loader Class
   * - XML
     - ODM 1.3.2
     - :class:`~odmlib.odm_loader.XMLODMLoader`
   * - JSON
     - ODM 1.3.2
     - :class:`~odmlib.odm_loader.JSONODMLoader`
   * - XML
     - Define-XML 2.0 or 2.1
     - :class:`~odmlib.define_loader.XMLDefineLoader`
   * - JSON
     - Define-XML 2.0 or 2.1
     - :class:`~odmlib.define_loader.JSONDefineLoader`
   * - XML
     - ODM 2.0
     - :class:`~odmlib.odm_loader.XMLODMLoader` (with ``model_package="odm_2_0"``)

Choosing a Namespace URI
------------------------

The XML loaders accept an optional ``ns_uri`` argument. When omitted, the
URI is derived from ``model_package``:

.. list-table::
   :header-rows: 1

   * - ``model_package``
     - Default ``ns_uri``
   * - ``odm_1_3_2``
     - ``http://www.cdisc.org/ns/odm/v1.3``
   * - ``odm_2_0``
     - ``http://www.cdisc.org/ns/odm/v2.0``
   * - ``define_2_0``
     - ``http://www.cdisc.org/ns/def/v2.0``
   * - ``define_2_1``
     - ``http://www.cdisc.org/ns/def/v2.1``

You only need to pass ``ns_uri`` explicitly if your document uses a
non-standard URI (for example, a custom extension namespace). Passing an
explicit value overrides the derived default.

.. code-block:: python

    # Just works — ns_uri is derived from model_package
    loader = LD.ODMLoader(DL.XMLDefineLoader(model_package="define_2_1"))

    # Override only when you need to
    loader = LD.ODMLoader(DL.XMLDefineLoader(
        model_package="define_2_1",
        ns_uri="http://example.com/extensions/v1",
    ))

Loading an ODM-XML File
-----------------------

.. code-block:: python

    import odmlib.odm_loader as OL
    import odmlib.loader as LD

    loader = LD.ODMLoader(OL.XMLODMLoader(model_package="odm_1_3_2"))
    loader.open_odm_document("study.xml")

    # Get the root ODM element
    odm = loader.root()
    print(f"File OID: {odm.FileOID}")
    print(f"File Type: {odm.FileType}")

Loading a Define-XML File
--------------------------

.. code-block:: python

    import odmlib.define_loader as DL
    import odmlib.loader as LD

    loader = LD.ODMLoader(DL.XMLDefineLoader(model_package="define_2_1"))
    loader.open_odm_document("define.xml")

    odm = loader.root()
    mdv = loader.MetaDataVersion()

Loading from a String
---------------------

.. code-block:: python

    import odmlib.odm_loader as OL
    import odmlib.loader as LD

    xml_string = """<?xml version="1.0" encoding="utf-8"?>
    <ODM xmlns="http://www.cdisc.org/ns/odm/v1.3"
         FileOID="F.001" FileType="Snapshot"
         CreationDateTime="2024-01-01T00:00:00">
      <Study OID="S.001">...</Study>
    </ODM>"""

    loader = LD.ODMLoader(OL.XMLODMLoader())
    loader.load_odm_string(xml_string)
    odm = loader.root()

Navigating the Object Tree
---------------------------

After loading, navigate the odmlib object hierarchy using standard
attribute access:

.. code-block:: python

    mdv = loader.MetaDataVersion()  # First MetaDataVersion (idx=0)

    # Iterate over item group definitions
    for igd in mdv.ItemGroupDef:
        print(f"Dataset: {igd.OID} - {igd.Name}")

    # Access a specific element
    study = loader.Study()
    print(study.OID)

Finding Elements by Attribute
------------------------------

Use :meth:`~odmlib.odm_element.ODMElement.find` to find the first
matching element:

.. code-block:: python

    # Find an ItemDef by OID
    item = mdv.find("ItemDef", "OID", "IT.AGE")
    if item:
        print(f"DataType: {item.DataType}")

    # Find an ItemGroupDef by Name
    dm = mdv.find("ItemGroupDef", "Name", "Demographics")

Use :meth:`~odmlib.odm_element.ODMElement.find_all` to get all matches:

.. code-block:: python

    # Find all items with DataType "text"
    text_items = mdv.find_all("ItemDef", "DataType", "text")

Use :meth:`~odmlib.odm_element.ODMElement.find_by` for multi-attribute search:

.. code-block:: python

    item = mdv.find_by("ItemDef", OID="IT.AGE", DataType="integer")

All three search only the **direct** children named in the first argument, not
the whole subtree: ``mdv.find("ItemDef", ...)`` looks at the MetaDataVersion's
``ItemDef`` list.

Matching by pattern or predicate
~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~

The value to match can also be a compiled regular expression or a callable:

.. code-block:: python

    import re

    # A pattern must match the whole value; an unset attribute never matches
    ae_items = mdv.find_all("ItemDef", "OID", re.compile(r"IT\.AE\..+"))
    item = mdv.find_by("ItemDef", Name=re.compile("^AE", re.I))

    # A predicate is called with the stored value (None when unset)
    long_items = mdv.find_all("ItemDef", "Length", lambda v: v is not None and v > 8)

Numbers are matched against their ``str()`` form. A plain string is still
compared exactly, so ``mdv.find("ItemDef", "OID", "IT.X.(A|B)")`` looks for that
literal OID.

.. versionadded:: 0.3.0
   Compiled patterns and callables as search values.

Reading Children in Document Order
----------------------------------

:meth:`~odmlib.odm_element.ODMElement.children` returns an element's child
elements in the order they are written to XML, optionally filtered by name.
Use it where ODM 2.0 lets two child types alternate -- an ``ItemGroupDef``'s
``ItemRef`` and ``ItemGroupRef``, for example -- because the per-type lists
cannot tell you how they interleave:

.. code-block:: python

    form = mdv.find("ItemGroupDef", "OID", "IG.DM")
    for child in form.children("ItemRef", "ItemGroupRef"):
        print(type(child).__name__, getattr(child, "ItemOID", None)
              or child.ItemGroupOID)

A loaded element keeps the order of its source document (new in v0.3.0).

Loading Multiple MetaDataVersions
-----------------------------------

By default, loaders return the first MetaDataVersion. Use the ``idx``
parameter to access others:

.. code-block:: python

    mdv_0 = loader.MetaDataVersion(idx=0)  # First version
    mdv_1 = loader.MetaDataVersion(idx=1)  # Second version

Reading ODM 2.0 Clinical Data
-----------------------------

An ODM 2.0 document's ``ClinicalData``, ``ReferenceData`` and ``Association`` load with
the rest of it, strictly: a defect in the clinical data fails the load (load with
``permissive()`` to inspect such a file). To load one on its own, use the loader
accessors:

.. code-block:: python

    import odmlib.loader as LD
    import odmlib.odm_loader as OL

    loader = LD.ODMLoader(OL.XMLODMLoader(model_package="odm_2_0"))
    loader.open_odm_document("data.xml")
    clinical = loader.ClinicalData(idx=0)      # also loader.ReferenceData(idx=0)

The ODM 2.0 shape is not ODM 1.3.2's:

- there is no ``FormData``: a ``StudyEventData`` holds ``ItemGroupData`` directly, and a
  form is the outermost ``ItemGroupData``;
- an ``ItemGroupData`` can hold nested ``ItemGroupData`` as well as ``ItemData``, in
  either order;
- values are ``Value`` child elements, ordered by ``SeqNum``, not an ``ItemData/@Value``
  attribute; an ``ItemData`` with ``IsNull="Yes"`` has none;
- ``AuditRecord``, ``Signature`` and ``Annotation`` follow the data children at every
  level, then ``Query``; there are no ``AuditRecords``/``Signatures``/``Annotations``
  containers.

``ClinicalData``, ``SubjectData``, ``StudyEventData`` and ``ItemGroupData`` iterate one
level down and are always truthy. Walk nested groups with ``children()``, which returns
them in document order:

.. code-block:: python

    def items(group):
        for child in group.children("ItemGroupData", "ItemData"):
            if type(child).__name__ == "ItemGroupData":
                yield from items(child)
            else:
                yield child

    for subject in clinical:                   # SubjectData
        for event in subject:                  # StudyEventData
            for form in event:                 # ItemGroupData
                for item in items(form):
                    values = [v._content for v in item.Value]
                    print(subject.SubjectKey, item.ItemOID, values or item.IsNull)

For a table, :func:`odmlib.dataframe.clinical_data_to_dataframe` gives one row per
``ItemGroupData`` of a given ItemGroupDef (see :doc:`interoperability`).

**Checking a data-only file.** A file that carries clinical data but not its metadata
leaves every ``ItemOID`` and ``ItemGroupOID`` unresolved. Check it with
``create_oid_checker("odm_2_0", extra_skip_attrs=oid_generator_config.ODM_20_DATA_ONLY_SKIP_ATTRS)``,
and give the business-rule checker the metadata with
``create_rule_checker("odm_2_0", metadata=metadata_root)``; see :doc:`validation`.

Loading JSON Documents
-----------------------

.. code-block:: python

    import odmlib.odm_loader as OL
    import odmlib.loader as LD

    loader = LD.ODMLoader(OL.JSONODMLoader(model_package="odm_1_3_2"))
    loader.open_odm_document("study.json")
    odm = loader.root()

A document loaded from JSON is the same object tree as one loaded from XML, with one
exception: the ODM 2.0 JSON representation keeps one array per element type, so where the
XSD lets two child types alternate (``ItemGroupDef``'s ``ItemRef``/``ItemGroupRef``,
``ItemGroupData``'s ``ItemData``/``ItemGroupData``, ...) their relative order is not
carried. The children come back grouped by type, in model order. Set ``OrderNumber`` on
``ItemRef`` and ``ItemGroupRef`` when the display order matters; see
:doc:`creating_documents`.

Converting Loaded Documents
----------------------------

After loading, convert the odmlib object back to other formats:

.. code-block:: python

    # Convert to XML string
    xml_str = odm.to_xml_string()

    # Convert to Python dict
    doc_dict = odm.to_dict()

    # Write to XML file
    odm.write_xml("output.xml")

    # Write to JSON file
    odm.write_json("output.json")

Loading Non-Conformant Documents
---------------------------------

If a document contains invalid or incomplete content, odmlib normally
rejects it at load time.  Use permissive mode to load it anyway for
inspection and repair:

.. code-block:: python

    from odmlib import permissive

    with permissive():
        loader.open_odm_document("broken.xml")
        odm = loader.root()

    # Fix issues in strict mode, then validate
    errors = odm.validate(collect_errors=True, max_errors=100)

See :doc:`permissive_loading` for the full guide including graduated
control, the ``ValidationMode`` flags, and the load-fix-validate
workflow.
