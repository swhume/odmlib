# Changelog

All notable changes to odmlib will be documented in this file.

The format is based on [Keep a Changelog](https://keepachangelog.com/en/1.1.0/),
and this project adheres to [Semantic Versioning](https://semver.org/spec/v2.0.0.html).

## [Unreleased]

Planned for 0.3.0. These changes make the ODM v2.0 model load real CRF metadata strictly
and faithfully, which `crfutils` (`crfrefs`, `crfmetrics`) depends on; they are items
O1–O9 of §4A of the crfutils plan. Every ODM v2.0 file found locally — the
DataExchange-ODM examples, the odmlib_examples data and a generated 14-form CRF, 24
in all — now loads in strict mode, keeps its child order, and re-serializes to a
document that validates against the bundled XSD. With 0.2.1, four of them failed to load.

### Fixed — schema-valid ODM 2.0 documents that failed a strict load

- **An empty `TranslatedText` loads.** `<TranslatedText xml:lang="en" Type="text/plain"/>`
  raised `OdmlibRequiredAttributeError: Missing required keyword argument _content`, though
  the XSD types the element as mixed content that may be empty. `Result_ODMv2.xml` alone
  has 148 of them. `_content` is now optional on `TranslatedText`, and for the same reason
  on `CheckValue`, `Code` and the fifteen text-only AdminData and signature elements
  (`UserName`, `Prefix`, `Suffix`, `FullName`, `GivenName`, `FamilyName`, `StreetName`,
  `HouseNumber`, `City`, `StateProv`, `Country`, `PostalCode`, `OtherText`, `Meaning`,
  `LegalReason`).
- **`AbsoluteTimingConstraint/@TimepointTarget` accepts the XSD's whole type.** The XSD
  allows any full or partial date, time or datetime (`2021-01-01`, `2021-01`, `09:00`,
  `2021-01-01T09:00:00Z`, or empty); odmlib accepted only the dash-placeholder form
  (`2021---15T-:05:-`), rejecting 14 of 18 values in the examples, including
  `SimpleTimingConstraints.xml`'s `2021-01-01`. It now uses the new `T.TimepointString`.
- **Whitespace is a value in a text-only element.** The XML loader dropped whitespace-only
  text, so `<CheckValue> </CheckValue>` lost its value (a space) and, with `_content`
  required, failed to load. Whitespace-only text is now kept for a class that models
  `_content` when the element has no child elements; before a child element it is still
  treated as indentation. This applies to every model `XMLODMLoader` loads (ODM 1.3.2,
  ODM 2.0, Dataset-XML and CT-XML).
- **`xsi:schemaLocation` no longer breaks a load.** It raised
  `OdmlibTypeError: ODM does not have a defined attribute schemaLocation`. The ODM 2.0
  `ODM` class gains `schemaLocation`, as in the ODM 1.3.2, Define-XML, CT and Dataset-XML
  models, so it round-trips (written as `xs:schemaLocation`). Any other `xsi:*` attribute
  that a class does not model — `xsi:noNamespaceSchemaLocation`, `xsi:type` — is now
  ignored on load in every model instead of raising; XML Schema allows them on any element.

### Fixed — interleaved children kept their types but lost their order

- **ODM 2.0 `ItemGroupDef` keeps the order of its `ItemGroupRef`/`ItemRef` children**, and
  `StudyEventGroupDef` (`StudyEventGroupRef`/`StudyEventRef`) and `WorkflowDef`
  (`Transition`/`Branching`) keep theirs. The XSD lets each pair alternate freely; odmlib
  stored them as two lists and wrote every member of the first before the second. Nothing
  was raised and the output stayed schema-valid, but for a form without OrderNumbers it
  **changed the question order**: `Demographics_RACE_check_all_that_apply.xml`'s three
  ItemRefs and nested race group reloaded group-first.

  The two lists are now views onto one ordered sequence (new module `odmlib.interleave`).
  A loaded element keeps its document order and writes it back unchanged; the per-type
  lists read, iterate and compare exactly as before. Read the combined order with the new
  `children()`:

  ```python
  igd.children("ItemRef", "ItemGroupRef")   # [ItemRef, ItemRef, ItemRef, ItemGroupRef, ItemRef]
  ```

  **Behaviour change for built documents:** a child appended to either list goes after
  every existing child, so an `ItemGroupDef` built by alternating appends is now written in
  that order. 0.2.x wrote all its ItemGroupRefs first. Both are XSD-valid. `insert()`
  places a child before the next child of its own type; `sort()`/`reverse()` reorder one
  type without changing the interleaving pattern. To reorder across types, clear both lists
  and append in the order you want. `verify_order()` and `validate()` accept the members of
  one group in either order. ODM 2.0 JSON keeps one array per type, so a JSON round trip
  writes the group in model order. The members are declared with the new `group=`
  argument of `ODMListObject`.

### Fixed — four ODM 2.0 references were never checked

- **`create_oid_checker("odm_2_0")` resolves `ItemRef/@UnitsItemOID` (→ `ItemDef`),
  `Organization/@PartOfOrganizationOID` (→ `Organization`), `ItemGroupDef/@ArchiveLocationID`
  and `SourceItem/@leafID` (→ `Leaf`).** The first two did not follow the naming convention
  and had no override; the last two were wired only to Define-XML's lower-case `leaf`. A
  dangling value in any of them was never reported. The ID-based pairs now list candidate
  classes in preference order, so Define-XML still resolves to `leaf`.

### Fixed — ODM 2.0 workflow and timing references were never checked

- **The eight workflow and timing references are now checked.** They were in
  `ODM_20_SKIP_ATTRS` because their targets were not known, so a dangling or mistyped
  value passed silently. The allowed targets come from the ODM v2.0 specification, as
  transcribed in the LinkML model of ODM v2.0 (cdisc-org/DataExchange-ODM-LinkML,
  `ODM.yaml`):

  | Attribute (element) | Must reference one of |
  |---|---|
  | `StartOID` (WorkflowStart), `EndOID` (WorkflowEnd) | StudyEventGroupDef, StudyEventDef, ItemGroupDef, ItemDef |
  | `SourceOID`, `TargetOID` (Transition) | the same four, or Branching |
  | `PredecessorOID`, `SuccessorOID` (RelativeTimingConstraint) | StudyEventGroupDef, StudyEventDef, ItemGroupDef, ItemDef |
  | `StructuralElementOID` (DurationTimingConstraint) | Study, Epoch, StudyEventGroupDef, StudyEventDef, ItemGroupDef, ItemDef |
  | `TargetTransitionOID` (TargetTransition, DefaultTransition) | Transition |

  `TargetTransitionOID` is an ordinary entry in `checker.ref_def`. The seven multi-target
  references are in a new `checker.ref_def_any_of` (`{attribute: (class, ...)}`), so
  `ref_def` values stay strings; `def_ref` lists them under each class they allow. A
  reference to the wrong kind of element reports "OID reference for attribute X must point
  at one of ...". For ODM 2.0 only `FileOID` and `PriorFileOID` are still skipped.

  **Behaviour change:** documents with bad workflow references now report errors. Among
  the DataExchange-ODM examples that adds exactly four: a dangling `SourceOID` in
  Columbia-Suicide_Severity_Scale_ODMv2.xml, dangling `EndOID`s in Timing_LZZT_Example_ODM.xml
  and Inclusion_Exclusion_Simple_Workflow.xml, and in the latter a `DefaultTransition`
  pointing at a StudyEventGroupDef instead of a Transition.

### Added — XHTML in ODM 2.0 `TranslatedText`

- **`TranslatedText.div` keeps an `xhtml:div` child instead of dropping it on load.** The
  div — and any text after it — is held as one markup string; text before it stays in
  `_content`. Both round-trip through XML and JSON:

  ```python
  TranslatedText(lang="en", Type="application/xhtml+xml",
                 div='<div xmlns="http://www.w3.org/1999/xhtml"><p>Systolic <b>BP</b></p></div>')
  ```

  The string declares its own XHTML namespace and is written back as a real subtree, so it
  does not depend on `NamespaceRegistry` state — the problem that withdrew the opaque `div`
  class tried in 0.2.1. Markup written without a namespace is placed in XHTML; anything
  that is not a single well-formed `div` raises `OdmlibValidationError`. Any other child
  element a `TranslatedText` cannot hold now raises an `OdmlibWarning` on load rather than
  vanishing silently. Implemented by the new `T.XHTMLDiv` descriptor and `odmlib.xhtml`.

### Added — `ODMElement.children()`

- **`children(*names)` returns an element's child elements in the order they are written to
  XML**, optionally filtered by name. It is the way to read an interleaved group in order,
  and works on every element of every model.

### Changed — type checks follow the XSD lexical spaces

These descriptors are shared by every model package, so the stricter checks apply to ODM
1.3.2, Define-XML, ARM, CT, Dataset-XML and Dataset-JSON as well as ODM 2.0. Each was
compared with xmlschema's validation of the matching XSD type over a generated corpus of
several thousand values (`tests/test_xsd_lexical_types.py`); they now agree exactly. A
value that now fails can still be loaded in permissive mode.

- **`T.OID`, `T.OIDRef` and `T.Name` reject the empty string** (`minLength 1` in the
  `oid`, `oidref` and `name` types). Three attributes the XSD types as free text, where
  `""` is valid, now use `T.String`: ODM 1.3.2 `MeasurementUnit/@Name`, ARM
  `ResultDisplay/@Name` and ODM 2.0 `Coding/@CommentOID`.
- **`T.ID` and `T.IDRef` require an NCName**, as `xs:ID`/`xs:IDREF` do: no leading digit,
  no spaces or colons. `AuditRecord(ID="1")` is now rejected.
- **`T.DateTimeString` follows `xs:dateTime`**: days that do not exist (`2021-02-30`) and
  the year 0000 are rejected; `24:00:00`, years beyond 9999 and surrounding whitespace are
  accepted; time-zone offsets are limited to ±14:00.
- **`T.Float` checks `xs:decimal`** before converting: `"1e3"`, `"nan"`, `"inf"` and
  `"1_000"` (all accepted by `float()`) are rejected, as are non-finite floats. It is used
  for `Rank` and ODM 2.0's `GeoPosition` coordinates, all `xs:decimal`.
- **`T.IncompleteDateTimeString`, `T.IncompleteDateString` and `T.IncompleteTimeString`
  accept their whole XSD unions** (`incompleteDatetime`, `incompleteDate`,
  `incompleteTime`) instead of only the dash-placeholder member. No bundled model uses them
  any longer.
- **`T.DurationDateTimeString` accepts surrounding whitespace on the `xs:duration` form**
  (`" P3D "`), which collapses whitespace.
- **ODM 2.0 only:** `OrderNumber` on `StudyEventRef`, `ItemGroupRef` and
  `StudyEventGroupRef` must be a positive integer (as on `ItemRef`), and
  `TranslatedText.lang` must be an `xs:language` code (new `T.Language`).

### Changed — upgrade notes

- **Reading an unset child can now return an empty element where it returned `None`.**
  With `_content` optional, `Code`, `UserName` and the other text-only classes can be
  auto-created when an unset child is read (`FormalExpression().Code`), like every other
  optional child. The empty element is not written to XML, JSON or `to_dict()`, so test
  what will be written — `"Code" in fe.to_dict()` — rather than `fe.Code is None`.
- **`ODM_XSD_ALIGNMENT.md`'s approximations for `StudyEventGroupDef` and `TranslatedText`
  are closed.** `FormalExpression`'s `xs:choice` is the one that remains.
- `tests/test_odm_2_0_xsd_alignment.py` also checks that every XSD element reachable from
  `Study` is reachable in the model from `ODM` (98 elements; 124 classes in all) and that no
  `_content` is required where the XSD allows empty text. New tests:
  `test_odm_2_0_load_fixes.py`, `test_interleaved_children.py`, `test_xsd_lexical_types.py`.

### Fixed — namespace prefixes left undeclared after `NamespaceRegistry.reset()`

- **A prefixed name no longer loses its `xmlns:` declaration when the registry lacks the
  prefix.** Declarations come from the registry (or a loaded document's snapshot), and a
  prefix used in the tree but missing there was skipped silently, so the output could not
  be re-parsed (`ParseError: unbound prefix`). Model packages register `xs` and `xlink` only
  when first imported and no loader registers them again, so after a `reset()` — which the
  README's build recipes and odmlib's own test fixture both call — these all wrote broken
  XML, in every model package:
  - `ODM.schemaLocation`;
  - `xlink:href` on Define-XML `leaf`, including a Define file loaded with
    `XMLDefineLoader` and written back;
  - `DefineBuilder` output.

  `set_odm_namespace_attributes()`, behind `to_xml_string()`, `to_element()` and
  `write_xml()`, now declares a missing prefix from the new
  `ns_registry.FIXED_PREFIX_URIS` when odmlib binds it to one URI in every model package:
  `xs`, `xlink`, `nciodm`, `data`, `arm`. Any other missing prefix — `def`, whose URI depends
  on the Define-XML version, or a custom extension prefix — is reported by an
  `OdmlibInteroperabilityWarning` naming it, rather than raised as an error; the output
  stays unparseable until it is registered. Output whose prefixes are all registered is
  byte-for-byte unchanged, and `reset()` itself behaves as before.
  `tests/test_namespace_fallback.py` covers each case and checks the table against every
  model's registrations. `test_define_builder.py::test_roundtrip_write_xml`, which checked
  only that the file was non-empty, now re-parses it.

### Changed — test suite and CI groundwork for 0.3.0

No library behaviour changes.

- **Python 3.14** is in the CI matrix and the package classifiers.
- **Coverage floor raised from 70% to 90%** (actual: 94%).
- **A new mypy CI job** checks for new type errors but does not gate merges. odmlib's known
  mypy errors (128) are listed in `scripts/mypy_baseline.txt`. The job runs
  `scripts/mypy_baseline.py` with mypy pinned to 2.4.1, and fails only when a change adds an
  error that is not on that list; one that no longer occurs is reported, and `--update`
  removes it. `[tool.mypy]` now excludes `odmlib/schemas/`, whose version-named directories
  stopped mypy before it checked anything.
- **A test module that fails to import now fails the run.** `--continue-on-collection-errors`
  is gone from the pytest options. It had hidden `test_property_based.py`'s `NameError`
  whenever hypothesis was missing; that module now skips via `pytest.importorskip`.
- **Tests no longer write into `tests/data/`.** Nine modules that rewrote tracked fixtures
  on every run now write to a temporary directory. A session fixture in `conftest.py` fails
  the run if any file under `tests/data/` is created, changed or deleted. Twelve generated
  outputs that no test read were removed from the repository.
- **Vendored ODM v2.0 fixtures.** `tests/data/odm_v2/` holds 25 ODM v2.0 documents (XML +
  JSON) from the odm-v2 skill: its templates, the specification's full examples and every
  valid DataExchange-ODM example. Twelve of them contain ClinicalData. Also there: a
  `MANIFEST.json` of hashes and provenance, a `PROVENANCE.md` with licences, and
  `ref_targets.json`, a spec-derived oracle for `create_oid_checker("odm_2_0")`.
  `scripts/sync_odm_v2_fixtures.py [--check]` maintains them.
  `tests/test_vendored_fixtures.py` checks their hashes and XSD validity, compares the OID
  checker with the oracle, and pins each file's known OID findings.
- **`test_odm_2_0_xsd_alignment.py` is ready for the ClinicalData layer.** Adjacent repeated
  refs (`Association`'s two `KeySet`s) merge into one list. Whether text content may be empty
  is now decided by xmlschema's lexical space, which correctly rejects an empty
  `DateTimeStamp`, `FlagValue` or `FlagType`. A new test requires `_content` wherever the
  XSD forbids empty text. Neither change alters today's results.
- Removed `odmlib/odmlib/schemas/`, a stray copy of 17 bundled XSDs that was never packaged.

### Upgrading to 0.3.0

0.3.0 removes what 0.2.0 and 0.2.1 deprecated (see the next two sections). Code that already
catches `OdmlibError` or one of its subclasses, and builds OID checkers with
`create_oid_checker()`, needs no change.

| Before (0.2.x) | After (0.3.0) |
|---|---|
| `except ValueError` around odmlib calls | `except OdmlibValidationError`, a narrower subclass, or `OdmlibError` |
| `except TypeError` around odmlib calls | `except OdmlibTypeError` |
| `except ValueError` for a loader-state or namespace error | `except OdmlibLoaderStateError` / `except OdmlibNamespaceError` |
| `from odmlib.odm_1_3_2.rules.oid_ref import OIDRef` and `OIDRef()` (also `define_2_0`, `define_2_1`) | `from odmlib import create_oid_checker` and `create_oid_checker("odm_1_3_2")` |
| `ODMBuilder.attach()` / `attach_to_current()` raise `TypeError` | they raise `OdmlibTypeError` |
| `ODMSchemaValidator()` without a schema raises `ValueError` | it raises `OdmlibTypeError` |
| Dataset-JSON raises `ValueError` or `json.JSONDecodeError` | `OdmlibValidationError` from `add_row()`; `OdmlibParsingError` when reading |
| `NamespaceRegistry().set_odm_namespace_attributes_string(s)` | remove the call: `to_xml_string()` declares its own namespaces |
| `odmlib.odm_2_0.valueset.ValueSet.value_set(attr)` | `odmlib.valueset.ValueSet.value_set(attr, version="odm_2_0")` |
| An integer attribute accepted `"1_0"`, non-ASCII digits or `True` | `OdmlibTypeError`; fix the value, or load with `permissive()` |
| `xml:lang` was unchecked outside ODM 2.0 | an invalid language code raises `OdmlibValidationError` in every model |
| An unmodelled attribute in a foreign namespace failed the load | it is ignored with an `OdmlibWarning` |
| `to_dict()` / `to_json()` wrote `"ItemRef": []` after an unset list was read | empty lists are omitted |
| An ODM 2.0 document's ClinicalData, ReferenceData and Association were dropped on load | they are loaded, and checked strictly; load with `permissive()` to relax the checks |
| `clinical_data_to_dataframe()` returned an empty DataFrame for ODM 2.0 | it returns the data |

### Removed — APIs deprecated in 0.2.x (breaking)

- **The `ValueError`/`TypeError` bases of odmlib's exceptions.** `OdmlibValidationError` and
  its subclasses (`OdmlibRequiredAttributeError`, `OdmlibOIDError`, `OdmlibConformanceError`,
  `OdmlibElementOrderError`, `OdmlibErrorLimitError`, `OdmlibSchemaValidationError`),
  `OdmlibLoaderStateError` and `OdmlibNamespaceError` no longer inherit from `ValueError`, and
  `OdmlibTypeError` no longer inherits from `TypeError`. Every odmlib exception now derives
  from `OdmlibError` alone, so `except ValueError` and `except TypeError` no longer catch them.
- **The manual `OIDRef` classes** (`odmlib.odm_1_3_2.rules.oid_ref`, `odmlib.define_2_0.rules.oid_ref`,
  `odmlib.define_2_1.rules.oid_ref`), deprecated in 0.2.0. `create_oid_checker()` has the same
  interface and also supports collect mode. Their `ref_def` tables are frozen in
  `tests/test_oid_generator.py`, which checks that the dynamic checker honours every entry
  except two where the manual ODM 1.3.2 table was wrong:
  - `ArchiveLayoutOID → ArchiveLayout` could never match: the attribute belongs to
    `FormData/ArchiveLayoutRef`, which odmlib does not model.
  - `SignatureOID → Signature` pointed at an element that has no OID. The dynamic checker maps
    it to `SignatureDef`, as the ODM 1.3.2 schema does.

  The `rules` packages and their `metadata_schema` modules remain.
- **`NamespaceRegistry.set_odm_namespace_attributes_string()`**, deprecated in 0.2.1. It was a
  no-op on anything `to_xml_string()` produces.
- **`odmlib.odm_2_0.valueset`**, a deprecated pass-through to `odmlib.valueset` that nothing
  imported.

### Changed — the last builtin exceptions became odmlib exceptions (breaking)

- `ODMBuilder.attach()` and `attach_to_current()` raise `OdmlibTypeError` (was `TypeError`).
- `ODMSchemaValidator()` with neither `xsd_file` nor both `standard` and `version` raises
  `OdmlibTypeError` (was `ValueError`). Its advice is now on `.hint`, as on other odmlib errors.
- Dataset-JSON: `DatasetJSON.add_row()` with the wrong number of values raises
  `OdmlibValidationError` (was `ValueError`). `read_ndjson()` on an empty file raises
  `OdmlibParsingError` (was `ValueError`). So do `from_json()`, `read_json()` and
  `read_ndjson()` on malformed JSON (was `json.JSONDecodeError`), with the decode error chained
  as `__cause__`; for NDJSON the message names the line.
- `dataframe_to_items()` still skips, with a warning, any row whose element cannot be
  constructed. It now catches `OdmlibError` (and `AttributeError`) to do so.
- `xhtml.py` keeps its internal `ValueError`. Its callers catch it and raise
  `OdmlibValidationError` or `OdmlibSerializationError`, so it never reaches user code.
- New `tests/test_exception_contract.py` scans the package and fails on any
  `raise ValueError`/`raise TypeError` outside `xhtml.py`. `tests/test_exceptions.py` now pins
  the new contract: no odmlib exception is a `ValueError` or `TypeError`.

### Added — core machinery (0.3.0 plan, P2)

- **`T.SELF`** lets a class declare a child of its own type
  (`ItemGroupData = T.ODMListObject(element_class=T.SELF)`). `ODMMeta` resolves it once the
  class exists. ODM 2.0 `ItemGroupData` needs it (P4).
- **`find`, `find_all` and `find_by` accept a compiled pattern or a predicate.** A
  `re.Pattern` must match the whole value (`str()` of it), and an unset attribute never
  matches. A callable is called with the stored value (`None` when unset). Plain values are
  still compared with `==`, so regex metacharacters in a string mean nothing. The docs now
  say these methods search direct children, not the subtree.
- **A PyInstaller hook (issue #37).** `odmlib.__pyinstaller`, registered through the
  `pyinstaller40` entry point, collects `valuesets.json`, the bundled XSDs, and every
  odmlib module (the loaders import models by name). A plain `pyinstaller app.py` now
  works. A new CI job freezes `tests/pyinstaller/smoke.py` and runs it.
- **`register_namespaces()` and `AUXILIARY_NAMESPACES` on every XML model package.**
  They (re-)register the model's prefixes other than its default.

### Changed — stricter, schema-aligned checks (0.3.0 plan, P2)

Every value these reject was already invalid against the XSD, and `permissive()` still
loads it.

- **`T.Integer` (and `PositiveInteger`, `NonNegativeInteger`) checks the `xs:integer`
  lexical form**: an optional sign and ASCII digits, surrounding whitespace ignored. `int()`
  also accepted `"1_0"` and non-ASCII digits, and `bool` slipped through as an `int`
  subclass. xmlschema 4.3 accepts those same strings as `xs:integer` because it uses
  `int()`. odmlib follows XSD Part 2 §3.3.13, and `test_xsd_lexical_types.py` records the
  disagreement.
- **`xml:lang` is an `xs:language` code in every model.** ODM 1.3.2, Define-XML 2.0/2.1,
  ARM and CT-XML used a plain string. ODM 1.3.2 `Presentation` now writes
  `xml:lang` rather than an unprefixed `lang`, which its schema rejects.
- **Floats are written as `xs:decimal`**, with no exponent: `Rank=1e-07` is written as
  `0.0000001`, not `1e-07`. JSON keeps numbers.
- **`DefineBuilder` no longer truncates** a fractional value in an integer column. It used
  to turn `3.7` into `3` silently; it now raises `OdmlibValidationError`. An integral float
  (`8.0`) still converts. Strings must be `xs:integer`, and `bool` is rejected.
- **A descriptor class assigned where an instance belongs** (`Context = T.String`) raises
  `OdmlibTypeError` when the model class is created, with the hint "did you mean
  T.String()?". ARM `ProgrammingCode.Context` was the one such field: it sat outside
  `_attrs` and was never validated.
- **A namespaced attribute sets a field only in the field's own namespace.** The XML
  loaders used to reduce `{uri}name` to `name`, so a foreign `v:Context` overwrote an
  element's own `Context`, and an `xsi:type` could overwrite an unqualified `type`. Such an
  attribute is now ignored, with an `OdmlibWarning` (unmodelled `xsi:*` attributes are still
  ignored silently). A field's namespace is resolved from its own model, so a Define-XML 2.1
  document's `def:` attributes still load after a 2.0 file has rebound `def`.
- **`to_dict()` and `to_json()` omit empty lists**, as they already omitted unset single
  children. The Cerberus conformance suites pass unchanged.
- **ODM 2.0 examples use `Type="application/xhtml+xml"`** for marked-up `TranslatedText`:
  the spec allows only that and `text/plain`, not `text/html`. The model still accepts any
  value the XSD does.

### Fixed — namespace and loader defects (0.3.0 plan, P2)

- **JSON loaders register their model's namespaces.** After `NamespaceRegistry.reset()`, ODM
  2.0 loaded from JSON was written with `xmlns=".../odm/v1.3"`, and Define-XML 2.1 from JSON
  wrote `def:` undeclared. The JSON loaders now register the model's default and auxiliary
  prefixes when a document is opened, as the XML loaders register theirs.
- **XML loaders register their model's auxiliary prefixes.** CT-XML loaded with
  `XMLODMLoader` after a reset failed on `nciodm:` children, and so did Define-XML loaded
  through the ODM loader on `def:`.
- **Opening a second document no longer changes how the first is read.** Child lookups read
  the process-wide registry when an element was *loaded*, not when the document was
  *opened*. Opening a Define-XML 2.0 file therefore emptied an open 2.1 document's `leaf`,
  `ValueListDef` and `WhereClauseDef` lists, and opening an ODM 2.0 file made
  `MetaDataVersion()` on an open ODM 1.3.2 one fail with `IndexError`. The loaders and the
  parser now resolve against the namespaces captured when the document was opened.
- **An unknown child prefix raises `OdmlibParsingError`**, naming the prefix, instead of
  ElementTree's bare `SyntaxError`.
- **`Borg.reset()` resets the registry.** `reset()` rebound the dictionaries on whichever
  class it was called through, so `NamespaceRegistry.reset()` gave the subclass a private
  copy that `Borg.reset()` could no longer clear.
- **The Define-XML and ARM loaders keep whitespace-only text** (`<CheckValue> </CheckValue>`),
  as `XMLODMLoader` already did.
- **Resources are located without guesswork.** `schema_manager` dropped an
  `importlib.resources` lookup that could never succeed: it asked for the package
  `odmlib.schemas.odm.1.3.2`. Had it worked, it would have returned a path from an
  `as_file()` context that had already closed. `valueset.py` reads `valuesets.json` through
  `importlib.resources`.
- `Coding.CommentOID` (ODM 2.0) documents its two typings: free text in the XSD, a
  `CommentDef` reference in the spec. odmlib loads any value, and the OID checker applies
  the spec. A test pins both.
- mypy's known-error baseline shrank from 128 to 113. `ODMElement` now declares the
  attributes `ODMMeta` builds, so type checkers see them.

### Added — true JSON round-trip tests (0.3.0 plan, P3)

- **`tests/test_json_roundtrip.py`** runs 25 documents through five legs, comparing for
  exact equality: Define-XML 2.0/2.1, ARM, CT-XML, ODM 1.3.2, ODM 2.0, and the 13 vendored
  ODM v2.0 metadata documents. The vendored ClinicalData documents join in P4.

  | Leg | Path | Comparison |
  |---|---|---|
  | A | XML -> object -> XML | canonically equal, no reordering |
  | B | XML -> object -> JSON file -> JSON loader -> object -> XML | canonically equal |
  | C | JSON -> object -> JSON | equal dicts |
  | D | the XML-loaded tree vs the JSON-loaded one | equal `to_dict()` |
  | E | `to_dict()` vs the vendored ODM v2.0 JSON | equal |

  Every leg starts from a reset namespace registry.
- **`tests/_roundtrip.py`** holds the fixtures, the legs and the normalizer. The normalizer
  is the complete list of differences the tests forgive:
  - N1, comments and processing instructions;
  - N2, indentation (also inside an element whose class models no text);
  - N3, prefixes compared by namespace URI;
  - N4, in leg B only, interleaved group members sorted into model order (the spec's
    JSON cannot carry that order);
  - N5, integer and decimal attributes compared by value.

  Any other difference fails the test.
- **`tests/data/ct-1-1-1-sample.xml`**, a small hand-written CT-XML 1.1.1 document. It
  validates against the CT 1.1.1 XSD, and its terms are illustrative, not CDISC
  terminology.

### Fixed — found by the round-trip tests (0.3.0 plan, P3)

- **CT-XML 1.1.1 terminology elements are written in the `nciodm` namespace.**
  `CDISCSynonym`, `CDISCDefinition`, `CDISCSubmissionValue` and `PreferredTerm` were loaded
  correctly but written in the ODM namespace, so every CT document odmlib wrote was
  schema-invalid. A new test checks that, in every model, a child element is written in
  the namespace it is read from.

### Known limitation — Define-XML `def:ValueListRef` before `def:Origin`

- The ODM 1.3.2 schema repeats Define-XML's ItemDef extension group without bound, so
  `def:ValueListRef` may come before `def:Origin`. odmlib writes children in model order,
  `Origin` first, as the Define-XML 2.1 examples do. The output is valid, but a document in
  the other order is not written back byte-for-byte: `define-360i.xml` has 11 such ItemDefs.
  The round-trip tests list it in `KNOWN_REORDERINGS`, which fails if the document stops
  needing the entry. Preserving the order would mean extending the interleave mechanism to
  single-valued members.

### Added — ODM v2.0 ClinicalData, ReferenceData and Association (0.3.0 plan, P4)

- **The ODM 2.0 model now covers the whole XSD: 149 elements, 149 classes.** It has 24 new
  classes, designed from `ODM-clinicaldata.xsd`, `ODM-referencedata.xsd` and
  `ODM-foundation.xsd`:
  - the data: `ClinicalData`, `SubjectData`, `StudyEventData`, `ItemGroupData`, `ItemData`
    and `Value`;
  - the audit trail and signatures: `AuditRecord`, `UserRef`, `DateTimeStamp`,
    `ReasonForChange`, `SourceID`, `Signature` and `SignatureRef`;
  - annotations: `Annotation`, `Comment`, `Flag`, `FlagValue` and `FlagType`;
  - `Query`, `InvestigatorRef`, `SiteRef`, `ReferenceData`, `KeySet` and `Association`.

  `ODM` gains `ReferenceData`, `ClinicalData` and `Association`, and `Location` gains
  `Query`. Before 0.3.0 all of these were dropped on load, without a warning.
- **ODM 2.0 shapes, not ODM 1.3.2 ones.** There is no `FormData`: a `StudyEventData` holds
  `ItemGroupData` directly. Values are `Value` child elements, ordered by `SeqNum`, not an
  `ItemData/@Value` attribute. `AuditRecord`, `Signature` and `Annotation` follow the data
  children, then `Query`, with no `AuditRecords`/`Signatures`/`Annotations` containers.
  `AuditRecord/@UsedMethod` replaces `UsedImputationMethod`, a `Comment` holds
  `TranslatedText`, and `KeySet` has `MetaDataVersionOID` instead of the form attributes.
- **Nested, interleaved item groups.** `ItemGroupData` contains `ItemGroupData`
  (`T.SELF`), and its nested groups and `ItemData` share one order, as the XSD's repeating
  `ItemGroupDataGroup` allows. A loaded document is written back in its own order. Read
  the combined sequence with `igd.children("ItemGroupData", "ItemData")`. ODM 2.0 JSON
  keeps one array per type, so a JSON round trip does not carry the interleaving.
- **Containers.** `ClinicalData`, `SubjectData`, `StudyEventData` and `ItemGroupData`
  iterate one level down (to `SubjectData`, `StudyEventData`, `ItemGroupData` and
  `ItemData`) and support `len()` and indexing. They are always truthy, so a
  `ClinicalData` that holds only top-level `ItemGroupData` is not mistaken for an empty one.
- **12 new value sets** (`odmlib/data/valuesets.json`), from `ODM-enumerations.xsd`:
  `TransactionType` on `SubjectData`, `StudyEventData`, `ItemGroupData`, `ItemData` and
  `Annotation`; `ItemData.IsNull`; `AuditRecord.EditPoint` and `UsedMethod`;
  `Comment.SponsorOrSite`; and `Query.Source`, `Type` and `State`. The text of
  `DateTimeStamp` (`xs:dateTime`), `FlagValue` and `FlagType` is required, as the XSD
  forbids it empty.
- **Loader accessors.** `ODMLoader.ClinicalData(idx=0)` and `ODMLoader.ReferenceData(idx=0)`
  load one element and bind the document's namespaces to it. They call the new
  `load_clinicaldata()` / `load_referencedata()` on `XMLODMLoader` and `JSONODMLoader`, so
  they also work for ODM 1.3.2 and Dataset-XML 1.0.1. They are not on the `DocumentLoader`
  interface, so third-party loaders are unaffected. A loader without them (Define-XML, ARM)
  raises `OdmlibTypeError`, and an index the document does not have raises `IndexError`.
- **OID checking.** The ClinicalData references (`UserOID`, `LocationOID`, `SignatureOID`,
  `ItemOID`, `ItemGroupOID`, `StudyEventOID`, `StudyOID`, `MetaDataVersionOID` and
  `CodeListOID`) resolve by the naming convention. `Query` joins `ODM_20_SKIP_ELEMS`: a
  Query's OID must still be unique, but it is never reported as unreferenced. The new
  `oid_generator_config.ODM_20_DATA_ONLY_SKIP_ATTRS` is for a file that carries clinical
  data without its metadata:
  `create_oid_checker("odm_2_0", extra_skip_attrs=ODM_20_DATA_ONLY_SKIP_ATTRS)`.
  References into AdminData are still checked.
- **`clinical_data_to_dataframe()` supports ODM 2.0.** It returned an empty DataFrame for
  ODM 2.0, with no error, because it looked for `FormData`. It now walks `ItemGroupData` at
  the ClinicalData level (`SubjectKey` is `None`) and under `SubjectData` →
  `StudyEventData`, into nested groups. Each matching group is one row. Several `Value`s
  give a list ordered by `SeqNum`; `IsNull="Yes"` gives `None`. The walk no longer
  creates empty child lists in the tree it reads (ODM 1.3.2 too).

### Changed — tests and stubs for the data layer (0.3.0 plan, P4)

- **The XSD alignment guard's allowlists are empty.** `tests/test_odm_2_0_xsd_alignment.py`
  no longer lists missing classes, model/XSD divergences, missing stub classes or stub
  field mismatches. The new `test_every_xsd_element_is_reachable_from_odm` pins 149 = 149.
- **`odmlib/odm_2_0/model.pyi`** has the 24 new classes. It also gained six classes it was
  missing (`Definition`, `Prompt`, `CRFCompletionInstructions`, `ImplementationNotes`,
  `CDISCNotes` and `WhereClauseRef`), and fields missing from `CodeListItem`,
  `ItemGroupDef`, `ItemRef`, `MethodDef`, `Study` and `StudyEventDef`. The container
  methods no longer trip mypy, so the baseline shrank from 113 to 111 errors.
- **The round-trip tests cover the 12 vendored ODM 2.0 ClinicalData documents**, through
  all five legs. Their JSON came from odm-v2's converter, so leg E is an independent check
  of the data layer. All 12 pass with no new normalization.
- **The OID oracle (`ref_targets.json`) agrees with `create_oid_checker("odm_2_0")`
  exactly.** The vendored fixtures' pinned OID findings now include their ClinicalData.
  Three are new, all upstream content errors: in Columbia, an `ItemGroupData` names an
  ItemDef; in Matrix_CRF, `IT.FAMILY_RELATIONSHIP` has no ItemDef; in CDASH_MH, `SE.001`
  has no StudyEventDef.
- **`tests/test_odm_2_0_clinical_data.py`** builds a document that uses every new class.
  Each class validates against the XSD on its own and round-trips through XML and JSON.
  The module also covers the interleaving, hand-built ReferenceData and Association
  (no fixture has either), the containers and the loader accessors.

### Added — opt-in business-rule checker (0.3.0 plan, P5)

- **`odmlib.business_rules`** checks spec rules the XSD cannot express. A
  `BusinessRuleChecker` runs a set of `Rule`s over a tree:
  - `checker.check(root)` collects every finding into `checker.findings` (also `.errors`,
    `.warnings`) and returns `True` when none is an error;
  - `root.verify_business_rules(checker)` raises the first error;
  - `root.validate(..., rule_checker=checker)` runs the rules as a fourth layer.

  `create_rule_checker("odm_2_0", select=None, ignore=None, metadata=None,
  warnings_as_errors=False)` builds one. Both are exported from `odmlib`. Loading never
  runs the rules, and `validate()` without `rule_checker` behaves as before.
- **The ODM v2.0 rule set** (`odmlib/odm_2_0/rules/business_rules.py`) has 9 rules:
  - ODM20-M01: `ItemGroupRepeatKey` iff the ItemGroupDef repeats;
  - ODM20-M02: no `Value` when `IsNull="Yes"`;
  - ODM20-D001: one of `StudyEventGroupOID`/`StudyEventOID`;
  - ODM20-D105 (warning): `MethodOID` together with the required `TimepointTarget`;
  - ODM20-D107: `TranslatedText/@Type` and `div` agree;
  - ODM20-X01: one of `Code`/`ExternalCodeLib`;
  - ODM20-X02: exactly two `KeySet`s;
  - ODM20-SC01/SC02: a consistent, acyclic `SubClass/@ParentClass` hierarchy.

  M01 needs metadata. For a ClinicalData-only file, pass `metadata=` (an `ODM`, `Study` or
  `MetaDataVersion`). Without metadata the rule is skipped and listed in
  `checker.skipped`, not reported.
- **New exceptions:** `OdmlibBusinessRuleError(OdmlibValidationError)` and
  `OdmlibBusinessRuleWarning(OdmlibWarning)`. Each carries `rule_id`, `citation`,
  `severity` and `element_path`.
- **`ODM20_SPEC_ISSUES.md`** records how odmlib handles every spec/XSD conflict and
  omission in the odm-v2 findings (42 + 9), and M01–M05. It also covers odmlib's
  deliberate choices and the errors in the vendored example content. One new finding:
  the spec's example `TimepointTarget="-----T09"` is rejected by the XSD, and so by
  odmlib.
- **Tests:** `tests/test_odm_2_0_business_rules.py`. Two DataExchange-ODM examples
  (Columbia, Matrix_CRF) omit repeat keys on `Repeating="Static"` groups: 27 M01
  findings, pinned in `KNOWN_RULE_FINDINGS`. Every other vendored document and the P4
  hand-built document have no findings.

### Added — the SubClass hierarchy, lossless and checkable (0.3.0 plan, P6.1)

- **The model stays flat, as the XSD is.** `SubClass` is an empty element in both the
  Define-XML 2.1 and ODM 2.0 XSDs. A multi-level hierarchy (BASIC DATA STRUCTURE →
  TIME-TO-EVENT → MEDICAL DEVICE TIME-TO-EVENT) is flat SubClasses linked by
  `ParentClass`.
- **Helpers on both models:**
  - `Class.subclass_tree()` returns the hierarchy as nested dicts of names;
  - `SubClass.parent_chain(klass)` returns `[subclass, parent, ..., Class]`.

  Both raise `OdmlibValidationError` for a duplicate SubClass name, a `ParentClass` that
  names neither the Class nor a SubClass, or a cycle. They live in the new
  `odmlib.subclass_hierarchy`.
- **Define-XML 2.1 business rules**, on the P5 engine
  (`create_rule_checker("define_2_1")`):
  - DEF21-SC01: `ParentClass` names the Class or another of its SubClasses;
  - DEF21-SC02: the links contain no cycle.

  ODM20-SC01/02 now share their cycle check with the helpers.
- **Define-XML 2.1 value sets** for `Class.Name`, `SubClass.Name` and
  `SubClass.ParentClass`, from the XSD's `ItemGroupClass`, `ItemGroupSubClass` and
  `ItemGroupClassSubClass`. They are open: the CT terms are documented, and a newer term
  is not rejected on load. These three were plain strings. The inert `define_2_1`
  `ItemGroupDef.Class` key, which described the Define-XML 2.0 attribute, is gone.
- **`DefineFlattener` writes a `subclasses` extension dataset** (ItemGroupOID,
  OrderNumber, Name, ParentClass), so `flatten_all()` returns **14** datasets (was 13).
  `DefineBuilder` rebuilds every SubClass from it, with `ParentClass` and in order. Before,
  only the first SubClass's Name survived, as the `SubClassName` column, which is kept.
  Without the dataset, `DefineBuilder` behaves as before. A `subclasses` row for an
  ItemGroupDef with no `ClassName` raises `OdmlibValidationError`.
- **Tests:** `tests/test_subclass_hierarchy.py` covers 2- and 3-level hierarchies through
  XML, JSON and flatten/build round trips, all XSD-valid, plus each rule, the helpers and
  the value sets. The `test_itemGroupDef_define21.py` fixture no longer uses
  "SUBFINDINGS", which is not a CT term.

### Added — CDASHIG in ODM 2.0 `Standard/@Name` (0.3.0 plan, P6.2)

- `Standard(Name="CDASHIG")` builds, loads and round-trips. It was added to odmlib's value
  set only (decision D2). The bundled XSD stays the official one and its `StandardName`
  enumeration is closed, so `ODMSchemaValidator` still rejects the document. This is
  odmlib's one deliberate departure from the ODM 2.0 XSD. It is allowlisted in the
  alignment guard, and recorded in the `Standard` docstring and `ODM20_SPEC_ISSUES.md`.
  `tests/test_odm_2_0_cdashig.py` pins both sides.

### Added — ODMBuilder for ODM 2.0 metadata, and builder fixes (0.3.0 plan, P6.3)

- **New methods, for `odm_2_0` only** (decision D8). Under ODM 1.3.2 or Define-XML they
  raise `RuntimeError`.
  - `add_standard`, `add_comment_def`, `add_leaf`, `add_where_clause_def`,
    `add_value_list_def`, `add_nested_item_group_ref`;
  - `with_document_ref` (with optional PDF page references), `with_value_list_ref`,
    `with_where_clause_ref`, `with_coding`, `with_origin` (on an ItemRef or ItemGroupDef:
    ODM 2.0 has no `ItemDef/Origin`), `with_prompt`, `with_definition` and
    `with_completion_instructions`.

  `add_item_ref` now appends to the most recent ItemGroupDef **or ValueListDef**.
  `current` gains `value_list_def` and `item_ref`.
- **Fixes:**
  - Under `odm_2_0`, `add_code_list` raised `AttributeError` for an item with no
    `Decode`, because ODM 2.0 has no EnumeratedItem. Such an item is now a CodeListItem
    with no Decode. Items also accept `"Coding"`.
  - `attach_to_current` now tries the most recently added element first. It used a fixed
    order, so after `add_study_event_def()` then `add_item_group_def()` an element both
    accept went to the StudyEventDef.
  - The ODM 1.3.2-only methods' error under `odm_2_0` named FormDef whatever the method
    was. It now names the right replacement, e.g. `ItemRef/@UnitsItemOID` for
    `add_measurement_unit`.
  - **`build()` puts every element's children in model order.** Calling, say,
    `add_item_def()` before `add_item_group_def()` gave a document whose `validate()`
    reported `OdmlibElementOrderError` (ODM 1.3.2 and 2.0).
- **Not changed:** the builder still does not check OIDs. Duplicate and dangling
  references are reported by `validate(oid_checker=...)`; tests pin this.
- **Docs and skill:**
  - a new guide, `docs/source/guides/builder.rst`, covers both models;
  - `creating_documents.rst` showed builder methods that do not exist;
  - a ninth skill example, `examples/build_odm_v2.py`, builds an ODM 2.0 CRF and
    validates it (order, OIDs, business rules, XSD).
- **Tests:** `tests/test_builder.py` adds an XSD-valid ODM 2.0 document that uses every
  new method and passes the OID and rule checks, plus the model guards, prerequisite
  errors, the fixes, calls in any order, scope resets and OID collisions.

### Changed — documentation and the Claude Code skill for 0.3.0 (0.3.0 plan, P7.1, P7.2)

- **The skill documents odmlib 0.3.0 and later.** Its version notes for 0.2.x are gone,
  and the capability check tests for `verify_business_rules`.
  - **New coverage:** ODM 2.0 ClinicalData, ReferenceData and Association, and the
    `loader.ClinicalData()`/`ReferenceData()` accessors; the business-rule checker
    (`references/validation.md` and `api-reference.md`); `find*` patterns and
    predicates; the SubClass hierarchy helpers; the 14 `DefineFlattener` datasets; the
    ODMBuilder's ODM 2.0 methods.
  - **Corrected:**
    - ODM 2.0 is no longer called a draft standard; odmlib's model is what is marked Draft;
    - the ODM 2.0 form description: a form is an `ItemGroupDef Type="Form"` referenced from
      `StudyEventDef`;
    - removed the `OIDRef` notes and the 0.2.x `ValueError`/`TypeError` exception bases;
    - `DefineBuilder` rebuilds Define-XML from datasets rather than "assembling" it.
  - **Spec conflicts:** the skill points to the odm-v2 skill's `reference/discrepancies.md`
    for values the spec allows but odmlib rejects.
  - `tests/test_skill_contract.py` pins the new signatures: `verify_business_rules`,
    `create_rule_checker`, `BusinessRuleChecker`, the ClinicalData accessors, the SubClass
    helpers and the ODM 2.0 builder methods. It also checks the four new top-level
    exports.
- **Guides:**
  - "Reading ODM 2.0 Clinical Data" (`reading_documents`) and "Creating ODM 2.0 Clinical
    Data" (`creating_documents`);
  - "Business Rules (opt-in)" (`validation`);
  - JSON round trips and the advice to set `OrderNumber` on interleaved refs
    (`creating_documents`, `reading_documents`);
  - a PyInstaller note (`getting_started`);
  - ODM 2.0 wording, forms and clinical data in `model_reference`. The builder guide came
    with P6.3.
- **README:** a business-rules section; the ODM 2.0 builder methods; Known Limitations
  says `FormalExpression` and `Association` are covered by rules ODM20-X01/X02, and to
  set `OrderNumber` for JSON. ODM 2.0 stays **Draft** in the supported-standards table,
  which now says that the status is odmlib's model, not the standard.
- **CLAUDE.md:** ODM 2.0 wording, OID checker notes, Known Limitations (the
  `RangeCheck` choice, JSON interleaving, builder scope, spec vs XSD), and the gate-2
  test.
- **`ODM_XSD_ALIGNMENT.md`:** closure notes. The data layer is modelled; the `xs:choice`
  waiver is now checked by ODM20-X01; `xhtml:div` and the namespace core defects are
  resolved; the carry-over classes were removed; string-sniffed OID detection is
  deferred to v0.4.0.

### Added — acceptance gate 2: one document with every ODM 2.0 element

- `tests/test_odm_2_0_all_elements.py` builds one ODM 2.0 document in which each of the
  149 model classes occurs. It checks that the document validates against the bundled
  XSD, round-trips through XML (byte for byte) and JSON, and passes `validate()` with the
  OID checker and the business rules, with no findings or skips. Building it found no
  model defects.

### Added — Compressed Dataset-JSON (DSJC)

- `DatasetJSON.write_dsjc(filename, compresslevel=9)` writes a dataset as compressed
  Dataset-NDJSON (`.dsjc`), and `DatasetJSON.read_dsjc(filename)` reads one back
  (PR #48). Like `read_ndjson()`, `read_dsjc()` raises `OdmlibParsingError` for an empty
  file or a malformed line, and the message names the line. A file that is not valid
  compressed data or not UTF-8 also raises `OdmlibParsingError`, with the original error
  chained as `__cause__`.

### Security — vulnerability reporting and verifiable releases

- **odmlib meets the OpenSSF Best Practices passing criteria**
  ([project 16541](https://www.bestpractices.dev/projects/16541)). The README and the
  documentation home page show the badge.
- **`SECURITY.md`** explains how to report a vulnerability privately (GitHub private
  vulnerability reporting). It sets the response commitment (acknowledgement within 7
  days), and covers supported versions, the disclosure process, and odmlib's security
  model for untrusted documents. It also shows how to verify a release's PEP 740
  attestation with `pypi-attestations`. README, CONTRIBUTING, the bug-report template and
  a new issue-chooser link point to it.
- **The publishing workflow is split** (`.github/workflows/publish.yml`). The package is
  built in a job with no publishing credential; only the separate publish job, in the
  `pypi` environment, can mint the PyPI OIDC token. Attestations are requested
  explicitly, and the workflow has no default permissions.
- **Every GitHub Action is pinned to a commit SHA.** Dependabot (`.github/dependabot.yml`)
  keeps the pins and the Python dependencies current, through pull requests to `develop`.
- **Docs deployment is a separate job.** Building the docs runs with read-only access;
  only the deploy job, on a push to `master`, can write to the repository.
- **CodeQL scans `develop` as well as `master`** (`.github/workflows/codeql.yml`),
  replacing CodeQL default setup, which scanned only `master`.

### Changed — lint gate and blocking type check in CI

- **ruff runs in CI** (`ruff==0.17.6`, rules `E4`, `E7`, `E9` and `F`, selected in
  `[tool.ruff.lint]`) and must report no findings; `ruff` joins the `dev` extra. The 71
  existing findings are fixed, none of them changing behavior:
  - unused imports and variables, mostly in tests;
  - four dictionary literals that repeated a key with an identical value: `FileType` in
    the ODM 1.3.2 Cerberus schema for `ODM`, and `Name` in three test fixtures;
  - three lambdas assigned to names in tests.

  `dataset_1_0_1.model` keeps its import of the ODM 1.3.2 model, which registers that
  model's namespaces, but drops the unused `ODM` alias that its own `ODM` class shadowed.
- **mypy fails the build on a new error.** The job no longer has `continue-on-error`. It
  still fails only on errors missing from `scripts/mypy_baseline.txt`, which shrinks from
  111 to 110 errors (the shadowed alias above).
- **Contributing.** CONTRIBUTING names `develop` as the pull-request target and documents
  the lint, type-check and build commands. Bug-report and feature-request issue templates
  are added, and `.gitignore` covers `.venv/`, `.env`, `.pypirc` and `*.pem`.

## [0.2.1] - 2026-08-27

### Added — Claude Code skill

- **A Claude Code skill for odmlib ships in the repository at `.claude/skills/odmlib/`.**
  It teaches Claude the loader-per-standard mapping, namespace registration, element
  ordering, the three validation layers, and the serialization pitfalls that are easy to
  get wrong by hand. Contents: `SKILL.md`, four `references/*.md` (API reference, models,
  validation, Dataset-JSON), and eight runnable `examples/*.py`.
  `.claude/skills/odmlib.skill` is the same tree packed as a zip for distribution.

- **Repo-only — it is not part of the PyPI package.** `pip install odmlib` does not install
  the skill; `[tool.setuptools.packages.find]` includes `odmlib*` only. Install it by copying
  `.claude/skills/odmlib/` into a project's `.claude/skills/`, or into `~/.claude/skills/`
  to make it available everywhere. See the *Claude Code Skill* sections of `README.md` and
  `CLAUDE.md`.

- **It describes odmlib 0.2.1 and later.** Several behaviors it documents do not hold on
  0.2.0 — namespace-aware `to_xml_string()`, opt-in context-manager writing, and full error
  enumeration under `collect_errors=True`. The skill advises detecting capabilities rather
  than comparing version strings, since a pre-release sorts below its release under PEP 440.

- **Guarded by tests, not just prose.** `tests/test_skill_contract.py` pins the skill's
  documented signatures, front-matter limits, import surface, schema pairs, and the
  list-vs-object shape rule against live introspection; `tests/test_skill_examples.py` runs
  all eight examples; `tests/test_skill_bundle.py` checks the packed `.skill` bundle matches
  the source tree by SHA-256. Repack with `python scripts/build_skill_bundle.py` after
  editing any skill file. These run in a single CI cell.

- **Feedback welcome** via the `skill-feedback.yml` issue template ("Claude generated
  incorrect odmlib code"), which captures the prompt, the generated code, and the versions
  involved.

### Added — `to_element()`

- **`ODMElement.to_element()` returns a standard, namespace-resolved ElementTree Element.**
  Getting a tree out of odmlib previously meant `to_xml()`, which builds the library's
  internal serialization buffer: prefix-literal tags (`def:leaf`, not Clark notation) and
  **no** `xmlns` declarations. That tree cannot be re-parsed on its own for Define-XML
  (`ParseError: unbound prefix`), lands in no namespace for ODM, fails
  `ET.canonicalize()`, and does not support namespace-aware `find()`. `to_element()`
  returns a tree parsed from `to_xml_string()`, so all of those work:

  ```python
  elem = define.Study.MetaDataVersion.ItemGroupDef[0].to_element()
  elem.find("{http://www.cdisc.org/ns/def/v2.1}leaf")   # namespace-aware find
  host = ET.Element("SubmissionPackage"); host.append(elem)   # embeds correctly
  ET.indent(ET.ElementTree(elem))                       # pretty-prints and re-parses
  ```

  It costs one serialize + reparse — about 8 ms for a 166 KB Define-XML document.
  `DatasetJSONElement.to_element()` raises `NotImplementedError`, matching its sibling
  `to_xml` / `to_xml_string` / `write_xml` overrides. Pinned by
  `tests/test_xml_string_serialization.py::TestToElement`.

  **`to_xml()` is unchanged and is not deprecated** — it remains the shared tree builder
  behind `to_xml_string()` and `write_xml()`, and existing callers keep working. It has
  been demoted in the documentation from the head of the serialization list to a
  trailing "internal tree builder" entry; prefer `to_element()` when you want a tree.

  One caveat: re-serializing a `to_element()` tree with `ET.tostring()` picks prefixes
  from ElementTree's process-global `register_namespace()` map, so the prefix spelling
  may differ from the source (`odm:ODM` rather than a default `xmlns`). The namespaces
  are identical. Use `to_xml_string()` or `write_xml()` when exact output matters.

### Added — `to_xml_string(xml_declaration=True)`

- **`ODMElement.to_xml_string()` accepts a keyword-only `xml_declaration` flag.**
  The string path previously had no way to emit an XML declaration, so callers
  handing a string to a consumer that requires one had to prepend it by hand —
  and comparing a string against a `write_xml()` file silently disagreed on the
  first 39 bytes. The two paths now line up exactly:

  ```python
  odm.to_xml_string()                        # bytes write_xml() writes AFTER <?xml ...?>
  odm.to_xml_string(xml_declaration=True)    # exactly what write_xml() writes
  ```

  **The default stays `False`** — this string is the documented input to
  `ODMLoader.load_odm_string()` and 0.2.0 shipped it declaration-free, so
  flipping it would silently change output for every existing caller. The
  parameter is keyword-only. `dataset_json_1_1.model.DatasetJSON.to_xml_string()`
  accepts the same keyword so it still raises the intended `NotImplementedError`
  rather than a `TypeError`. Pinned by
  `tests/test_xml_string_serialization.py::TestXmlDeclarationOption`.

### Fixed — `write_xml()` emitted CRLF line endings on Windows

- **`write_xml()` now writes LF line endings on every platform.** It passed a *filename* to
  `ElementTree.write()`, which opens the file in text mode; on Windows that translated every
  `\n` to `\r\n`, so the file no longer matched `to_xml_string()` byte for byte and the
  documented equivalence between the two was false there. The writer now opens a binary
  handle itself. XML written on Windows changes from CRLF to LF, which makes checksums and
  diffs portable across platforms.

### Fixed — Dataset-JSON file I/O used the platform's default encoding

- **`DatasetJSON.write_json()`, `write_ndjson()`, `read_json()` and `read_ndjson()` now pin
  `encoding="utf-8"`.** They relied on the locale default, which is UTF-8 on Linux and macOS
  but cp1252 on most Windows installs — so a Dataset-JSON file containing non-ASCII text and
  produced by another tool could decode incorrectly or raise. Files odmlib itself writes were
  already ASCII-safe (`json.dumps` escapes non-ASCII by default), so existing output is
  unaffected.

### Fixed — nested elements serialized with the wrong namespace

- **A nested element reached by walking a loaded tree now serializes with the
  namespaces its document was loaded under.** The per-document namespace
  snapshot was bound only to the objects the loader returns directly
  (`root()`, `Study()`, `MetaDataVersion()`, `create_odmlib()`). Anything
  reached by walking — `define.Study.MetaDataVersion` — had no snapshot and fell
  back to current global registry state, so merely importing a second Define
  model package changed its output:

  ```python
  import odmlib.define_2_0.model            # re-registers def: -> v2.0 globally
  define.to_xml_string()                    # root:   xmlns:def=".../def/v2.1"  (right)
  define.Study.MetaDataVersion.to_xml_string()   # nested: ".../def/v2.0"  (WRONG)
  ```

  `ns_registry.bind_document_namespaces()` takes a new `recursive=False`
  parameter, and `loader.ODMLoader._bind_namespaces()` passes `recursive=True`,
  which covers all four loader entry points and the `open_odm`/`open_define`
  context managers. `write_xml()` on a nested element is fixed by the same
  change. Measured cost: 1.4 ms to bind all 2 086 elements of a 136 KB
  Define-XML file, sharing one snapshot dict. Pinned by
  `tests/test_xml_string_serialization.py::TestNestedElementNamespaceBinding`.

  **Residual limitation:** an element *constructed after* the load and grafted
  in still carries no snapshot and uses global state. Bind it explicitly:

  ```python
  import odmlib.ns_registry as NS
  NS.bind_document_namespaces(new_elem, NS.get_document_namespaces(root))
  ```

### Deprecated — `NamespaceRegistry.set_odm_namespace_attributes_string()`

- **Emits `OdmlibDeprecationWarning`; will be removed in 0.3.0.** Since 0.2.1
  `to_xml_string()` declares its own namespaces, which makes this string-patching
  helper a no-op on any string it would normally be given. It has no callers in
  odmlib. Remove the call; no replacement is needed.

### Changed — a misnamed serialization test

- **`test_schema_ordered_serialization.py::test_to_xml_string_round_trip_unchanged`
  never called `to_xml_string()`** — it used raw `ET.tostring()`, which is false
  coverage of exactly the path that went untested. Renamed to
  `test_to_xml_element_order_survives_reparse` (its body is a valid element-order
  test) and a real `to_xml_string()` round-trip added beside it as
  `test_to_xml_string_round_trip_preserves_order`.

### Added — ARM 1.0 XSD schema validation

- **ARM documents can now be schema-validated against a bundled CDISC XSD.**
  Previously odmlib shipped no ARM schema, so validating Analysis Results
  Metadata meant supplying your own via `xsd_file=`. Two schema sets are now
  bundled under `odmlib/schemas/arm/`, registered in
  `schema_manager._MAIN_SCHEMA` and reachable through the existing
  `ODMSchemaValidator` API:

  ```python
  from odmlib.odm_parser import ODMSchemaValidator
  validator = ODMSchemaValidator(standard="arm", version="1.0-define2.1")
  validator.validate_file("define-adam.xml")
  ```

  | `(standard, version)` | Validates |
  |---|---|
  | `("arm", "1.0")` | ARM 1.0 in a Define-XML 2.0 document (CDISC original) |
  | `("arm", "1.0-define2.1")` | ARM 1.0 in a Define-XML 2.1 document |

  Two sets are required because ARM layers onto Define-XML, and Define-XML 2.0
  and 2.1 use different `def:` namespace URIs — the pairings are not
  interchangeable. Use `"1.0-define2.1"` with `odmlib.arm_1_0`, which extends
  `odmlib.define_2_1`. The `1.0-define2.1` schema set is derived by odmlib from
  the CDISC ARM 1.0 schema by retargeting the Define-XML dependency; element and
  type declarations are unchanged from the original.

  Both ARM schemas are supersets of their base Define-XML schema, so either also
  validates an ARM-free Define-XML document of the matching version.

### Fixed — ARM `AnalysisResult` serialized in a schema-invalid element order

- **`arm_1_0.model.AnalysisResult` declared its child elements in the wrong
  order,** so every ARM document odmlib wrote failed XSD validation. Descriptor
  declaration order is serialization order, and the ARM schema requires the
  sequence `Description, AnalysisDatasets, Documentation, ProgrammingCode`;
  the model declared `AnalysisDatasets` last. `AnalysisDatasets` has been moved
  ahead of `Documentation`. Reading ARM documents was unaffected — only output
  was wrong, which went unnoticed while no ARM XSD was bundled to check it.

### Fixed — `collect_errors=True` now collects every error

- **`validate(collect_errors=True)` returned at most three errors.** It wrapped
  each of its three validation layers in a single `try/except`, and every layer
  was itself fail-fast, so the returned list held at most one error per layer
  no matter how broken the document was. A document with 50 misordered elements
  reported 1. Each layer now enumerates every problem it finds
  (`odm_element.py`, `oid_generator.py`, `exceptions.py`):
  - **Order**: one error per misordered element; the walk now recurses into the
    children of a misordered element instead of aborting.
  - **OID**: one error per duplicate OID and per bad reference. A duplicate no
    longer aborts the traversal, so the reference checks — which previously
    never ran at all once a duplicate was found — now execute. On a duplicate
    the *first* definition is kept.
  - **Conformance**: the bundled Cerberus result is expanded into one
    `OdmlibConformanceError` per failing field, each with a dotted `field_path`
    and the complete raw dict still on `cerberus_errors`.

  **Behaviour change:** `len(errors)` may now be larger than before for the
  same document, and errors are no longer at predictable list positions —
  filter by exception type rather than by index. Fail-fast mode
  (`collect_errors=False`, the default) is unchanged.

### Added
- **`validate(max_errors=N)`**: caps collection on a badly broken document.
  Validation stops the moment the cap is reached — enforced inside each layer,
  not by truncating afterwards — and a final `OdmlibErrorLimitError` is
  appended, so the list holds at most `N + 1` entries. Defaults to `None`
  (uncapped).
- **Collecting-checker protocol** (`odmlib.exceptions`): the `ErrorReporting`
  mixin (`report()` / `collecting()`) and the `is_collecting_checker()`
  capability check. `DynamicOIDRef` implements it; the deprecated manual
  `OIDRef` classes and duck-typed custom checkers do not and degrade gracefully
  to one error for the OID layer. `verify_oids()` also collects when a sink is
  installed via `with checker.collecting(collector):`.
- **`DynamicOIDRef.reset()`**: clears accumulated OID state so one checker can
  validate a second document. `validate()` now warns in collect mode when
  handed a checker that still holds state from a previous run.
- **`flatten_cerberus_errors()`** and `OdmlibConformanceError.expand()` /
  `.field_path` for per-field conformance reporting.
- `ErrorCollector` accepts `max_errors` and exposes `is_full` / `truncated`.
  Uncapped collectors never raise, so existing usage is unaffected.

### Changed
- `DynamicOIDRef.check_oid_refs` iterates its reference sets in sorted order.
  Previously *which* bad reference was reported first varied with
  `PYTHONHASHSEED`; error ordering is now deterministic in both modes.

### Fixed — validation correctness (code-review remediation)
- **Cerberus schema isolation**: each `MetadataSchema` now uses a private
  `SchemaRegistry` instead of the process-global `cerberus.schema_registry`.
  Previously, instantiating checkers for two model versions (e.g. ODM 1.3.2
  and Define-XML 2.1) silently corrupted each other's schemas — the last
  checker instantiated won for every shared schema name, rejecting valid
  documents and accepting invalid ones. (`*/rules/metadata_schema.py`)
- **Define-XML leaf references are now validated**: `leaf/@ID` definitions and
  `DocumentRef/@leafID` / `ItemGroupDef/@def:ArchiveLocationID` references are
  surfaced to the OID checkers. A dangling `leafID` previously passed
  `verify_oids()` silently. (`odm_element.py`, `oid_generator.py`)
- **Duplicate OIDs on skip-listed elements are now detected**:
  `DynamicOIDRef.add_oid` checks uniqueness before honouring `skip_elem`, so
  duplicate `ItemGroupDef` OIDs in Define-XML are caught (skip_elem now only
  exempts an element from reference-target checking).
- **Deprecated manual `OIDRef` crash guards**: `add_oid_ref` no longer raises
  `KeyError` on unregistered attributes (e.g. `SignatureOID`), and
  `check_unreferenced_oids` no longer raises `KeyError` for element types
  missing from `def_ref` (all three model packages).
- **Conformance schema drift**: `Presentation` added to the ODM 1.3.2
  `MetaDataVersion` cerberus schema (valid documents were rejected as
  "unknown field"); `Repeating` is now `required` for
  StudyEventDef/FormDef/ItemGroupDef, matching the model and the spec.
- **Valueset lookup follows inheritance**: `ValidValues` resolves the
  `ClassName.attr` valueset key via the MRO, so subclasses of model classes
  keep their parents' valueset validation.

### Fixed — namespaces and serialization
- **Per-document namespaces**: documents loaded via `ODMLoader` remember the
  namespace registry state they were loaded under; `write_xml()` and
  `to_xml_string()` use that snapshot, so loading a second document (e.g.
  ODM 2.0 after ODM 1.3.2) no longer changes the `xmlns` a previously loaded
  document serializes with. (`ns_registry.py`, `loader.py`, `odm_element.py`)
- **`to_xml_string()` output is namespace-well-formed**: it now includes
  `xmlns` declarations (previously prefixed tags like `def:ValueListDef`
  had no declaration anywhere, so the string could not be re-parsed).
  `set_odm_namespace_attributes_string()` is a no-op on such strings.
- **Only used prefixes are declared**: serialization emits `xmlns:` entries
  only for prefixes actually present in the tree, so importing an unrelated
  model package (arm/ct/dataset) no longer pollutes output; the redundant
  `xmlns:xml` declaration is gone (the `xml` prefix is reserved).
- **ARM namespace registration**: `arm_1_0` no longer registers itself as the
  *default* namespace (import-order dependent corruption); the registry now
  keeps a single default (a new default replaces the previous one), and an
  empty registry raises `OdmlibNamespaceError` instead of `IndexError`.

### Fixed — parsing and loading
- **Security — DOCTYPE rejection**: XML parsing rejects documents containing a
  DOCTYPE declaration (billion-laughs / entity-expansion DoS defense) via a
  cheap expat prolog pre-scan; ODM never requires DTDs. (`odm_parser.py`)
- **Clear parse errors**: malformed XML/JSON and unknown root elements now
  raise `OdmlibParsingError` (with hints) instead of raw `ParseError`,
  `JSONDecodeError`, or `AttributeError` (all six loaders + parser).
- **Encoding**: JSON reads use `utf-8-sig` (BOM tolerant) and JSON/XML writes
  use UTF-8 explicitly, instead of the platform default encoding.
- **ODM 2.0 clinical data parsing**: `ODMParser.AdminData/ClinicalData/
  ReferenceData` honour the configured namespace registry instead of a
  hardcoded ODM v1.3 URI (they silently returned `[]` for ODM 2.0 documents).

### Fixed — object model
- **Auto-created children no longer leak into output**: reading an unset
  optional child element still auto-creates it (the
  `rc.ErrorMessage.TranslatedText.append(...)` idiom is preserved) but
  serialization skips auto-created elements that were never populated —
  read-only inspection previously injected spurious empty elements (e.g.
  `<BasicDefinitions/>`) into XML/JSON output. Reading a child whose class
  has required attributes returns `None` instead of relying on the
  deprecated `ValueError` base of `OdmlibRequiredAttributeError`.
- **`find`/`find_all`/`find_by` guards**: searching an unset single child or
  a scalar attribute name returns `None`/`[]` instead of raising
  `AttributeError`.
- **Restricted subclasses are now consistent**: assigning a field that a
  subclass deliberately dropped (e.g. `Question` on a Define-XML `ItemDef`)
  raises `OdmlibTypeError` instead of silently storing a value that
  serialized inconsistently or not at all; constructor kwarg checking and
  the required-attribute check now use the class's effective field set.
- **Single-child type validation**: an `ODMObject` descriptor validates the
  items when a list is assigned (previously ANY list was accepted unchecked).
- **ODMBuilder scope pointers**: `add_study`/`add_metadata_version`/
  `add_item_group_def` clear stale current-element pointers, so
  `with_description()`/`with_alias()` no longer attach to a previous
  ItemDef/MetaDataVersion after a new scope opens.
- **Converter dataset-name collisions**: `dataset_xml_to_dataset_json` warns
  and keys a colliding dataset by its full `ItemGroupOID` instead of
  silently overwriting (e.g. `IG.AE` vs `SUPP.AE` both deriving "AE").
- **DataFrame row drops are visible**: `dataframe_to_items` warns (with row
  index and reason) for rows that fail element construction instead of
  silently returning fewer elements.

### Added
- **`merge_fields=True` class keyword** for model subclassing: a subclass
  declared as `class MyItemDef(ODM.ItemDef, merge_fields=True)` inherits all
  base-class fields/elements without redeclaring them (redeclaring a field
  moves it to the subclass position). The default remains the historical
  declare-from-scratch behaviour that the Define-XML models use to restrict
  inherited ODM fields. (`ODMMeta`)
- **Context managers are read-only by default** (breaking): `open_odm()` /
  `open_define()` without an `output_file` no longer rewrite the input file
  on exit. Writing requires an explicit `output_file`, or `write_on_exit=True`
  to opt in to an in-place update.

### Performance
- Format-validation regexes (datetime/partial/incomplete/SAS names) are
  compiled once at import instead of on every attribute assignment.
- Compiled XML schemas are cached by path (`ODMSchemaValidator` no longer
  recompiles the XSD per instance); cerberus `Validator` objects are cached
  per `MetadataSchema` instance.
- Removed no-op filter-dict allocations from the `to_dict`/OID/order
  traversals; Define manual checkers set `is_verified` so
  `unreferenced_oids()` no longer re-runs the full verification walk;
  `dataframe.py` avoids `iterrows`.

### Fixed — ODM v2.0 model/XSD alignment (the five structural gaps)

v0.2.0 shipped with five ODM 2.0 structural features that produced schema-invalid output
if used, listed under *Known Limitations* in that release as deferred to v0.2.1. All five
are closed. `tests/test_odm_2_0_known_gaps.py` kept its assertions as regression guards
after the `xfail(strict=True)` markers came off, so none of them can quietly reopen.

- **`ConditionDef` gained the XSD-required `MethodSignature`**, and its `Description`
  became required. Every `ConditionDef` odmlib built was previously schema-invalid, and so
  transitively was any `CollectionExceptionConditionOID` pointing at one.
- **`FormalExpression` became element-based.** See the breaking change below.
- **`Protocol` no longer carries `StudyEventRef`.** The ODM 2.0 XSD reaches study events
  through `StudyEventGroupRef` → `StudyEventGroupDef`, so `Protocol` gained
  `StudyEventGroupRef`, `StudyTimings` and `WorkflowRef` instead.
- **`MetaDataVersion.StudyTiming` moved to `Protocol/StudyTimings`**, its XSD position. A
  new `StudyTimings` container holds the `StudyTiming` elements, which makes the four
  timing-constraint classes reachable in a valid document for the first time.
- **`StudyEventGroupDef` gained its required child group** — `StudyEventGroupRef` and
  `StudyEventRef`, plus the optional `WorkflowRef` and `Coding`. It previously could not
  satisfy its own content model at all.

**Breaking within draft ODM 2.0: `FormalExpression` no longer takes `_content`.** The XSD
models the expression as a choice of exactly one `Code` (inline source) or
`ExternalCodeLib` (a reference to an external library), not as element text. Code that
constructed `FormalExpression(Context=..., _content="...")` under `model_package="odm_2_0"`
now raises `OdmlibTypeError`; the expression text moves into a `Code` child:

```python
# before (schema-invalid)
FormalExpression(Context="Python", _content="age >= 18")
# after
FormalExpression(Context="Python", Code=Code(_content="age >= 18"))
```

ODM 1.3.2 and Define-XML `FormalExpression` are unchanged and remain text-based.
`ODMBuilder.add_method_def(formal_expression=...)` and `add_condition_def(...)` still take
plain text and wrap it correctly for whichever model package is in use, so builder callers
need no change.

Two follow-on gaps found while verifying the five also closed: `CommentDef` and `Leaf`
became `MetaDataVersion` children — both classes already existed but were unreachable from
a document, so a `CommentOID` could never resolve — and `DocumentRef`'s `leafID` attribute
was corrected to `LeafID`, the spelling the XSD requires.

### Changed — ODM v2.0 model/XSD alignment (phase 1)

Comparing `odmlib/odm_2_0/model.py` against the bundled ODM 2.0 XSD mechanically —
rather than by hand, one document at a time — surfaced far more divergence than the
structural gaps closed earlier in this release. `tests/test_odm_2_0_xsd_alignment.py`
now pins the whole divergence set against an allowlist, so drift cannot be introduced
or silently fixed without the test failing. `ODM_XSD_ALIGNMENT.md` plans the rest.

This first pass corrects the members that made odmlib's own output schema-invalid.
**These are breaking changes within draft ODM 2.0.** There is no alias layer in odmlib —
a descriptor name *is* the XML attribute name — so a document using an old spelling now
raises `OdmlibTypeError` on load in strict mode, and loses the value silently in
permissive mode. That is the intended outcome: none of the old spellings were ever valid
against the ODM 2.0 schema. ODM 1.3.2, Define-XML, ARM, CT and Dataset-XML/JSON are
untouched.

- **`Telecom.value` → `Telecom.Value`.** `TelecomAttributeDefinition` capitalises it; the
  lower-case spelling made every document containing a `Telecom` schema-invalid. Same
  class of bug as the `DocumentRef` `leafID` → `LeafID` fix.
- **`ODM.Archival` removed.** It is not in `ODMAttributeDefinition`. The `ODM.Archival`
  value-set key went with it.
- **`User.Prefix` / `User.Suffix` are now child elements**, matching the XSD, and new
  `Prefix` / `Suffix` classes back them. **`User.DisplayName` removed** — not part of the
  ODM 2.0 XSD — along with the `DisplayName` class.
- **`Organization` replaced.** The text-only leaf carried over from ODM 1.3.2 was
  orphaned — referenced by nothing — and has been replaced by the element the XSD
  defines: `OID`/`Name`/`Type` required, plus `Role`, `LocationOID`,
  `PartOfOrganizationOID` and `Description`/`Address`/`Telecom` children. It is now an
  `AdminData` child in its own right; a `User` links to one through `OrganizationOID`,
  which consequently resolves under `verify_oids()` for the first time.
- **`RelativeTimingConstraint`**: the four `Predecessor*`/`Successor*` OID attributes were
  replaced by the XSD's `PredecessorOID` and `SuccessorOID`. Either may reference any
  structural element, so splitting them by event-vs-group was both wrong and unnecessary.
  `oid_generator_config.py` skips the two new names in their place.
- **`TransitionTimingConstraint`**: `TimepointRelativeTarget` → `TimepointTarget`, and the
  missing `Type` attribute was added.
- **`Origin` children reordered** to the XSD sequence — `Description`, `SourceItems`,
  `DocumentRef`. odmlib serializes in declaration order, so the old order emitted
  `DocumentRef` first and the document failed validation. This changes serialized output
  for any `Origin` that carries a `DocumentRef`.
- **`WorkflowEnd` gained `_content`.** Its XSD type is `xs:simpleContent` over `text` and
  the model had no text member at all.
- **`DurationDateTimeString` accepts the whole `durationDatetime` union.** It enforced
  `[+-]P{n}W` only, rejecting XSD-valid values such as `P3D`, `PT1H30M` and the empty tag.
  The descriptor is used solely by the four ODM 2.0 timing-constraint classes, so no other
  standard is affected.
- **`DocumentRef/@LeafID` is ref-checked again.** ID-based reference detection is
  hardcoded string sniffing, and neither the attribute name nor the lower-case `leaf`
  target ever matched `odm_2_0`. `LeafID` now resolves to `Leaf`, so a dangling document
  reference raises like any other unresolved OID.
- **New value-set keys** for `Organization.Type` and `TransitionTimingConstraint.Type`.

### Changed — ODM v2.0 model/XSD alignment (phase 2)

Required flags and cardinalities brought into line with the ODM 2.0 XSD. Most of this
is declarative — `required` on a child-element descriptor is not enforced at
construction — but three groups do change behaviour.

**Attributes the model demanded that the XSD marks optional** no longer raise when
omitted: `FormalExpression.Context`, `MethodDef.Type`, `TargetTransition.ConditionOID`,
and the pre/post window attributes on all four timing constraints
(`AbsoluteTimingConstraint`, `RelativeTimingConstraint`, `TransitionTimingConstraint`,
`DurationTimingConstraint`). This is a pure loosening; existing code that supplies them
is unaffected.

**`Standard.Status` is now required**, matching `use="required"` in the XSD. Unlike the
element-level tightenings this *is* enforced at construction, so
`Standard(OID=…, Name=…, Type=…, Version=…)` without a `Status` now raises
`OdmlibRequiredAttributeError`. `Leaf.Title`, `MethodDef.MethodSignature` and
`Study.MetaDataVersion` were also marked required, but as child elements those are
declarative only.

**Cardinality corrections change the shape of four attributes.** Code that indexed or
appended to them needs updating:

- Now single (`maxOccurs="1"` in the XSD): `MetaDataVersion.Standards`,
  `Address.StreetName`, and `WorkflowRef` on `ItemGroupDef`, `StudyEventDef` and
  `StudyStructure`. Note the several `Standard` entries live inside the one `Standards`
  container, so nothing is lost.
- Now lists (`maxOccurs="unbounded"`): `AnnotatedCRF.DocumentRef`,
  `SupplementalDoc.DocumentRef` and `StudyTiming.TransitionTimingConstraint`. Each could
  previously hold only one reference where the schema allows many.

Assigning a list to a now-single child is still *tolerated* by `ODMObject.__set__` and
serializes every item, so odmlib does not reject over-long content itself — XSD
validation is what catches it.

### Added — ODM v2.0 model/XSD alignment (phase 3)

Members the ODM 2.0 XSD defines but the model never had. All additive — no existing
attribute changed name, type or cardinality.

**New classes**: `Class` and `SubClass` (ODM 2.0 models a dataset's general observation
class as a child *element* with a `Name` attribute, not the Define-XML-style
`ItemGroupDef/@Class` attribute), `ValueListRef`, `HouseNumber` and `GeoPosition`.

**New attributes**: `ItemGroupDef.Structure` and `.ArchiveLocationID`,
`ItemGroupRef.MethodOID`, `CodeListItem.ExtendedValue`, `Include.href`,
`PDFPageRef.Title`, `RangeCheck.ItemOID`, `Location.OrganizationOID`.

**New children**: `MetaDataVersion` gains `AnnotatedCRF`, `SupplementalDoc`,
`ValueListDef` and `WhereClauseDef` — all four classes already existed but were
unreachable from a document, the same gap `CommentDef` and `Leaf` had. `ItemDef` gains
`ValueListRef`; `ItemGroupDef` gains `Class` and `Leaf`; `MethodDef` gains `DocumentRef`;
`RangeCheck` gains `MethodSignature`; `Origin`, `SourceItems` and `StudyEventDef` gain
`Coding`; `Location` gains `Description`, `Address` and `Telecom`; `Address` gains
`HouseNumber` and `GeoPosition`.

**Value sets**: `ItemGroupDef.Class` was replaced by `Class.Name`, and `SubClass.Name`
and `SubClass.ParentClass` added. The dead `Location.LocationType` key was removed — the
model attribute has been `Role` (free text) for some time, so that key matched nothing
and left `Role` unvalidated. `CodeListItem.ExtendedValue` was already present and starts
resolving now that the attribute exists.

`Parameter`, `ReturnValue` and `MethodSignature` moved earlier in `model.py` so that
`RangeCheck` can reference `MethodSignature`. Class order in the module carries no
meaning beyond definition-before-use.

**Note for anyone extending these classes.** Several additions insert a descriptor in the
middle of a class body, which is how child order is expressed. `verify_order()` reads
each class's own body, so a subclass of an `odm_2_0` model class that does not opt into
`merge_fields=True` must redeclare inherited children in the new order. No shipped model
uses `merge_fields`, so this affects third-party extensions only.

### Added — ODM v2.0 model/XSD alignment (phase 4)

The `Protocol` study-design subtree, deliberately left unmodelled when `Protocol` was
first aligned earlier in this release. Twenty-four new classes fill the nine optional
child slots the XSD defines, in XSD sequence order:

- **`StudySummary`** → `StudyParameter` → `ParameterValue` — named summary parameters
  such as trial blinding schema.
- **`TrialPhase`** — the trial phase, value-set checked against the 13 XSD terms.
- **`StudyIndications`** → `StudyIndication`, and **`StudyInterventions`** →
  `StudyIntervention` (with `StudyInterventionRef`).
- **`StudyObjectives`** → `StudyObjective`, and **`StudyEndPoints`** → `StudyEndPoint`
  (with `StudyEndPointRef`), so an objective can point at the endpoints assessing it.
- **`StudyTargetPopulation`** (with `StudyTargetPopulationRef`).
- **`StudyEstimands`** → `StudyEstimand` → `IntercurrentEvent` / `SummaryMeasure` — the
  ICH E9(R1) estimand framework, which ODM 2.0 models natively.
- **`InclusionExclusionCriteria`** → `InclusionCriteria` / `ExclusionCriteria` →
  `Criterion`, each criterion pointing at a `ConditionDef`.

All nine `Protocol` children are `minOccurs="0"`, so existing documents are unaffected.

**Value sets**: `TrialPhase.Value` and `StudyEndPoint.Level` added. `StudyObjective.Leve`
— a truncated key that matched nothing, leaving `StudyObjective.Level` unvalidated — was
corrected to `StudyObjective.Level`. `StudyEndPoint.Type` and `StudyEstimand.Level` were
already present and start resolving now that their classes exist.

With this phase every ODM 2.0 *metadata* element the XSD defines is modelled. The 24 XSD
elements still without a class are the `ClinicalData`/`ReferenceData` data layer, which
`ROADMAP.md` books for v0.3.0.

### Changed — ODM v2.0 model/XSD alignment (phase 5)

The final alignment phase: record what odmlib deliberately does not express, and remove
what the ODM 2.0 XSD does not define. Every model class now corresponds to an ODM 2.0
XSD element, and every metadata element the XSD defines is modelled.

**Removed seven ODM 1.3.2 carry-over classes** that have no ODM 2.0 XSD element:
`ArchiveLayout`, `Email`, `ExceptionEvent`, `Fax`, `Pager`, `Phone` and `Picture`
(`DisplayName` went in phase 1). None was reachable from `ODM` — no descriptor anywhere
in the model referenced them — so nothing can be lost from a document; they could only
be constructed in isolation and never attached. ODM 2.0 folds `Email`/`Fax`/`Pager`/
`Phone` into `Telecom` with a `TelecomType` of the same name, and replaces `Picture`
with `Image`.

**Three approximations are now documented** rather than latent, each with a
`.. note:: Known approximation` in its class docstring, in *Known Limitations* in
`README.md`, and in the ODM 2.0 section of the model reference guide. In each case
odmlib's descriptor model cannot express what the XSD says, so
`ODMSchemaValidator` — not object construction — is what catches a violation:

- **`FormalExpression`** — the XSD requires exactly one of `Code` or `ExternalCodeLib`.
  odmlib has no way to express an `xs:choice`, so both are optional; setting neither, or
  both, builds an object odmlib accepts and the schema rejects. `odm_2_0` has no Cerberus
  rules package to enforce it in either.
- **`StudyEventGroupDef`** — the XSD's repeating `(StudyEventGroupRef?, StudyEventRef?)`
  group permits the two to interleave. Two parallel lists emit all groups then all
  events. Reading is affected too: the loader collects children by tag, so an interleaved
  source document loads correctly and re-serializes grouped. Both forms are schema-valid;
  only the ordering is lost.
- **`TranslatedText`** — the XSD types it `mixed="true"` with an optional `xhtml:div`
  child, so text may carry XHTML markup. odmlib models the text-only form and drops an
  `xhtml:div` on load. Faithful support would need a model class for every element
  `ODM-xhtml.xsd` allows, since the loader resolves children by tag name; and odmlib
  never reads ElementTree's `tail`, so text following a child element is lost regardless.
  Plain-text `TranslatedText` round-trips exactly.

`model.pyi` was brought into line at the same time: the eight stub-only classes naming
elements the model has never had were removed, and `CodeList`, `User`, `UserName`,
`GivenName`, `FamilyName` and `Image` were regenerated or added so that no stub
annotation refers to an undefined class.

### Fixed — ODM v2.0 value sets

The `odm_2_0` block of `odmlib/data/valuesets.json` was wrong in both directions. Checking
it against what each attribute's XSD type actually permits — rather than only asking which
keys resolve — turned up eight defects that no test caught.

**odmlib rejected schema-valid values** in three places. `ItemGroupDef.Type` and
`TrialPhase.Value` have XSD types that union an enumeration with bare `xs:string`, making
them *extensible* vocabularies, but were enforced as closed lists, so a sponsor-specific
value raised. `ODM.ODMVersion` is a pattern admitting `2.0.1` and `2.0-draft`, stored as
the single literal `"2.0"`.

**Two lists held the wrong values.** `MethodDef.Type` accepted `Other`, which ODM 2.0 does
not define, and rejected `Preload`, which it does. `User.UserType` offered four values
where ODM 2.0 has nine, rejecting `Subject`, `Monitor`, `Data analyst`, `Care provider`
and `Assessor`. Both had been copied from the `odm_1_3_2` block — which is correct for ODM
1.3.2; ODM 2.0 changed both enumerations and the copy never caught up.

**`Standard` was not value-checked at all.** `Name`, `Type` and `PublishingSet` are closed
enumerations in the XSD but were modelled as plain strings, so `Standard(Type="Nonsense")`
built without complaint on a reachable, mostly-required element. They are now
`ValueSetString`. `Standard.Status` is an extensible union and takes the open form instead.

Nine keys matching no descriptor were removed, four of them misspellings of attribute names
on ClinicalData classes that arrive in v0.3.0 (`AuditRecord.EditPoin`,
`Comment.SponsorOrSit`, `Query.SourceSyste`, `Query.Status`). They were not corrected and
kept: a key for a class that does not exist cannot be verified, which is how the
misspellings survived in the first place. v0.3.0 adds them with their classes.

**New in `odmlib/valueset.py`:** a third entry form for extensible vocabularies,
`{"_values": [...], "_open": true}`, alongside the existing list and `_regex` forms. Any
value is accepted; the listed terms remain the documented ones and drive `describe()`.

**Guard.** `tests/test_odm_2_0_xsd_alignment.py` compared value-set *key names* in both
directions and never looked at values, which is why this survived four alignment phases.
It now classifies each attribute's XSD type as closed enumeration, extensible union,
pattern or free, and reports a missing key, wrong values, a closed list where the schema is
open, or an open entry where the schema is closed. All three value-set allowlists are empty.

A note on the two directions, since several code comments had it backwards: a value-set key
with no descriptor is **inert** — unused data. A `ValueSetString` descriptor with no key is
the loud one: `validate()` maps the unknown sentinel to `False` and the descriptor then
raises for every value, so the attribute cannot be set at all.

## [0.2.0] - 2026-06-23

### Added

#### Context Manager `write_on_exit` Opt-Out
- `odmlib/context.py`: added `write_on_exit: bool = True` parameter to
  `ODMContext`, `DefineContext`, `open_odm`, and `open_define`. Passing
  `write_on_exit=False` suppresses the auto-save on clean exit, enabling
  read-only inspection through the context managers without modifying or
  creating any file. The default (`True`) preserves the documented
  in-place save behaviour — additive change, no compat impact.
- `tests/test_context_managers.py`: 10 new tests covering the opt-out
  (XML, JSON, `open_odm`, `open_define`, and the input-preservation
  regression guard for the default-output-file footgun) plus explicit
  default-still-writes guards.

#### ODM v2.0 Model/XSD Alignment (safe subset)
- `odmlib/data/valuesets.json`: added 12 missing `odm_2_0` value-set keys
  (`ReturnValue.DataType`, `ItemRef.Core/Repeat/Other/IsNonStandard/HasNoData`,
  `CodeListItem.Other`, `Telecom.TelecomType`, `ItemGroupDef.IsNonStandard/HasNoData`,
  `CodeList.IsNonStandard`, `ODM.Context`) bound to the ODM 2.0
  `ODM-enumerations.xsd` value lists.
- `tests/test_odm_2_0_model.py`: new construction + XML/JSON round-trip suite
  for the major ODM 2.0 classes.
- `tests/test_odm_2_0_known_gaps.py`: new strict-`xfail` markers pinning the
  five deferred structural ODM 2.0 model/XSD gaps so CI documents the known
  state and fails loudly if a gap is silently fixed or regressed. (Its
  ItemDef test is now a passing regression guard — see Changed below.)

### Changed
- **ODM 2.0 `TranslatedText.Type` is now required** (`odmlib/odm_2_0/model.py`),
  matching the XSD (`use="required"`, free-text media type). `ODMBuilder`
  now defaults `Type="text/plain"` for the ODM 2.0 model shape only via a new
  `_translated_text()` helper.
  
- `odmlib/valueset.py`: `ValueSet.value_set()` no longer raises for an
  unknown *attribute* — it returns the new `ValueSet.UNKNOWN_ATTRIBUTE`
  sentinel so `validate()` returns `False` and the `SKIP_VALUESET` permissive
  guard can bypass an unregistered value set. Unknown *version* still raises.
  **Behavioral note:** in strict mode an unregistered value-set attribute now
  raises `OdmlibTypeError` (from `ValidValues.__set__`) instead of the former
  `OdmlibValidationError` (from `value_set()`).

- **ODM v2.0 `ItemDef` aligned with the ODM 2.0 XSD**
  (`odmlib/odm_2_0/model.py`). Removed the XSD-rejected attributes
  `FractionDigits`, `DatasetVarName`, and `SDSVarName`; added the
  XSD-defined optional attributes `DisplayFormat` and `VariableSet`. Code
  that set the removed attributes on an `odm_2_0` `ItemDef` should migrate —
  those values were schema-invalid and are no longer serialized. (Closes
  the ROADMAP v0.2.1 ItemDef gap / `ODM20-MODEL-XSD-DIFFERENCES_PLAN.md`
  §3.7; the XSD `ItemDef/ValueListRef` child element remains deferred.)

### Known Limitations
- **ODM v2.0 structural model/XSD gaps deferred to v0.2.1.** Five features
  produce schema-invalid output if used under `model_package="odm_2_0"`:
  `ConditionDef` (no required `MethodSignature`), text-based
  `FormalExpression`, `Protocol.StudyEventRef` (removed in the 2.0 schema),
  `MetaDataVersion.StudyTiming` placement, and `StudyEventGroupDef` (missing
  required child group). The affected `ODMBuilder` helpers carry docstring
  caveats. See ROADMAP "v0.2.1 — ODM v2.0 Model/XSD Alignment" and
  `ODM20-MODEL-XSD-DIFFERENCES_PLAN.md`.

#### ODM v2.0 XSD Schema Validation
- `odmlib/schema_manager.py`: registered `("odm", "2.0") → "ODM.xsd"`
  in `_MAIN_SCHEMA`. `ODMSchemaValidator(standard="odm", version="2.0")`
  now resolves the bundled `odmlib/schemas/odm/2.0/ODM.xsd` (target
  namespace `http://www.cdisc.org/ns/odm/v2.0`) and exposes the same
  `validate_tree()` / `validate_file()` API used for ODM 1.3.2 and
  Define-XML.
- The v2.0 XSD set (`ODM.xsd` + `ODM-foundation.xsd` + 7 modular
  includes + xlink/xml/xhtml) was already shipping in
  `odmlib/schemas/odm/2.0/` via the `schemas/**/*.xsd` package-data
  glob; the registry entry is the only missing wiring.
- `tests/test_schema_manager.py`: 4 new tests verifying
  `get_schema_dir("odm", "2.0")`, `get_schema_path("odm", "2.0")`,
  the resolved filename (`ODM.xsd`), and the integration
  file-existence check.
- `tests/test_odm_validator.py`: new `TestODMv20Validator` class
  validating `tests/data/odmv2_example.xml` and
  `tests/data/cdash_demo_v20.xml` end to end, plus a regression test
  that an ODM 1.3.2 document fails v2.0 validation. New
  `test_explicit_odm_v20_works()` in
  `TestODMValidatorConstructorContract`.
- `docs/source/guides/validation.rst`: rewrote the "Schema Validation"
  section to document `ODMSchemaValidator` (the previous text
  referenced a nonexistent `SchemaManager` class).

#### Permissive Loading Mode
- New `odmlib/mode.py` module with `ValidationMode` flag enum and
  `permissive()` context manager for loading non-conformant ODM documents
- `ValidationMode.STRICT` (default) — all validation enforced (existing
  behavior, unchanged)
- `ValidationMode.SKIP_REQUIRED` — omit required-attribute checks during
  construction and access
- `ValidationMode.SKIP_TYPE` — omit type checks (Typed, Integer, Float,
  ODMObject, ODMListObject, Positive, NonNegative, and unknown-attribute
  rejection)
- `ValidationMode.SKIP_FORMAT` — omit format validators (datetime, SAS
  name/format, email, URL, filename, regex, sized string)
- `ValidationMode.SKIP_VALUESET` — omit ValidValues and
  ExtendedValidValues enforcement
- `ValidationMode.PERMISSIVE` — composite flag that skips all validation
  categories
- `permissive()` context manager with automatic cleanup via
  `contextvars.ContextVar`; supports graduated control via flag
  combinations
- `open_odm()` and `open_define()` context managers accept
  `permissive=True` or a specific `ValidationMode` combination
- `ValidationMode`, `permissive`, `get_mode`, `set_mode` exported from
  `odmlib` package root
- New how-to guide: `docs/source/guides/permissive_loading.rst`
- `tests/test_permissive_mode.py` — 70 tests covering all validation
  categories, context manager safety, integration with loaders, and the
  load-fix-validate workflow

#### Error Reporting and Diagnostics
- New `odmlib/exceptions.py` module with a structured exception hierarchy
- `OdmlibError` — base class for all odmlib exceptions
- `OdmlibValidationError` — replaces bare `ValueError` for validation failures; includes
  `element_path`, `hint`, `attribute`, `element_type`, and `actual_value` attributes
- `OdmlibRequiredAttributeError` — raised when a required attribute is missing at construction
- `OdmlibOIDError` — raised for OID uniqueness or ref/def integrity failures
- `OdmlibConformanceError` — raised when Cerberus conformance validation fails; exposes
  raw `cerberus_errors` dict for programmatic inspection
- `OdmlibElementOrderError` — raised when child elements violate ODM-spec ordering
- `OdmlibTypeError` — replaces bare `TypeError` for type/enum validation failures
- `OdmlibParsingError` — raised when an XML or JSON document cannot be parsed
- `OdmlibLoaderStateError` — raised when a loader method is called before the document is opened
- `OdmlibSerializationError` — raised when the model cannot be serialized to XML or JSON
- `OdmlibNamespaceError` — raised for namespace registration or lookup failures
- `OdmlibWarning`, `OdmlibDeprecationWarning`, `OdmlibInteroperabilityWarning` — warning hierarchy
- `ErrorCollector` — accumulates validation errors instead of raising on the first failure;
  `has_errors`, `add_error()`, `add_warning()`, `raise_if_errors()` API
- `ODMElement.validate()` method — unified validation entry point supporting both
  fail-fast (default) and collect-all-errors (`collect_errors=True`) modes
- All exceptions and `ErrorCollector` exported from `odmlib` package root
- `tests/test_exceptions.py` — 47 tests covering hierarchy, formatting, backward compat, and model integration
- `tests/test_collect_errors.py` — 10 tests covering fail-fast and collect-all-errors validation modes

#### Dataset-JSON v1.1 ODMElement Model
- New `odmlib/dataset_json_1_1/` package — spec-conformant Dataset-JSON v1.1 support using
  the ODMElement/descriptor pattern (one dataset per file, matching the v1.1 specification)
  - `DatasetJSON` — root element with `to_json()`, `from_json()`, `write_json()`, `read_json()`,
    `write_ndjson()`, `read_ndjson()`, `to_dict()`, `from_dict()`, `add_row()`, `add_column()`,
    `column_names` property
  - `Column` — column metadata with validated `dataType` and optional `targetDataType`,
    `length`, `displayFormat`, `keySequence`
  - `SourceSystem` — optional nested source system metadata object
  - `DatasetJSONElement` base class disables XML serialization (`to_xml()` raises
    `NotImplementedError`) and handles mixed list types in `to_dict()`
- New `odmlib/dataset_json_1_1/define_flattener.py` — converts Define-XML v2.1 metadata into
  11 tabular Dataset-JSON datasets (study, standards, datasets, variables, value_level,
  where_clauses, methods, comments, documents, codelists, codelist_terms)
  - `DefineFlattener.flatten_all()` returns dict of dataset name → DatasetJSON
  - `DefineFlattener.write_all(output_dir)` writes individual JSON files
  - O(1) ItemDef and WhereClauseDef lookups via index
  - `_safe_get()` utility for traversing deeply nested optional attributes
- New `odmlib/dataset_json_1_1/converter.py` — bidirectional Dataset-XML ↔ Dataset-JSON v1.1
  - `dataset_xml_to_dataset_json(odm_obj)` returns dict[str, DatasetJSON] (one per ItemGroupOID)
  - `dataset_json_to_dataset_xml(dataset_json, model)` converts back to Dataset-XML
- Updated `odmlib/dataframe.py` — Pandas integration for the new model
  - `dataset_json_to_dataframe()` — DatasetJSON v1.1 → DataFrame
  - `define_metadata_to_dataframes(odm_root)` — Define-XML v2.1 → dict of DataFrames
  - `dataframe_to_dataset_json(df, name, label, oid)` — DataFrame → DatasetJSON v1.1
- `DatasetJSON`, `Column`, `SourceSystem`, `DefineFlattener`, `dataset_xml_to_dataset_json`,
  `dataset_json_to_dataset_xml` exported from `odmlib` package root
- New how-to guide: `docs/source/guides/dataset_json.rst`
- New API reference page: `docs/source/odmlib.dataset_json_1_1.rst`
- New tests: `tests/test_dataset_json_1_1_model.py` (68 tests),
  `tests/test_define_flattener.py` (45 tests),
  `tests/test_dataset_json_1_1_converter.py` (21 tests),
  `tests/test_dataframe_phase3.py` (39 tests)

#### Interoperability and Format Support
- New `odmlib/dataframe.py` — optional Pandas DataFrame integration
  - `metadata_to_dataframe(mdv, element_type, attributes=None)` — exports odmlib metadata
    elements (ItemDef, ItemGroupDef, CodeList, etc.) as a DataFrame
  - `clinical_data_to_dataframe(clinical_data, item_group_oid)` — flattens ODM 1.3.2
    hierarchical clinical data (SubjectData → StudyEventData → FormData → ItemGroupData)
    into a tabular DataFrame
  - `dataset_to_dataframe(clinical_data)` — flattens Dataset-XML 1.0.1 ClinicalData
    (flat structure, no SubjectData) into a DataFrame
  - `dataframe_to_items(df, model_module, element_type, column_mapping=None)` — creates
    odmlib element instances from a DataFrame (one row per element); skips invalid rows
  - Graceful degradation: importing the module always succeeds; calling any function
    raises `ImportError` with install hint when pandas is absent
- Optional dependency group `dataframe` added to `pyproject.toml`:
  `pip install odmlib[dataframe]` installs pandas ≥ 1.5
- pandas ≥ 1.5 added to the `dev` dependency group so the full test suite
  runs against pandas in CI development environments
- New `tests/test_dataframe.py` — tests for DataFrame integration
  (skipped automatically when pandas is not installed)
- New how-to guide: `docs/source/guides/interoperability.rst`
- New API reference page: `odmlib.dataframe` added to Sphinx `index.rst`

#### Packaging Modernization
- `pyproject.toml` for modern Python packaging (replaces `setup.py` as primary config)
- GitHub Actions CI: automated testing on Python 3.9–3.13
- GitHub Actions: automated PyPI publishing on tagged releases
- `CHANGELOG.md` for tracking changes going forward
- Semantic versioning policy starting at 0.2.0

### Changed

#### Exception Hierarchy: OdmlibSchemaValidationError
- `OdmlibSchemaValidationError` now inherits from `OdmlibValidationError`
  (and therefore from `OdmlibError`). Previously it inherited only from
  `Exception` and was excluded from the unified hierarchy. A single
  `except OdmlibValidationError` now catches both XSD violations raised by
  `ODMSchemaValidator.validate_file()` and in-memory model validation
  failures (required-attr, OID, conformance, element order).
- The class has moved from `odmlib/odm_parser.py` to `odmlib/exceptions.py`.
  `from odmlib.odm_parser import OdmlibSchemaValidationError` continues to
  work via re-export — no migration required for existing callers.
- Also exported from the package root: `from odmlib import OdmlibSchemaValidationError`.
- Backward compatibility: `ex.args[0]` still returns the wrapped
  `xmlschema` exception, so callers using `ex.args[0].msg` are unaffected.
  The wrapped exception is also accessible via the new `ex.wrapped`
  attribute.

#### Minimum Python Version
- Bumped minimum supported Python version from 3.9 to 3.10. Python 3.9
  reached end-of-life in October 2025 and is no longer tested in CI.
  Users on 3.9 should upgrade; install requires `requires-python = ">=3.10"`.
- CI matrix now tests Python 3.10, 3.11, 3.12, and 3.13.
- Workflow hardening: `fail-fast: false` (all matrix versions report
  independently), action versions bumped to Node 24-compatible releases
  (`actions/checkout@v5`, `actions/setup-python@v6`,
  `peaceiris/actions-gh-pages@v4`), least-privilege `GITHUB_TOKEN`
  permissions, and a concurrency group so superseded runs on the same
  ref are cancelled.

#### Permissive Loading Mode
- `odmlib/descriptor.py`: `Descriptor.__get__` returns `None` for unset
  required attributes when `SKIP_REQUIRED` mode is active (previously
  always raised `OdmlibRequiredAttributeError`)
- `odmlib/odm_element.py`: `ODMElement.__init__` and `__setattr__`
  bypass unknown-attribute rejection and required-attribute enforcement
  when appropriate mode flags are active
- `odmlib/typed.py`: all 25 `__set__` methods check the current
  `ValidationMode` before raising validation exceptions
- `odmlib/context.py`: `open_odm()` and `open_define()` accept a new
  `permissive` parameter; `ODMContext` and `DefineContext` manage mode
  lifecycle in `__enter__`/`__exit__`

#### Structured odmlib Exceptions
- All ~70 `ValueError`/`TypeError` raises across 16 files replaced with structured odmlib exceptions
- `odmlib/odm_element.py`: `verify_order()` now raises `OdmlibElementOrderError` with a hint to use
  `reorder_object()`; `reorder_object()` issues an `OdmlibWarning` before silently reordering
- `odmlib/odm_1_3_2`, `odmlib/define_2_0`, `odmlib/define_2_1` conformance checkers now raise
  `OdmlibConformanceError` with structured `cerberus_errors` attribute instead of `ValueError(dict)`

#### Dynamic OID Ref/Def Generation
- New `odmlib/oid_generator.py` module with fully dynamic OID ref/def checking derived
  from model class introspection — eliminates manual maintenance of `oid_ref.py` files
- `DynamicOIDRef` class — drop-in replacement for the manual `OIDRef` classes with the
  same `add_oid()`, `add_oid_ref()`, `check_oid_refs()`, and `check_unreferenced_oids()` API
- `create_oid_checker(model_package, extra_skip_attrs=None, extra_skip_elems=None)` factory
  function — primary public API for creating OID checkers; exported from `odmlib` package root
- `odmlib/oid_generator_config.py` — per-model skip-attribute and skip-element configuration
- **ODM 2.0 OID checking** now supported for the first time via `create_oid_checker("odm_2_0")`
- Manual `OIDRef` classes in `rules/oid_ref.py` for all three model packages
  (`odm_1_3_2`, `define_2_0`, `define_2_1`) now emit `OdmlibDeprecationWarning` on
  instantiation; they remain functional and will be removed in v0.3.0
- `tests/test_oid_generator.py` — 57 new tests covering model introspection, mapping
  correctness, DynamicOIDRef behavior, end-to-end validation, and deprecation warnings

#### ARM 1.0 Model Support
- New `odmlib/arm_1_0/` package — CDISC Analysis Results Metadata (ARM) v1.0 model using
  the ODMElement/descriptor pattern
  - Supports ARM elements: `AnalysisResultDisplays`, `ResultDisplay`, `AnalysisResult`,
    `AnalysisDatasets`, `AnalysisDataset`, `AnalysisVariable`, `ProgrammingCode`, `Code`,
    `Documentation`, `AnalysisDocumentation`, and supporting elements
  - Integrates with Define-XML 2.1 for analysis results metadata
  - ARM namespace (`arm`) registered automatically on import

#### Valueset Regex Validation
- `odmlib/valueset.py`: `ValueSet.validate(value)` — validates a value against the
  valueset's allowed values, including regex pattern matching for string-type entries
- `odmlib/valueset.py`: `ValueSet.describe()` — returns a human-readable description
  of the valid values for error messages
- `odmlib/data/valuesets.json`: `MetaDataVersion.DefineVersion` converted from enumerated
  list to regex pattern `^2\.[01](\.\d+)?$` for flexible version matching
- `tests/test_valueset.py` — 30 tests for regex validation and describe functionality

#### Element Search Methods
- `ODMElement.find_all(element_type, attribute, value)` — find all matching child elements
  in a list attribute
- `ODMElement.find_by(**kwargs)` — find a child element matching multiple attribute criteria

#### ODMBuilder Fluent API
- New `odmlib/builder.py` — `ODMBuilder` class providing a fluent/chained API for building
  ODM documents programmatically with `add_study()`, `add_metadata_version()`,
  `add_item_group_def()`, `add_item_def()`, `add_code_list()`, and `build()` methods

#### Updated Packaging
- Unified version to `0.2.0` across `pyproject.toml`, `odmlib/__init__.py`, and `docs/source/conf.py`
- `odmlib/__version__` now read dynamically from installed package metadata via `importlib.metadata`
- Installation: `pip install -e ".[dev]"` replaces `python setup.py develop`
- Installation: `pip install -e .` replaces `python setup.py install`
- `requirements.txt` aligned to match `pyproject.toml` dependency minimum versions

#### `ODMSchemaValidator` requires an explicit schema choice
- `odmlib/odm_parser.py`: `ODMSchemaValidator.__init__` no longer silently
  defaults to `standard="odm"`, `version="1.3.2"`. The signature is now
  `(xsd_file=None, standard: Optional[str] = None, version: Optional[str] = None)`.
  Callers must provide either an `xsd_file` path, or both `standard` and
  `version`; otherwise a `ValueError` is raised at construction time. The
  silent ODM 1.3.2 fallback was a footgun — for example, a Define-XML 2.1
  document could be validated against the ODM 1.3.2 schema without any
  warning. Existing call sites that already pass `standard=` and `version=`
  explicitly are unaffected. The `ValueError` hint explicitly points users
  with custom or local schemas (anything not in
  `schema_manager._MAIN_SCHEMA`) at the `xsd_file=<path>` escape hatch, so
  they don't accidentally fall back to a packaged schema lookup that
  doesn't apply to them.
- `tests/test_odm_validator.py`: new `TestODMValidatorConstructorContract`
  class with 8 tests locking in the new error contract (no-args raises,
  hint mentions `xsd_file=`, partial-args raises, both-args works, xsd_file
  works, xsd_file precedence, custom out-of-tree xsd works).

#### Schema-Ordered Child Serialization in `to_xml()`
- `odmlib/odm_element.py`: `ODMElement.to_xml()` now emits child elements
  in model declaration order (driven by `_elems`) instead of attribute
  insertion order (`self.__dict__`). Previously, when a user assigned
  child attributes in an order that diverged from the schema declaration
  — for example mutating `igd.Description.TranslatedText` after the
  list-typed `ItemRef` had already been pre-populated by `__init__`, or
  assigning `igd.Class` last — the saved XML put `<Description>` after
  the `<ItemRef>` block and `<def:Class>` after `<ItemRef>` but before
  `<def:leaf>` only by coincidence of the `__dict__` ordering. Define-XML
  2.1 XSD validation rejected such files.
- The fix matches what `verify_order()` and `reorder_object()` already
  trusted: declaration order from the class body, captured by `ODMMeta`
  into `_elems`. Users no longer need to call `reorder_object()` before
  serializing — assignment order is fully decoupled from emission order.
- `tests/test_schema_ordered_serialization.py` — 7 tests pinning the new
  behaviour: ItemDef/ItemGroupDef children come out in schema order
  regardless of assignment order; the Define-XML 2.1 ItemGroupDef pattern
  from `notebooks/first_define.ipynb` (`Description` → `ItemRef*` →
  `def:Class` → `def:leaf`) is locked in; unset optional children are
  silently skipped; attribute serialization and `_content` emission are
  unchanged.

### Fixed

#### XML Loader Namespace Handling
- `XMLDefineLoader` namespace mismatch: the default
  `ns_uri` was set to a Define-XML 2.0 default regardless of `model_package`,
  causing `def:`-namespaced child of `MetaDataVersion`
  (`Standard`, `CommentDef`, `ValueListDef`, `WhereClauseDef`, `leaf`,
  …) to be dropped when loading Define-XML 2.1 documents (when no ns_uri was provided). 
  The `ns_uri` argument is now `Optional[str]` and, when omitted, derived
  from `model_package` (`define_2_0` → `…/v2.0`, `define_2_1` → `…/v2.1`).
  Explicit values still override the derived default.
- `XMLODMLoader` `ns_uri` parameter was dead code: the constructor
  accepted an `ns_uri` argument but `_set_namespace` used the
  default ODM 1.3 URI. The parameter is now stored on the loader and used by
  `_set_namespace`; default is derived from `model_package` (`odm_1_3_2`
  → `…/v1.3`, `odm_2_0` → `…/v2.0`).
- `XMLArmLoader._set_registry` documented in-place: ARM 1.0 is
  intentionally paired with ODM 1.3 and Define-XML 2.1, no behavior
  change.
- New regression suite: `tests/test_loader_ns_defaults.py` — 12 tests
  covering Define 2.0/2.1 derivation, ODM 1.3.2/2.0 derivation, explicit
  override behavior, fallback for unknown `model_package`, and the
  end-to-end Define-XML 2.1 OID-index regression that reproduced the
  original bug report.
- `XMLODMLoader.__init__` no longer mutates the global
  `NamespaceRegistry` Borg singleton at construction time. Pre-fix,
  `__init__` unconditionally called `_set_namespace(None)`, which
  registered `odm → self.nos_uri` immediately. When users passed a
  non-canonical wrapper URI (e.g. `library-xml/v1.0` for the CDISC
  Library CDASH endpoint), the canonical `odm → http://www.cdisc.org/ns/odm/v1.3`
  mapping was silently overwritten in the global Borg, breaking any code
  in the same process that depended on it. `XMLODMLoader.__init__` now
  mirrors `XMLDefineLoader.__init__`: it stores `self.ns_uri` but assigns
  an empty `NamespaceRegistry()` view to `self.nsr` and defers the actual
  prefix registration to `create_document` /
  `create_document_from_string`. `create_document` was also updated to
  call `_set_namespace(namespace_registry)` unconditionally so that the
  deferred registration still happens when no caller-supplied registry
  is provided. The `nsr=` constructor argument continues to be honored
  immediately.
- `tests/test_loader_ns_defaults.py`: added
  `TestODMLoaderConstructionDoesNotMutateBorg` (4 tests) covering the
  no-mutation contract, the canonical-URI symmetry case, the explicit
  `nsr=` constructor argument, and deferred-registration-at-parse-time;
  updated `test_odm_explicit_ns_uri_now_takes_effect` to trigger the
  deferred registration before asserting on `loader.nsr`.

#### Trailing Spaces Removed
- Trailing space bugs in `odmlib/odm_1_3_2/rules/oid_ref.py` `_init_def_ref()`:
  `"SignatureOID "` corrected to `"SignatureOID"` and `"ItemOID "` corrected to `"ItemOID"`;
  these would have caused silent failures in `check_unreferenced_oids()`

#### Packaging
- `MANIFEST.in` typo: `test/data` corrected to `tests/data`
- Version inconsistency: was 0.1.4 (`setup.py`), 0.1.2 (`__init__.py`), 0.1.0 (`docs/`)
- Missing `odmlib.odm_2_0` package in build configuration (now auto-discovered via `packages.find`)

### Deprecation Notice

In v0.2.x, odmlib validation and type exceptions dual-inherit from `ValueError`/`TypeError` so that
all existing `except ValueError` and `except TypeError` clauses continue to work unchanged.

**v0.3.0 breaking change:** The `ValueError`/`TypeError` base classes will be removed. Update any
`except ValueError` → `except OdmlibValidationError` and `except TypeError` → `except OdmlibTypeError`
before upgrading to v0.3.0.

The manual `OIDRef` classes in `odmlib/odm_1_3_2/rules/oid_ref.py`,
`odmlib/define_2_0/rules/oid_ref.py`, and `odmlib/define_2_1/rules/oid_ref.py` are deprecated
in v0.2.0 and will be removed in v0.3.0.  Migrate to `create_oid_checker()`:

```python
# Before (deprecated):
from odmlib.odm_1_3_2.rules.oid_ref import OIDRef
checker = OIDRef()

# After:
from odmlib.oid_generator import create_oid_checker
checker = create_oid_checker("odm_1_3_2")
```

## [0.2.0rc1] - 2026-05-20

Release candidate for 0.2.0. Its changes are listed under [0.2.0].

## [0.1.4] - Previous Release

- Last release using legacy `setup.py` packaging
- See git history for details

[Unreleased]: https://github.com/swhume/odmlib/compare/v0.2.1...HEAD
[0.2.1]: https://github.com/swhume/odmlib/compare/v0.2.0...v0.2.1
[0.2.0]: https://github.com/swhume/odmlib/compare/v0.1.4...v0.2.0
[0.2.0rc1]: https://github.com/swhume/odmlib/compare/v0.1.4...v0.2.0rc1
[0.1.4]: https://github.com/swhume/odmlib/releases/tag/v0.1.4
