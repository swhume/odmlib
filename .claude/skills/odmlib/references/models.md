# odmlib model packages

A *model package* is a Python module tree under `odmlib.<package>.model` whose classes
mirror the elements of one CDISC standard at one version. Picking the right package is the
first decision in any task. This file covers the packages this skill targets — ODM 1.3.2,
ODM 2.0, Define-XML 2.1, Dataset-JSON 1.1, and ARM 1.0 — plus the structural differences
that cause the most trouble.

## Quick selection

| You are working with… | Use package | Load with |
|---|---|---|
| An ODM 1.3.2 study/CRF metadata or clinical data file | `odm_1_3_2` | `open_odm` / `XMLODMLoader` |
| An ODM 2.0 file | `odm_2_0` | `open_odm(model_package="odm_2_0")` / `XMLODMLoader` |
| A Define-XML 2.1 data definition (`define.xml`) | `define_2_1` | `open_define` / `XMLDefineLoader(model_package="define_2_1")` |
| A Dataset-JSON 1.1 dataset | `dataset_json_1_1` | `DatasetJSON` model / JSON loader |
| Analysis Results Metadata (ARM 1.0) | `arm_1_0` | `XMLArmLoader` |

Other packages exist (`define_2_0`, `ct_1_1_1`, `dataset_1_0_1` for Dataset-XML) and load
the same way; they are simply outside this skill's primary scope.

## One rule that catches everyone: `Study`/`MetaDataVersion` shape

The single biggest portability trap between packages: whether `Study` and `MetaDataVersion`
are lists or single objects.

| Model | `Study` | `MetaDataVersion` | Access |
|---|---|---|---|
| `odm_1_3_2`, `odm_2_0` | list | list | `odm.Study[0].MetaDataVersion[0]` |
| `define_2_1`, `arm_1_0` | single object | single object | `define.Study.MetaDataVersion` |

ODM allows multiple studies and metadata versions per file, so both are lists. Define-Xml
and ARM describe exactly one study/version, so both are plain objects — indexing them with
`[0]` raises. Children *within* an MDV (`ItemGroupDef`, `ItemDef`, `CodeList`, …) are lists
in every model.

## ODM 1.3.2 (`odm_1_3_2`) — the default

The reference model. Study identity is carried in a `GlobalVariables` element:

```python
import odmlib.odm_1_3_2.model as ODM
study = ODM.Study(OID="ST.1")
study.GlobalVariables = ODM.GlobalVariables(
    StudyName=ODM.StudyName(_content="My Study"),
    StudyDescription=ODM.StudyDescription(_content="…"),
    ProtocolName=ODM.ProtocolName(_content="PROTO-1"),
)
```

Common metadata classes: `ODM`, `Study`, `GlobalVariables`, `BasicDefinitions`,
`MeasurementUnit`, `MetaDataVersion`, `Protocol`, `StudyEventDef`, `StudyEventRef`,
`FormDef`, `FormRef`, `ItemGroupDef`, `ItemGroupRef`, `ItemDef`, `ItemRef`, `CodeList`,
`CodeListItem`, `EnumeratedItem`, `Decode`, `MethodDef`, `ConditionDef`, `RangeCheck`,
`Alias`, `Description`, `Question`, `TranslatedText`, `CodeListRef`, `MeasurementUnitRef`.
Clinical-data classes (`ClinicalData`, `SubjectData`, `StudyEventData`, `FormData`,
`ItemGroupData`, `ItemData`, …) also exist; the metadata side is the best-tested.

Note (documented library limitation): the packaged ODM 1.3.2 model does not include
`ItemData[Type]` or `ds:Signature`.

## ODM 2.0 (`odm_2_0`) — structurally different

The ODM v2.0 standard is final, and odmlib models the whole XSD: metadata, study design,
AdminData, ClinicalData, ReferenceData and Association (149 elements, 149 classes). odmlib
still marks its 2.0 model draft, and the spec's JSON representation is draft. 2.0 differs
from 1.3.2 in ways that break naive code reuse:

- **No `GlobalVariables`.** `StudyName` and `ProtocolName` are scalar attributes on
  `Study`, and the study description is an object-valued `Description` element.
