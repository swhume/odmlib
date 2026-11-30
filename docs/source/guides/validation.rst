Validating ODM Documents
=========================

odmlib provides several validation mechanisms for ODM documents.

Element Order Verification
--------------------------

ODM specifies the required order of child elements in XML.

.. note::

   ``write_xml()`` and ``to_xml()`` always emit children in the model
   declaration order defined in the model module (e.g.
   ``odmlib/odm_1_3_2/model.py``), regardless of the order in which you
   assigned the children on the instance. You **do not** need to call
   ``reorder_object()`` before serializing — the serializer drives the
   order from the metaclass-captured ``_elems``, which mirrors the
   schema content model.

The ``verify_order()`` / ``reorder_object()`` API is still useful when
you want to fail-fast on object construction order (e.g. so unit tests
catch a stale build script that assigns children out of order), or when
you mutate the in-memory ``__dict__`` ordering for some other reason.

odmlib can verify and fix element ordering:

.. code-block:: python

    import warnings
    from odmlib.exceptions import OdmlibElementOrderError

    # Check order (raises OdmlibElementOrderError if out of order)
    try:
        odm.verify_order()
        print("Element order is correct")
    except OdmlibElementOrderError as e:
        print(f"Order error: {e}")
        # Fix automatically (issues OdmlibWarning)
        with warnings.catch_warnings():
            warnings.simplefilter("ignore")
            odm.reorder_object()

Scope and limitations
~~~~~~~~~~~~~~~~~~~~~

``verify_order()`` is a method on :class:`~odmlib.odm_element.ODMElement`,
so it works on any odmlib model object — the ``ODM`` root, ``Study``,
``MetaDataVersion``, ``ItemGroupDef``, leaf elements, and so on. It
recurses through every ``ODMElement`` child and every entry of every
``ODMListObject`` list, so a single call on the odmlib root covers the
whole document.

It does **not** work on :class:`xml.etree.ElementTree.Element` — that
is the parsed XML representation, not an odmlib object. If you only
have an ElementTree, load it through
:class:`~odmlib.odm_loader.XMLODMLoader` (or
:class:`~odmlib.odm_loader.XMLDefineLoader` for Define-XML) first.

A few limitations to keep in mind:

- **Custom extensions must redeclare base children.** Each class's
  child-element ordering comes from the descriptors declared in its
  own class body, captured into ``_elems`` by ``ODMMeta``. If you
  subclass an existing model class to extend it, you must redeclare
  the base children in schema order — see
  ``odmlib/define_2_1/model.py`` for the canonical pattern (the
  ``ItemGroupDef`` extension assigns ``Description = ODM.ItemGroupDef.Description``
  etc. to lock in the order). If a base child is missing from the
  subclass body, ``verify_order()`` will treat it as unexpected.
- **Permissive mode can produce false positives.** When loading a
  non-conformant document with
  :class:`~odmlib.mode.ValidationMode.SKIP_TYPE` active, unknown
  attributes are accepted into the instance ``__dict__`` directly.
  Those keys are not in ``_elems`` and will trip ``verify_order()``.
  Run order verification only after you have cleaned up any
  unknown-attribute artefacts. See :doc:`permissive_loading` for the
  load-fix-validate workflow.
- **List-internal order is not checked.** ``verify_order()`` only
  checks the order of different *kinds* of child elements relative to
  each other (e.g., ``Description`` before ``ItemRef``). It does not
  check whether two ``ItemRef`` entries inside an ``ItemGroupDef``
  appear in the right order — ODM typically relies on ``OrderNumber``
  attributes for that, not list position.
- **Completeness is not checked.** ``verify_order()`` does not detect
  missing required children. Use
  :meth:`~odmlib.odm_element.ODMElement.verify_conformance` (Cerberus
  schema check) for that, or :meth:`~odmlib.odm_element.ODMElement.validate`
  to combine both.

Relationship to serialization
~~~~~~~~~~~~~~~~~~~~~~~~~~~~~

Different serializers handle child order differently:

- :meth:`~odmlib.odm_element.ODMElement.to_xml` /
  :meth:`~odmlib.odm_element.ODMElement.write_xml` emit children in
  ``_elems`` (model declaration) order regardless of ``__dict__``
  insertion order. **You do not need to run ``verify_order()`` /
  ``reorder_object()`` before XML serialization.**
- :meth:`~odmlib.odm_element.ODMElement.to_dict` /
  :meth:`~odmlib.odm_element.ODMElement.to_json` walk ``__dict__``
  directly, so they reflect whatever order the instance accumulated.
  If a stable, schema-aligned key order matters for downstream
  consumers of your JSON/dict output, run ``verify_order()`` (and
  ``reorder_object()`` if it fails) before calling them.

OID Uniqueness and Reference Integrity
---------------------------------------

odmlib can verify that all OIDs are unique and that all OID references
point to valid definitions:

Using the Dynamic OID Checker (recommended)
~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~

.. code-block:: python

    from odmlib import create_oid_checker

    # Create a dynamic checker for ODM 1.3.2
    checker = create_oid_checker("odm_1_3_2")

    # Verify OIDs (raises OdmlibOIDError on failure)
    is_valid = odm.verify_oids(checker)
    print(f"OIDs valid: {is_valid}")

    # Find unreferenced definitions (e.g., unused code lists)
    unreferenced = odm.unreferenced_oids(checker)
    for oid in unreferenced:
        print(f"Unreferenced: {oid}")

.. versionchanged:: 0.3.0
   The manual ``OIDRef`` classes in ``odmlib/<model>/rules/oid_ref.py``, deprecated
   since 0.2.0, were removed. Replace ``OIDRef()`` with
   ``create_oid_checker("<model_package>")``; it has the same interface and also
   supports collect mode.

Conformance Validation
-----------------------

Cerberus-based schema validation checks structural conformance:

.. code-block:: python

    import odmlib.odm_1_3_2.rules.metadata_schema as SC

    validator = SC.MetadataSchema()
    result = mdv.verify_conformance(validator)
    print(f"Conformance result: {result}")

Combined Validation with Error Collection
------------------------------------------

Use the ``validate()`` method to run all checks and collect every error
instead of failing on the first one. Element order is always checked; the OID,
conformance and business-rule layers run when you pass their checker:

.. code-block:: python

    from odmlib import create_oid_checker
    import odmlib.odm_1_3_2.rules.metadata_schema as SC

    checker = create_oid_checker("odm_1_3_2")
    validator = SC.MetadataSchema()

    errors = odm.validate(
        collect_errors=True,
        oid_checker=checker,
        conformance_checker=validator
    )

    if not errors:
        print("Document is valid")
    else:
        for err in errors:
            print(f"Error: {err}")

What "every error" means per layer
~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~

Each layer enumerates its own problems rather than stopping at the first:

* **Element order** — one :class:`~odmlib.exceptions.OdmlibElementOrderError`
  per misordered element. The walk continues into the children of a misordered
  element, so a single pass lists everything
  :meth:`~odmlib.odm_element.ODMElement.reorder_object` needs to fix.
* **OID** — one :class:`~odmlib.exceptions.OdmlibOIDError` per duplicate OID
  and per bad reference. Duplicates no longer abort the traversal, so the
  reference checks still run. On a duplicate the *first* definition is kept.
* **Conformance** — the bundled Cerberus result is expanded into one
  :class:`~odmlib.exceptions.OdmlibConformanceError` per failing field, each
  carrying a dotted ``field_path`` (e.g. ``"ItemGroupDef.0.Name"``) and the
  complete raw dict on ``cerberus_errors``.
* **Business rules** (``rule_checker=``) — one
  :class:`~odmlib.exceptions.OdmlibBusinessRuleError` per error finding; warning
  findings are issued as :class:`~odmlib.exceptions.OdmlibBusinessRuleWarning`
  rather than collected. See `Business Rules (opt-in)`_.