- **No `FormDef`/`FormRef`.** A form is an `ItemGroupDef` with `Type="Form"`, referenced
  from `StudyEventDef` by `ItemGroupRef`. A form holds its sections the same way: an
  `ItemGroupDef` (`Type="Section"`) referenced by an `ItemGroupRef` inside the form's
  `ItemGroupDef`.
- **No `BasicDefinitions`/`MeasurementUnit`.** Point `ItemRef/@UnitsItemOID` at the item
  that holds the unit. `Origin` sits on `ItemRef` and `ItemGroupDef`, not on `ItemDef`.
- **The protocol and study design are elements:** `Protocol` (`StudySummary`,
  `StudyStructure` with `Arm`/`Epoch`, `TrialPhase`, `StudyTimings`, objectives, endpoints,
  estimands, inclusion/exclusion criteria), `StudyEventGroupDef`, and `WorkflowDef`.
- Adds elements like `Include`, `Standards`, `Coding`, `Definition`, `Prompt`,
  `CRFCompletionInstructions`, `ImplementationNotes`, `CDISCNotes`, `SourceItems`,
  `CommentDef`, `Leaf`, `ValueListDef`, `WhereClauseDef`.
- **Interleaved children.** `ItemGroupDef`'s `ItemGroupRef`/`ItemRef`,
  `StudyEventGroupDef`'s `StudyEventGroupRef`/`StudyEventRef`, `WorkflowDef`'s
  `Transition`/`Branching` and `ItemGroupData`'s nested `ItemGroupData`/`ItemData` may
  alternate. The per-type lists still work, but they share one order: a loaded document
  keeps its order, and appending to either list adds at the end. Read the combined order
  with `igd.children("ItemRef", "ItemGroupRef")` — don't concatenate the two lists, which
  loses it. ODM 2.0 JSON keeps one array per type, so a JSON round trip does not carry the
  interleaving; set `OrderNumber` on the refs if the order matters.
- **XHTML text.** `TranslatedText.div` holds an `xhtml:div` child as a markup string
  (`'<div xmlns="http://www.w3.org/1999/xhtml"><p>…</p></div>'`); plain text stays in
  `_content`, which may also be empty. `TranslatedText/@Type` is `text/plain`, or
  `application/xhtml+xml` for text with a `div`.

### Clinical data, reference data and associations

| Element | Holds |
|---|---|
| `ClinicalData` (`StudyOID`, `MetaDataVersionOID`) | `SubjectData*`, `ItemGroupData*`, then `AuditRecord`, `Signature`, `Annotation*`, `Query*` |
| `SubjectData` (`SubjectKey`) | `InvestigatorRef`, `SiteRef`, `StudyEventData*`, then the audit children |
| `StudyEventData` (`StudyEventOID`, `StudyEventRepeatKey`) | `ItemGroupData*` directly — **there is no `FormData`** |
| `ItemGroupData` (`ItemGroupOID`, `ItemGroupRepeatKey`, `ItemGroupDataSeq`) | nested `ItemGroupData*` and `ItemData*`, interleaved |
| `ItemData` (`ItemOID`, `IsNull`) | `Value*` children (`SeqNum`, text) — **no `ItemData/@Value`** |
| `ReferenceData` | `ItemGroupData*` for reference data, e.g. lab ranges |
| `Association` | exactly two `KeySet`s and an `Annotation` |

Every level ends with `AuditRecord`, `Signature`, `Annotation*` and `Query*` (no
`AuditRecords`/`Signatures`/`Annotations` containers, unlike 1.3.2). `ClinicalData`,
`SubjectData`, `StudyEventData` and `ItemGroupData` iterate one level down (`for subject in
clinical_data`) and are always truthy. Load one with `loader.ClinicalData(idx=0)` or
`loader.ReferenceData(idx=0)`. `odmlib.dataframe.clinical_data_to_dataframe(clinical_data,
item_group_oid)` (needs pandas) gives one row per `ItemGroupData` of that ItemGroupDef,
nested ones included; several `Value`s give a list, `IsNull="Yes"` gives `None`.

For a data-only file (its metadata in another file), check OIDs with
`create_oid_checker("odm_2_0", extra_skip_attrs=oid_generator_config.ODM_20_DATA_ONLY_SKIP_ATTRS)`,
and give the business-rule checker the metadata: `create_rule_checker("odm_2_0",
metadata=metadata_odm)`.

### Where the spec and the XSD disagree

odmlib follows the XSD. A value the spec prose allows but the XSD does not, such as
`ODM/@FileType="Query"`, is rejected on a strict load. The odm-v2 skill's
`reference/discrepancies.md` lists every such conflict; spec rules the XSD cannot express
are available as opt-in business rules (`validation.md`). The one deliberate departure:
odmlib accepts `Standard/@Name="CDASHIG"`, which the XSD's closed enumeration rejects, so
`ODMSchemaValidator` fails a document that uses it.

The `ODMBuilder` constructs the correct metadata shape for whichever package you pass, and
has ODM 2.0 methods for standards, comments, documents, value-level metadata, origins and
coding (`examples/build_odm_v2.py`). If you construct raw objects, do not copy a 1.3.2 study
skeleton — build the 2.0 shape.

## Define-XML 2.1 (`define_2_1`) — an ODM extension

Define-XML is ODM plus a `def:` namespace and Define-specific elements. Load it as
**Define**, not ODM, and remember `Study`/`MetaDataVersion` are single objects here:

```python
from odmlib.context import open_define
with open_define("define.xml") as define:                 # model_package="define_2_1" default
    mdv = define.Study.MetaDataVersion                    # single objects — no [0]
    print(len(mdv.ItemGroupDef), len(mdv.ItemDef), len(mdv.CodeList))
```

With the explicit loader, set the version — the Define loader's own default is `define_2_0`:

```python
loader = LD.ODMLoader(DL.XMLDefineLoader(model_package="define_2_1"))
```

Define-2.1-specific classes include: `ItemGroupDef`/`ItemDef` (extended with Define
attributes), `ValueListDef`, `ValueListRef`, `WhereClauseDef`, `WhereClauseRef`,
`CommentDef`, `MethodDef`, `Origin`, `CodeList` (with `ExternalCodeList`), `leaf`, `title`,
`DocumentRef`, `PDFPageRef`, `AnnotatedCRF`, `SupplementalDoc`, `Standards`/`Standard`,
`Class`/`SubClass`. The URI bound to the `def:` prefix is
`http://www.cdisc.org/ns/def/v2.1`.

### The SubClass hierarchy (Define-XML 2.1 and ODM 2.0)

`SubClass` is an **empty** element in both XSDs, so a multi-level class hierarchy is never
nested. Each `SubClass` names its parent in `ParentClass`; one without `ParentClass` sits
directly under the `Class`:

```python
klass = DEF.Class(Name="BASIC DATA STRUCTURE", SubClass=[
    DEF.SubClass(Name="TIME-TO-EVENT"),
    DEF.SubClass(Name="MEDICAL DEVICE TIME-TO-EVENT", ParentClass="TIME-TO-EVENT")])
klass.subclass_tree()
# {"BASIC DATA STRUCTURE": {"TIME-TO-EVENT": {"MEDICAL DEVICE TIME-TO-EVENT": {}}}}
klass.SubClass[1].parent_chain(klass)    # the Class is passed in: no back reference
# ["MEDICAL DEVICE TIME-TO-EVENT", "TIME-TO-EVENT", "BASIC DATA STRUCTURE"]
```

Both helpers raise `OdmlibValidationError` for a duplicate SubClass name, a `ParentClass`
that names neither the Class nor a SubClass, or a cycle; the business rules
`DEF21-SC01/SC02` and `ODM20-SC01/SC02` report the same problems without raising. In
Define-XML 2.1 the `Class`/`SubClass` names are *open* value sets: the CT terms are listed,
and a newer term still loads. `DefineFlattener` keeps every SubClass in its `subclasses`
dataset, so the hierarchy survives a flatten/build round trip.

**A Define-XML document's *default* (unprefixed) namespace is the ODM one**, not the Define one
— the root element is `ODM`, and `def:` is an additional prefix layered on top:

```xml
<ODM xmlns="http://www.cdisc.org/ns/odm/v1.3"
     xmlns:def="http://www.cdisc.org/ns/def/v2.1"
     xmlns:xlink="http://www.w3.org/1999/xlink" ...>
```