Because the number of errors is now unbounded, errors are best filtered by
type rather than accessed by index:

.. code-block:: python

    from odmlib import OdmlibOIDError

    oid_problems = [e for e in errors if isinstance(e, OdmlibOIDError)]

Capping the error list
~~~~~~~~~~~~~~~~~~~~~~

A badly broken document can produce thousands of errors.  ``max_errors`` stops
collection once the cap is reached and appends a final
:class:`~odmlib.exceptions.OdmlibErrorLimitError`, so the list holds at most
``max_errors + 1`` entries:

.. code-block:: python

    errors = odm.validate(collect_errors=True, oid_checker=checker,
                          max_errors=100)

    if errors and isinstance(errors[-1], OdmlibErrorLimitError):
        print("More problems remain — fix these and re-run")

The cap is enforced inside each layer, so validation genuinely stops early
rather than collecting everything and truncating the result.

Checker reuse
~~~~~~~~~~~~~

An OID checker accumulates every OID it sees, so it is single-use per
document.  Reusing one reports every OID as a duplicate.  Either build a fresh
checker per document, or call ``reset()``:

.. code-block:: python

    checker.reset()
    errors = other_odm.validate(collect_errors=True, oid_checker=checker)

``validate()`` emits an :class:`~odmlib.exceptions.OdmlibWarning` in collect
mode when it is handed a checker that still holds state.

.. note::

   A custom checker that does not implement the collecting protocol still
   works, but contributes at most **one** error for the whole OID layer.  Use
   :func:`~odmlib.oid_generator.create_oid_checker` to get full reporting.
   :func:`~odmlib.exceptions.is_collecting_checker` tells you which you have.

Only :class:`~odmlib.exceptions.OdmlibError` subclasses are collected.  Any
other exception — a bug in a custom checker, an ``AttributeError`` from a
malformed tree — propagates in both modes rather than being reported as a
document defect.

Collecting from ``verify_oids()`` directly
~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~

The OID layer can be run on its own with collection enabled:

.. code-block:: python

    from odmlib import ErrorCollector

    collector = ErrorCollector()
    with checker.collecting(collector):
        odm.verify_oids(checker)

    for err in collector.errors:
        print(err)

This pattern is particularly useful after permissive loading, where a
non-conformant document has been loaded with validation bypassed.  After
fixing known issues, use ``validate(collect_errors=True)`` to confirm all
problems have been resolved.  See :doc:`permissive_loading` for the
complete workflow.

Business Rules (opt-in)
-----------------------

Some rules are stated only in the specification prose, and some XSD constraints cannot
be represented by odmlib's descriptors (an ``xs:choice``, an exact count of children).
The business-rule checker covers them. It is opt-in: **loading never runs it**, and
``validate()`` runs it only when you pass ``rule_checker=``.

.. code-block:: python

    from odmlib import create_oid_checker, create_rule_checker

    checker = create_rule_checker("odm_2_0")      # or "define_2_1"

    # 1. collect every finding; raises nothing
    if not checker.check(odm):
        for finding in checker.findings:          # rule_id, severity, message, citation
            print(finding)                        # ... and element_path

    # 2. fail fast: raises OdmlibBusinessRuleError for the first error
    odm.verify_business_rules(checker)

    # 3. as the fourth layer of validate()
    errors = odm.validate(collect_errors=True,
                          oid_checker=create_oid_checker("odm_2_0"),
                          rule_checker=checker)

The ODM 2.0 rule set:

.. list-table::
   :header-rows: 1

   * - Rule
     - Element
     - Severity
     - Checks
   * - ODM20-M01
     - ItemGroupData
     - error
     - ``ItemGroupRepeatKey`` is present exactly when the ItemGroupDef's ``Repeating``
       is not ``No``. A row numbered by ``ItemGroupDataSeq`` needs no key.
   * - ODM20-M02
     - ItemData
     - error
     - no ``Value`` when ``IsNull="Yes"``
   * - ODM20-D001
     - AbsoluteTimingConstraint
     - error
     - exactly one of ``StudyEventGroupOID`` and ``StudyEventOID``
   * - ODM20-D105
     - TransitionTimingConstraint
     - warning
     - ``MethodOID`` is used: the spec forbids it together with ``TimepointTarget``,
       which the XSD requires
   * - ODM20-D107
     - TranslatedText
     - error / warning
     - ``Type`` is ``text/plain`` or ``application/xhtml+xml`` and agrees with the
       ``div`` markup
   * - ODM20-X01
     - FormalExpression
     - error
     - exactly one of ``Code`` and ``ExternalCodeLib`` (the XSD's ``xs:choice``)
   * - ODM20-X02
     - Association
     - error
     - exactly two ``KeySet`` children
   * - ODM20-SC01, SC02
     - SubClass, Class
     - error
     - ``ParentClass`` names the Class or another SubClass, and the hierarchy has no
       cycle

The Define-XML 2.1 rule set has the same SubClass checks, as ``DEF21-SC01`` and
``DEF21-SC02``. That is deliberate. odmlib checks the *content* of the model: what the
XSD cannot express, or what the spec states for an element and the metadata it refers
to. Published conformance rule sets, such as the 225 CDISC Define-XML 2.1 rules, and
checks on the file as written (line numbers, element order, undeclared content) belong
to tools built on odmlib, such as defineutils' ``defineconform``.

**Findings and skips.** ``check()`` fills ``checker.findings`` (also ``checker.errors``
and ``checker.warnings``) in document order and returns ``True`` when no finding is an
error. A rule that cannot be evaluated is not a finding: ODM20-M01 needs the
ItemGroupDef, so for a file with clinical data but no metadata it is recorded in
``checker.skipped``, with the reason. Supply the metadata to evaluate it:

.. code-block:: python

    checker = create_rule_checker("odm_2_0", metadata=metadata_odm)  # ODM, Study or MDV

**Options.** ``select=`` and ``ignore=`` take rule IDs (an unknown ID raises
:class:`~odmlib.exceptions.OdmlibTypeError`); ``warnings_as_errors=True`` makes warnings
count as errors. A checker keeps no state between runs, so one instance can check many
documents.

**Custom rules.** :class:`~odmlib.business_rules.BusinessRuleChecker` accepts any
sequence of :class:`~odmlib.business_rules.Rule` objects. A rule's ``check(element,
ctx)`` yields a message, a ``(severity, message)`` tuple, or a
:class:`~odmlib.business_rules.Skip`, and must read only ``element.__dict__`` so that it
never changes the tree:

.. code-block:: python

    from odmlib.business_rules import BusinessRuleChecker, Rule

    def odd_subject_keys(subject, ctx):
        if subject.__dict__["SubjectKey"].startswith("TEST"):
            yield f"test subject {subject.__dict__['SubjectKey']} in production data"

    rule = Rule("SPONSOR-1", "SubjectData", "error", "No test subjects",
                "Data management plan section 4.2", odd_subject_keys)
    BusinessRuleChecker([rule]).check(odm)

**Where the rules come from.** Most ODM 2.0 rules resolve a conflict between the
specification and its XSD. odmlib follows the XSD; ``ODM20_SPEC_ISSUES.md`` in the
odmlib repository records every conflict and how odmlib handles it.

XML Schema (XSD) Validation
---------------------------

Use :class:`~odmlib.odm_parser.ODMSchemaValidator` to validate an
ODM/Define-XML document against the official CDISC XSD bundled with
odmlib:

.. code-block:: python

    from odmlib.odm_parser import ODMSchemaValidator, ODMParser

    # ODM 1.3.2
    validator = ODMSchemaValidator(standard="odm", version="1.3.2")

    # ODM 2.0
    validator = ODMSchemaValidator(standard="odm", version="2.0")

    # Define-XML 2.0 / 2.1
    validator = ODMSchemaValidator(standard="define", version="2.1")

    # ARM 1.0 (Analysis Results Metadata) in a Define-XML 2.1 document
    validator = ODMSchemaValidator(standard="arm", version="1.0-define2.1")

    # Validate a file directly (raises OdmlibSchemaValidationError on failure)
    validator.validate_file("study.xml")

    # Or validate an already-parsed ElementTree (returns bool)
    tree = ODMParser("study.xml").parse_tree()
    is_valid = validator.validate_tree(tree)

Both ``standard`` and ``version`` are required; there is no default.

Validating ARM (Analysis Results Metadata)
~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~

ARM 1.0 is an extension embedded in a Define-XML document rather than a
standalone document type, so odmlib bundles two ARM schema sets — one per
Define-XML version:

.. list-table::
   :header-rows: 1

   * - ``(standard, version)``
     - Validates
   * - ``("arm", "1.0")``
     - ARM 1.0 inside a Define-XML **2.0** document (the CDISC original)
   * - ``("arm", "1.0-define2.1")``
     - ARM 1.0 inside a Define-XML **2.1** document

The two are **not** interchangeable: Define-XML 2.0 and 2.1 use different
``def:`` namespace URIs, so the wrong pairing rejects the document on the
first ``def:``-prefixed attribute it encounters. Use ``"1.0-define2.1"``
with :mod:`odmlib.arm_1_0`, which extends :mod:`odmlib.define_2_1`.

Both ARM schemas are supersets of their base Define-XML schema, so either
one also validates an ARM-free Define-XML document of the matching version.

For a custom or local XSD that is not bundled with odmlib, pass an
explicit ``xsd_file`` path:

.. code-block:: python

    validator = ODMSchemaValidator(xsd_file="/path/to/custom.xsd")

The supported ``(standard, version)`` combinations are listed in
:data:`odmlib.schema_manager._MAIN_SCHEMA`.

Understanding Error Types
--------------------------

odmlib uses a custom exception hierarchy:

.. list-table::
   :header-rows: 1

   * - Exception
     - When raised
   * - :exc:`~odmlib.exceptions.OdmlibError`
     - Base class for all odmlib errors
   * - :exc:`~odmlib.exceptions.OdmlibTypeError`
     - Type validation failure (wrong type assigned to attribute)
   * - :exc:`~odmlib.exceptions.OdmlibValidationError`
     - Value validation failure (invalid format, out of range)
   * - :exc:`~odmlib.exceptions.OdmlibRequiredAttributeError`
     - Required attribute missing during construction
   * - :exc:`~odmlib.exceptions.OdmlibElementOrderError`
     - Element order does not match ODM specification
   * - :exc:`~odmlib.exceptions.OdmlibOIDError`
     - OID uniqueness or ref/def integrity failure
   * - :exc:`~odmlib.exceptions.OdmlibBusinessRuleError`
     - A business rule failed (``.rule_id``, ``.citation``, ``.severity``)
   * - :exc:`~odmlib.exceptions.OdmlibLoaderStateError`
     - Loader used before document opened
   * - :exc:`~odmlib.exceptions.OdmlibNamespaceError`
     - Invalid namespace URI or unregistered prefix

Catch :exc:`~odmlib.exceptions.OdmlibError` to handle any odmlib failure, or one of
the classes above for a single kind.

.. versionchanged:: 0.3.0
   No odmlib exception inherits from ``ValueError`` or ``TypeError`` any more. In
   0.2.x the validation, loader-state and namespace errors were also ``ValueError``
   and ``OdmlibTypeError`` was also a ``TypeError``. Replace ``except ValueError``
   with ``except OdmlibValidationError`` (or a narrower class) and ``except
   TypeError`` with ``except OdmlibTypeError``.