So a serialized Define-XML document resolves its root to `{http://www.cdisc.org/ns/odm/v1.3}ODM`,
and only `def:`-prefixed elements (`def:leaf`, `def:ValueListDef`, …) land in the Define
namespace. Expecting the Define URI to be the default is a common source of failed XPath
lookups and wrong XSD pairings.

## Dataset-JSON 1.1 (`dataset_json_1_1`)

One dataset per file. The root `DatasetJSON` object carries file/study metadata, a list of
`Column` definitions, and `rows` as arrays of values in column order. Foreign keys
(`studyOID`, `metaDataVersionOID`, `itemGroupOID`) point back at ODM/Define-XML. Required
fields: `datasetJSONCreationDateTime`, `datasetJSONVersion`, `itemGroupOID`, `records`,
`name`, `label`. See `dataset-json.md`.

## ARM 1.0 (`arm_1_0`)

Analysis Results Metadata layered on Define-XML. Adds `AnalysisResultDisplays`,
`ResultDisplay`, `AnalysisResult`, `AnalysisDatasets`/`AnalysisDataset`, `AnalysisVariable`,
`Documentation`, `ProgrammingCode`, `Code` on top of the Define-style `MetaDataVersion`
(so `Study`/`MetaDataVersion` are single objects, as in Define). Load through the same
`ODMLoader` facade with the ARM loader and its namespace:

```python
import odmlib.arm_loader as AL
import odmlib.loader as LD
loader = LD.ODMLoader(AL.XMLArmLoader(model_package="arm_1_0",
                                      ns_uri="http://www.cdisc.org/ns/arm/v1.0"))
loader.open_odm_document("definev21-adam.xml")
odm = loader.root()
mdv = odm.Study.MetaDataVersion
ard = mdv.AnalysisResultDisplays            # container; supports len()/index/iter
```

odmlib **bundles** an ARM XSD, so schema-validate ARM without any download:

```python
from odmlib.odm_parser import ODMSchemaValidator
validator = ODMSchemaValidator(standard="arm", version="1.0-define2.1")
validator.validate_file("define-adam.xml")
```

Use `("arm","1.0-define2.1")` for a Define-XML 2.1 document — the pairing `arm_1_0` models —
and `("arm","1.0")` for a Define-XML 2.0 one. They are not interchangeable: the `def:`
namespace URI differs, so the wrong pairing rejects the document. Both are supersets of
their base Define-XML schema, so they also validate ARM-free Define-XML. The object-model +
OID validation (`validate(...)`) needs no schema files and works on ARM as on any model.

## Namespace URIs (for `ns_uri=` on explicit loaders)

ODM's URI is the *default* namespace in every one of these documents, including Define-XML and
ARM; the others are prefix bindings.

- ODM 1.3.2 (default, unprefixed): `http://www.cdisc.org/ns/odm/v1.3`
- Define-XML 2.1 (`def:` prefix): `http://www.cdisc.org/ns/def/v2.1`
- ARM 1.0 (`arm:`): `http://www.cdisc.org/ns/arm/v1.0`
- CT-XML: `http://ncicb.nci.nih.gov/xml/odm/EVS/CDISC`

The loaders derive these from the model package automatically when `ns_uri=None`; override
only for non-standard namespaces or custom extensions.

## Custom / proprietary extensions

odmlib is designed for extending these models. The pattern (see the `acme_odm_1_0` example
in the odmlib_examples repo) is a small local model package:

1. Register each custom namespace at import time:
   `odmlib.ns_registry.NamespaceRegistry(prefix="acme", uri="http://…")`.
2. Subclass the relevant model classes. The loader instantiates by class name and only
   recurses into child descriptors declared in a class's *own* `__dict__`, so each extension
   class must re-declare the base children it should carry (e.g. `Name = ODM.ItemDef.Name`),
   and add new attributes with `odmlib.typed.<Type>(namespace="acme")`.
3. Load with the extension package and `local_model=True`:
   `OL.XMLODMLoader(model_package="acme_odm_1_0", ns_uri=ODM_NS, local_model=True)` — this
   imports the model by name from the working directory rather than from inside odmlib.

For OID checking on an extension, pass `extra_skip_attrs` / `extra_skip_elems` to
`create_oid_checker` for attributes/elements that carry OID-shaped values but are not true
defs/refs. See `validation.md`.
