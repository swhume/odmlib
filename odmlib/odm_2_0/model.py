import odmlib.odm_element as OE
import odmlib.typed as T
import odmlib.ns_registry as NS
import odmlib.subclass_hierarchy as SH

#: Namespace prefixes this model uses besides its default ``odm`` namespace.
AUXILIARY_NAMESPACES = {
    "xs": "http://www.w3.org/2001/XMLSchema-instance",
    "xml": "http://www.w3.org/XML/1998/namespace",
    "xlink": "http://www.w3.org/1999/xlink",
}


def register_namespaces():
    """Register the auxiliary namespace prefixes this model uses (not its default).

    The model registers them once, when it is imported, and
    ``NamespaceRegistry.reset()`` removes them again. The loaders call this from
    ``create_document`` so that a document loaded after a reset still resolves
    and declares these prefixes. Safe to call repeatedly. Registering the
    default namespace is the loader's job.

    .. versionadded:: 0.3.0
    """
    for prefix, uri in AUXILIARY_NAMESPACES.items():
        NS.NamespaceRegistry(prefix=prefix, uri=uri)


NS.NamespaceRegistry(prefix="odm", uri="http://www.cdisc.org/ns/odm/v2.0", is_default=True)
register_namespaces()


class TranslatedText(OE.ODMElement):
    """A piece of text in a specific language, used inside Description and similar elements.

    The XSD types TranslatedText as ``mixed="true"`` with an optional
    ``xhtml:div`` child, so the text may be plain or marked up as XHTML. The
    text before the div is ``_content``; the div, and any text after it, is
    held as one markup string in ``div``. Both round-trip through XML and JSON::

        TranslatedText(lang="en", Type="application/xhtml+xml",
                       div='<div xmlns="http://www.w3.org/1999/xhtml"><p>Weight</p></div>')

    ``div`` is stored in a canonical form that declares its own XHTML namespace,
    so it is written correctly whatever namespaces are registered. Markup written
    without a namespace (``"<div><p>Weight</p></div>"``) is placed in the XHTML
    namespace.

    .. versionchanged:: 0.3.0
       ``_content`` is optional (``<TranslatedText/>`` is schema-valid), the
       ``xhtml:div`` child is preserved in ``div`` instead of being dropped on
       load, and ``lang`` must be an ``xs:language`` code.

    Attributes:
        lang (str): BCP 47 language tag (xml:lang attribute), e.g. "en".
        Type (str, required): Media-type qualifier for the text (XSD type
            ``text``, free-text, ``use="required"``). The spec allows only
            ``"text/plain"`` and ``"application/xhtml+xml"`` (the latter for
            text marked up with ``div``); odmlib accepts any XSD-valid value.
            Required by the ODM 2.0 schema.
        _content (str): The text content, or the text before ``div``.
        div (str): The ``xhtml:div`` child as markup, plus any text after it.
    """

    lang = T.Language(namespace="xml")
    Type = T.String(required=True)
    _content = T.String(required=False)
    div = T.XHTMLDiv()


class Description(OE.ODMElement):
    """A human-readable description composed of one or more language-tagged text blocks.

    Attributes:
        TranslatedText (list, required): One or more TranslatedText children
            providing the description in different languages.
    """

    TranslatedText = T.ODMListObject(required=True, element_class=TranslatedText)


class Title(OE.ODMElement):
    _content = T.String(required=False)


class Leaf(OE.ODMElement):
    """A document location referenced by DocumentRef/@LeafID.

    Attributes:
        ID (str, required): Identifier targeted by DocumentRef/@LeafID.
        href (str, required): URL of the document (``xlink:href``).
        Title (required): Human-readable document title.
    """

    ID = T.ID(required=True)
    href = T.String(required=True, namespace="xlink")
    Title = T.ODMObject(required=True, element_class=Title)


class PDFPageRef(OE.ODMElement):
    Type = T.ValueSetString(required=True)
    PageRefs = T.String()
    FirstPage = T.PositiveInteger()
    LastPage = T.PositiveInteger()
    Title = T.String()


class DocumentRef(OE.ODMElement):
    """A reference to a Leaf carrying the location of a supporting document.

    .. versionchanged:: 0.2.1
       The attribute was renamed ``leafID`` -> ``LeafID`` to match
       ``DocumentRefAttributeDefinition`` in the ODM 2.0 XSD. The lower-case
       spelling made every odm_2_0 document containing a DocumentRef fail
       schema validation. ODM 2.0's ``SourceItem`` keeps a lower-case
       ``leafID``, and Define-XML's DocumentRef is unaffected.

    Attributes:
        LeafID (str, required): ID of the Leaf holding the document location.
        PDFPageRef (list): Page references within the referenced PDF.
    """

    LeafID = T.IDRef(required=True)
    PDFPageRef = T.ODMListObject(element_class=PDFPageRef)


class AnnotatedCRF(OE.ODMElement):
    """References to the annotated CRF documents for a MetaDataVersion.

    Attributes:
        DocumentRef (list, required): One or more document references.
    """

    DocumentRef = T.ODMListObject(required=True, element_class=DocumentRef)


class SupplementalDoc(OE.ODMElement):
    """References to supplemental documents for a MetaDataVersion.

    Attributes:
        DocumentRef (list, required): One or more document references.
    """

    DocumentRef = T.ODMListObject(required=True, element_class=DocumentRef)


class CommentDef(OE.ODMElement):
    """A reusable comment referenced by the CommentOID attributes in the metadata.

    .. versionchanged:: 0.2.1
       Aligned with the ODM 2.0 XSD: ``Description`` became required
       (``minOccurs="1"``) and ``DocumentRef`` became a list
       (``maxOccurs="unbounded"``); it previously held a single reference.

    Attributes:
        OID (str, required): Unique identifier, targeted by CommentOID.
        Description (required): The comment text.
        DocumentRef (list): References to documents supporting the comment.
    """

    OID = T.OID(required=True)
    Description = T.ODMObject(required=True, element_class=Description)
    DocumentRef = T.ODMListObject(element_class=DocumentRef)


class Coding(OE.ODMElement):
    """A code from an external coding system (MedDRA, SNOMED CT, LOINC, CDISC CT...).

    .. note::
       ``CommentOID`` is typed differently by the two ODM v2.0 sources. The XSD makes
       it free ``text``, so odmlib loads any value, including ``""``. The specification
       calls it a reference to a ``CommentDef``, so
       :func:`~odmlib.oid_generator.create_oid_checker` checks it as one and
       ``verify_oids`` reports a value that names no ``CommentDef``. odmlib keeps
       both behaviours deliberately.

    Attributes:
        Code (str): The code value.
        System (str, required): The coding system, e.g. a URI or name.
        SystemName (str): Human-readable name of the system.
        SystemVersion (str): Version of the system.
        Label (str): Human-readable label for the code.
        href (str): URL for the code or system.
        ref (str): Reference to the code within the system.
        CommentOID (str): The CommentDef that comments on this coding (see note).
    """

    Code = T.String(required=False)
    System = T.String(required=True)
    SystemName = T.String()
    SystemVersion = T.String()
    Label = T.String()
    href = T.String()
    ref = T.String()
    # the XSD types Coding/@CommentOID as free text, not oidref, so "" is valid
    CommentOID = T.String(required=False)


class Alias(OE.ODMElement):
    """An alternative name or identifier for an ODM element in an external context.

    Attributes:
        Context (str, required): The context in which the alias applies,
            e.g. the name of an external system or standard.
        Name (str, required): The alias value in that context.
    """

    Context = T.String(required=True)
    Name = T.String(required=True)


# class StudyDescription(OE.ODMElement):
#     Description = T.ODMObject(element_class=Description, required=True)


# class ProtocolName(OE.ODMElement):
#     _content = T.String(required=True)
#
#
# class StudyName(OE.ODMElement):
#     _content = T.String(required=True)


class Include(OE.ODMElement):
    """Includes the metadata from another study's MetaDataVersion into this one.

    Attributes:
        StudyOID (str, required): OID reference to the study whose metadata
            is being included.
        MetaDataVersionOID (str, required): OID reference to the specific
            MetaDataVersion being included.
        href (str): URL of the document holding the included metadata.
    """

    StudyOID = T.OIDRef(required=True)
    MetaDataVersionOID = T.OIDRef(required=True)
    href = T.String()


class Standard(OE.ODMElement):
    """A CDISC standard a MetaDataVersion conforms to.

    .. versionchanged:: 0.2.1
       ``Name``, ``Type``, ``PublishingSet`` and ``Status`` are value-set
       checked. All four have enumerated XSD types but were modelled as plain
       strings, so ``Standard(Type="Nonsense")`` built without complaint.
       ``Status`` is an *extensible* vocabulary in the XSD (a union with
       ``xs:string``), so its listed terms are documentation and other values
       are still accepted.

    .. versionchanged:: 0.3.0
       ``Name`` accepts ``"CDASHIG"``, which CDASH CRFs need.

    .. note::

       ``CDASHIG`` is not in the bundled ODM 2.0 XSD's closed ``StandardName``
       enumeration, so a document that uses it loads and round-trips in odmlib
       but fails :class:`~odmlib.odm_parser.ODMSchemaValidator`. The spec types
       ``Name`` as text drawn from an extensible CT codelist; odmlib keeps the
       official XSD unpatched. See ``ODM20_SPEC_ISSUES.md``.

    Attributes:
        OID (str, required): Unique identifier.
        Name (str, required): The standard, e.g. "SDTMIG", "CDISC/NCI", "CDASHIG".
        Type (str, required): "IG" for an implementation guide, "CT" for
            controlled terminology.
        PublishingSet (str): The publishing set, e.g. "SDTM", "ADaM".
        Version (str, required): Version of the standard.
        Status (str, required): Development status, e.g. "Final"; extensible.
        CommentOID (str): OID of an associated CommentDef.
    """

    OID = T.OID(required=True)
    Name = T.ValueSetString(required=True)
    Type = T.ValueSetString(required=True)
    PublishingSet = T.ValueSetString(required=False)
    Version = T.String(required=True)
    Status = T.ValueSetString(required=True)
    CommentOID = T.OIDRef(required=False)


class Standards(OE.ODMElement):
    Standard = T.ODMListObject(required=True, element_class=Standard)


class StudyEventRef(OE.ODMElement):
    """A reference to a StudyEventDef within a Protocol or ExceptionEvent.

    Attributes:
        StudyEventOID (str, required): OID of the referenced StudyEventDef.
        OrderNumber (int): Position of this event in the sequence (a positive integer).
        Mandatory (str, required): Whether collection of this event is
            mandatory ("Yes" or "No").
        CollectionExceptionConditionOID (str): OID of a ConditionDef that,
            when true, suppresses collection of this event.
    """

    StudyEventOID = T.OIDRef(required=True)
    OrderNumber = T.PositiveInteger(required=False)
    Mandatory = T.ValueSetString(required=True)
    CollectionExceptionConditionOID = T.OIDRef()


class WorkflowRef(OE.ODMElement):
    WorkflowOID = T.OIDRef(required=True)


class Arm(OE.ODMElement):
    """Defines a study arm (treatment arm) in the trial design.

    Attributes:
        OID (str, required): Unique identifier.
        Name (str, required): Human-readable name of the arm.
        Description: Optional description.
        WorkflowRef: Reference to the workflow that defines this arm's event
            sequence.
    """

    OID = T.OID(required=True)
    Name = T.Name(required=True)
    Description = T.ODMObject(element_class=Description)
    WorkflowRef = T.ODMObject(element_class=WorkflowRef)


class Epoch(OE.ODMElement):
    """Defines a study epoch (a named period of the trial).

    Attributes:
        OID (str, required): Unique identifier.
        Name (str, required): Human-readable name of the epoch.
        SequenceNumber (int, required): Ordinal position of this epoch in the
            overall trial timeline.
        Description: Optional description.
    """

    OID = T.OID(required=True)
    Name = T.Name(required=True)
    SequenceNumber = T.PositiveInteger(required=True)
    Description = T.ODMObject(element_class=Description)


class StudyStructure(OE.ODMElement):
    """Defines the high-level arms and epochs that constitute the study design.

    Attributes:
        Description: Optional description of the study structure.
        Arm (list): One or more arms (treatment groups) in the trial.
        Epoch (list): One or more epochs (time periods) in the trial.
        WorkflowRef: Reference to the workflow associated with the overall
            study structure.
    """

    Description = T.ODMObject(element_class=Description)
    Arm = T.ODMListObject(element_class=Arm)
    Epoch = T.ODMListObject(element_class=Epoch)
    WorkflowRef = T.ODMObject(element_class=WorkflowRef)


class ItemGroupRef(OE.ODMElement):
    """A reference to an ItemGroupDef within a StudyEventDef or ItemGroupDef.

    In ODM 2.0 the FormDef/FormRef layer is removed; StudyEventDef
    references ItemGroupDef directly via ItemGroupRef.

    Attributes:
        ItemGroupOID (str, required): OID of the referenced ItemGroupDef.
        OrderNumber (int): Position of this item group in the sequence (a positive
            integer).
        Mandatory (str, required): Whether collection of this item group is
            mandatory ("Yes" or "No").
        CollectionExceptionConditionOID (str): OID of a ConditionDef that,
            when true, suppresses collection of this item group.
    """

    ItemGroupOID = T.OIDRef(required=True)
    MethodOID = T.OIDRef()
    OrderNumber = T.PositiveInteger(required=False)
    Mandatory = T.ValueSetString(required=True)
    CollectionExceptionConditionOID = T.OIDRef()


class StudyEventDef(OE.ODMElement):
    """ represents ODM v2.0 StudyEventDef and can serialize as JSON or XML """

    OID = T.OID(required=True)
    Name = T.Name(required=True)
    Repeating = T.ValueSetString(required=True)
    Type = T.ValueSetString(required=True)
    Category = T.String(required=False)
    CommentOID = T.OIDRef(required=False)
    Description = T.ODMObject(element_class=Description)
    ItemGroupRef = T.ODMListObject(element_class=ItemGroupRef)
    WorkflowRef = T.ODMObject(element_class=WorkflowRef)
    Coding = T.ODMListObject(element_class=Coding)
    Alias = T.ODMListObject(element_class=Alias)

    def __len__(self):
        """ returns the number of ItemGroupRefs in an StudyEventDef object as the length """
        return len(self.ItemGroupRef)

    def __getitem__(self, position):
        """
        creates an iterator from an StudyEventDef object that returns the ItemGroupRef in position
        """
        return self.ItemGroupRef[position]

    def __iter__(self):
        return iter(self.ItemGroupRef)


class Selection(OE.ODMElement):
    """A path expression selecting a value within a Resource.

    .. versionadded:: 0.2.1
       Added so SourceItem can satisfy the ODM 2.0 XSD. The path previously
       lived on the non-XSD ``SourceItem.Path`` attribute.

    Attributes:
        Path (str, required): Path expression locating the source value.
    """

    Path = T.String(required=True)


class Resource(OE.ODMElement):
    """A named source of data referenced by a SourceItem.

    .. versionadded:: 0.2.1
       Added so SourceItem can satisfy the ODM 2.0 XSD, where Resource is a
       required child element. Its Name/Attribute/Label previously lived on
       the non-XSD ``SourceItem`` attributes of the same names.

    Attributes:
        Type (str, required): Kind of resource, e.g. a system or file type.
        Name (str, required): Name of the source resource.
        Attribute (str): Name of the source attribute within the resource.
        Label (str): Human-readable label for the resource.
        Selection (list): Path expressions locating values in the resource.
    """

    Type = T.String(required=True)
    Name = T.Name(required=True)
    Attribute = T.String()
    Label = T.String()
    Selection = T.ODMListObject(element_class=Selection)


class SourceItem(OE.ODMElement):
    """Identifies the source of an item's data within an Origin element.

    .. versionchanged:: 0.2.1
       Aligned with the ODM 2.0 XSD. The attribute set now matches
       SourceItemAttributeDefinition: ``leadID`` was corrected to ``leafID``
       (and retyped from IDRef to OIDRef, matching ``type="oidref"``), and
       the missing ``ItemOID``, ``MetaDataVersionOID``, ``StudyOID`` and
       ``Name`` were added.

       The content model was corrected too. ``Resource``, ``Attribute``,
       ``Path`` and ``Label`` were **removed as attributes** -- they appear
       nowhere in the XSD -- and replaced by the required ``Resource`` child
       element (``minOccurs="1"``), which carries ``Type``/``Name``/
       ``Attribute``/``Label`` and holds ``Selection`` children carrying
       ``Path``. The optional ``Coding`` child was added at its XSD
       position. Before this a SourceItem could not be serialized in
       schema-valid form.

       **Breaking within draft ODM 2.0:** code setting
       ``SourceItem(Resource=..., Attribute=..., Path=..., Label=...)`` must
       move those values onto a ``Resource`` element, and ``Path`` onto a
       ``Selection`` beneath it.

    Attributes:
        ItemOID (str): OID of the source ItemDef.
        ItemGroupOID (str): OID of the source ItemGroupDef.
        MetaDataVersionOID (str): OID of the source MetaDataVersion.
        StudyOID (str): OID of the source Study.
        leafID (str): Reference to the Leaf holding the source document.
        Name (str): Name of the source item.
        Resource (list, required): One or more source resources.
        Coding (list): External terminology codings for this source item.
    """

    ItemOID = T.OIDRef()
    ItemGroupOID = T.OIDRef()
    MetaDataVersionOID = T.OIDRef()
    StudyOID = T.OIDRef()
    leafID = T.OIDRef()
    Name = T.Name()
    Resource = T.ODMListObject(required=True, element_class=Resource)
    Coding = T.ODMListObject(element_class=Coding)


class SourceItems(OE.ODMElement):
    """A container holding one or more SourceItem elements.

    Attributes:
        SourceItem (list, required): One or more SourceItem children
            describing where the data originated.
    """

    SourceItem = T.ODMListObject(element_class=SourceItem, required=True)
    Coding = T.ODMListObject(element_class=Coding)


class Origin(OE.ODMElement):
    """Describes the origin or provenance of an item's data.

    .. versionchanged:: 0.2.1
       Children reordered to the XSD sequence -- ``Description``,
       ``SourceItems``, ``DocumentRef``. odmlib serializes in declaration
       order, so the previous order emitted DocumentRef first and the
       document failed schema validation.

    Attributes:
        Type (str, required): Category of origin, e.g. "CRF", "Derived",
            "Predecessor", "Protocol", "eDT".
        Source (str): More specific source within the Type category.
        Description: Human-readable description of the origin.
        SourceItems: Structured source location details.
        DocumentRef (list): References to source documents.
    """

    Type = T.ValueSetString(required=True)
    Source = T.ValueSetString()
    Description = T.ODMObject(element_class=Description)
    SourceItems = T.ODMObject(element_class=SourceItems)
    Coding = T.ODMListObject(element_class=Coding)
    DocumentRef = T.ODMListObject(element_class=DocumentRef)


class WhereClauseRef(OE.ODMElement):
    WhereClauseOID = T.OIDRef(required=True)


class CheckValue(OE.ODMElement):
    """A single value used in a RangeCheck comparison.

    .. versionchanged:: 0.3.0
       ``_content`` is optional: the XSD types it as an unrestricted string, so
       ``<CheckValue/>`` is valid, and whitespace such as ``<CheckValue> </CheckValue>``
       is a real value that loads as ``" "``.

    Attributes:
        _content (str): The check value as a string.
    """

    _content = T.String(required=False)


class ErrorMessage(OE.ODMElement):
    TranslatedText = T.ODMListObject(required=True, element_class=TranslatedText)


class Code(OE.ODMElement):
    """The inline source text of a FormalExpression.

    .. versionchanged:: 0.3.0
       ``_content`` is optional: the XSD types it as an unrestricted string, so
       ``<Code/>`` is valid.

    Attributes:
        _content (str): The expression source, written in the
            language named by the parent FormalExpression's Context.
    """

    _content = T.String(required=False)


class ExternalCodeLib(OE.ODMElement):
    """A reference to a FormalExpression held in an external code library.

    Attributes:
        Library (str, required): Name of the external code library.
        Method (str): Name of the method or function within the library.
        Version (str): Version of the library.
        ref (str): Identifier of the expression within the library.
        href (str): URL locating the library or the expression.
    """

    Library = T.Name(required=True)
    Method = T.Name()
    Version = T.String()
    ref = T.String()
    href = T.String()


class FormalExpression(OE.ODMElement):
    """A formal expression (e.g. a computation or condition) in a specified language.

    In ODM 2.0 the expression is element-based: the XSD requires a choice of
    exactly one Code (inline source) or ExternalCodeLib (a reference to an
    external library).

    .. versionchanged:: 0.2.1
       Aligned with the ODM 2.0 XSD. ``_content`` was removed -- the
       expression text now lives in a ``Code`` child. ODM 1.3.2
       FormalExpression is unchanged and remains text-based.

    .. note::

       **Known approximation.** The XSD requires exactly one of ``Code`` or
       ``ExternalCodeLib``. odmlib has no way to express an ``xs:choice`` --
       the metaclass sorts descriptors into attributes and children and has
       no concept of mutual exclusion -- so both are declared optional here.
       Setting neither, or both, builds an object odmlib accepts and the
       schema rejects. There is no Cerberus conformance schema for
       ``odm_2_0`` to enforce it in either, so
       :class:`~odmlib.odm_parser.ODMSchemaValidator` is the check that
       catches it.

    Attributes:
        Context (str): The language or context of the expression, e.g. an
            XPath version string.
        Code: The inline expression source.
        ExternalCodeLib: A reference to the expression in an external library.
    """

    Context = T.String()
    Code = T.ODMObject(element_class=Code)
    ExternalCodeLib = T.ODMObject(element_class=ExternalCodeLib)


class Parameter(OE.ODMElement):
    """Declares an input parameter for a MethodDef signature.

    Attributes:
        Name (str, required): Name of the parameter.
        Definition (str): Human-readable definition of the parameter.
        DataType (str, required): Data type of the parameter value.
        OrderNumber (int): Position of this parameter in the signature.
    """

    Name = T.Name(required=True)
    Definition = T.String()
    DataType = T.ValueSetString(required=True)
    OrderNumber = T.PositiveInteger()


class ReturnValue(OE.ODMElement):
    """Declares a return value for a MethodDef signature.

    Attributes:
        Name (str, required): Name of the return value.
        Definition (str): Human-readable definition of the return value.
        DataType (str, required): Data type of the return value.
        OrderNumber (int): Position of this return value in the signature.
    """

    Name = T.Name(required=True)
    Definition = T.String()
    DataType = T.ValueSetString(required=True)
    OrderNumber = T.PositiveInteger()


class MethodSignature(OE.ODMElement):
    """Describes the formal input/output signature of a MethodDef.

    Attributes:
        Parameter (list): Zero or more input parameters.
        ReturnValue (list): Zero or more return values.
    """

    Parameter = T.ODMListObject(element_class=Parameter)
    ReturnValue = T.ODMListObject(element_class=ReturnValue)


class RangeCheck(OE.ODMElement):
    """ represents ODM v2.0 RangeCheck element that is a child of ItemDef and can serialize as JSON or XML """

    Comparator = T.ValueSetString(required=False)
    SoftHard = T.ValueSetString()
    ItemOID = T.OIDRef()
    CheckValue = T.ODMListObject(element_class=CheckValue)
    MethodSignature = T.ODMObject(element_class=MethodSignature)
    FormalExpression = T.ODMListObject(element_class=FormalExpression)
    ErrorMessage = T.ODMObject(element_class=ErrorMessage)


class WhereClauseDef(OE.ODMElement):
    OID = T.OID(required=True)
    CommentOID = T.OIDRef(required=False)
    RangeCheck = T.ODMListObject(required=True, element_class=RangeCheck)


class ItemRef(OE.ODMElement):
    """A reference to an ItemDef within an ItemGroupDef.

    Attributes:
        ItemOID (str, required): OID of the referenced ItemDef.
        OrderNumber (int): Position of this item within the item group.
        Mandatory (str, required): Whether collection is mandatory
            ("Yes" or "No").
        KeySequence (int): Position in the composite key, if this item is
            a key variable.
        MethodOID (str): OID of the MethodDef used to derive this item.
        Role (str): Semantic role of this item, e.g. "IDENTIFIER".
        RoleCodeListOID (str): OID of a CodeList that constrains Role values.
        CollectionExceptionConditionOID (str): OID of a ConditionDef that,
            when true, suppresses collection of this item.
        UnitsItemOID (str): OID of the item that carries the units for this item.
        PreSpecifiedValue (str): A pre-specified value for this item.
    """

    ItemOID = T.OIDRef(required=True)
    Mandatory = T.ValueSetString(required=True)
    Core = T.ValueSetString(required=False)
    OrderNumber = T.PositiveInteger(required=False)
    KeySequence = T.PositiveInteger(required=False)
    IsNonStandard = T.ValueSetString(required=False)
    HasNoData = T.ValueSetString(required=False)
    MethodOID = T.OIDRef(required=False)
    UnitsItemOID = T.OIDRef(required=False)
    PreSpecifiedValue = T.String(required=False)
    Repeat = T.ValueSetString(required=False)
    Other = T.ValueSetString(required=False)
    Role = T.String(required=False)
    RoleCodeListOID = T.OIDRef(required=False)
    CollectionExceptionConditionOID = T.OIDRef(required=False)
    Origin = T.ODMListObject(element_class=Origin)
    WhereClauseRef = T.ODMListObject(element_class=WhereClauseRef)


class ValueListDef(OE.ODMElement):
    OID = T.OID(required=True)
    Description = T.ODMObject(required=False, element_class=Description)
    ItemRef = T.ODMListObject(required=True, element_class=ItemRef)


class SubClass(OE.ODMElement):
    """A subclass within a dataset class hierarchy.

    .. versionadded:: 0.2.1

    .. note::

       The ODM 2.0 XSD models the hierarchy through the flat ``ParentClass``
       attribute rather than by nesting SubClass elements, so this class has
       no children.

    .. versionchanged:: 0.3.0
       Added :meth:`parent_chain`; see :mod:`odmlib.subclass_hierarchy`.

    Attributes:
        Name (str, required): The subclass name, e.g. "ADVERSE EVENT".
        ParentClass (str): The class or subclass this one sits beneath.
    """

    Name = T.ValueSetString(required=True)
    ParentClass = T.ValueSetString()

    def parent_chain(self, klass):
        """The names from this SubClass up to *klass*: ``[self, parent, ..., Class]``.

        Args:
            klass: The Class that contains this SubClass (a SubClass holds no
                reference to its parent element).

        Raises:
            OdmlibValidationError: This SubClass is not in *klass*, or the
                hierarchy is inconsistent.

        .. versionadded:: 0.3.0
        """
        return SH.parent_chain(self, klass)


class Class(OE.ODMElement):
    """The general observation class of an ItemGroupDef.

    .. versionadded:: 0.2.1
       ODM 2.0 models the dataset class as a child *element* with a ``Name``
       attribute, not as the Define-XML-style ``ItemGroupDef/@Class``
       attribute.

    .. versionchanged:: 0.3.0
       Added :meth:`subclass_tree`.

    Attributes:
        Name (str, required): The class name, e.g. "FINDINGS".
        SubClass (list): Subclasses beneath this class.
    """

    Name = T.ValueSetString(required=True)
    SubClass = T.ODMListObject(element_class=SubClass)

    def subclass_tree(self):
        """The SubClass hierarchy as nested dicts of names, built from ``ParentClass``.

        ``{"BASIC DATA STRUCTURE": {"TIME-TO-EVENT": {"MEDICAL DEVICE TIME-TO-EVENT": {}}}}``

        Raises:
            OdmlibValidationError: Two SubClasses share a name, a ``ParentClass``
                names neither the Class nor a SubClass, or the links form a cycle.

        .. versionadded:: 0.3.0
        """
        return SH.subclass_tree(self)


class ItemGroupDef(OE.ODMElement):
    """ represents ODM v2.0 ItemGroupDef and can serialize as JSON or XML

    The XSD lets ``ItemGroupRef`` and ``ItemRef`` children interleave in any order
    (the repeating ``ItemGroupDefGroup``). The two lists are views onto one ordered
    sequence: a loaded ItemGroupDef keeps its document order, a child appended to
    either list goes after every existing child, and serialization writes that order.
    Use ``igd.children("ItemRef", "ItemGroupRef")`` to read the combined sequence.
    Iterating the ItemGroupDef itself still yields only its ItemRefs.

    .. versionchanged:: 0.3.0
       Interleaved ``ItemGroupRef``/``ItemRef`` order is preserved. Previously every
       ItemGroupRef was written before every ItemRef, which could reorder the
       questions of a form that has no OrderNumbers.
    """

    OID = T.OID(required=True)
    Name = T.Name(required=True)
    Repeating = T.ValueSetString(required=True)
    RepeatingLimit = T.PositiveInteger(required=False)
    IsReferenceData = T.ValueSetString(required=False)
    DatasetName = T.Name(required=False)
    Domain = T.String(required=False)
    Type = T.ValueSetString(required=True)
    Purpose = T.String(required=False)
    Structure = T.String(required=False)
    ArchiveLocationID = T.OIDRef(required=False)
    StandardOID = T.OIDRef(required=False)
    IsNonStandard = T.ValueSetString(required=False)
    HasNoData = T.ValueSetString(required=False)
    CommentOID = T.OIDRef(required=False)
    Description = T.ODMObject(element_class=Description)
    Class = T.ODMObject(element_class=Class)
    ItemGroupRef = T.ODMListObject(element_class=ItemGroupRef, group="ItemGroupDefGroup")
    ItemRef = T.ODMListObject(element_class=ItemRef, group="ItemGroupDefGroup")
    Coding = T.ODMListObject(element_class=Coding)
    WorkflowRef = T.ODMObject(element_class=WorkflowRef)
    Origin = T.ODMListObject(element_class=Origin)
    Alias = T.ODMListObject(element_class=Alias)
    Leaf = T.ODMObject(element_class=Leaf)

    def __len__(self):
        return len(self.ItemRef)

    def __getitem__(self, position):
        return self.ItemRef[position]

    def __iter__(self):
        return iter(self.ItemRef)


class Definition(OE.ODMElement):
    TranslatedText = T.ODMListObject(required=True, element_class=TranslatedText)


class Question(OE.ODMElement):
    """The question text shown to a data entry operator for an ItemDef.

    Attributes:
        TranslatedText (list, required): One or more language-tagged text
            blocks containing the question text.
    """

    TranslatedText = T.ODMListObject(required=True, element_class=TranslatedText)


# TODO Deprecated
# class ExternalQuestion(OE.ODMElement):
#     """A reference to a question defined in an external dictionary or instrument.
#
#     Attributes:
#         Dictionary (str): Name of the external dictionary or instrument.
#         Version (str): Version of the dictionary or instrument.
#         Code (str): Code that identifies the question within the dictionary.
#     """
#
#     Dictionary = T.String(required=False)
#     Version = T.String(required=False)
#     Code = T.String(required=False)


class Prompt(OE.ODMElement):
    TranslatedText = T.ODMListObject(required=True, element_class=TranslatedText)

# TODO Deprecated
# class MeasurementUnitRef(OE.ODMElement):
#     """A reference to a MeasurementUnit defined in the BasicDefinitions section.
#
#     Attributes:
#         MeasurementUnitOID (str, required): OID of the referenced
#             MeasurementUnit.
#     """
#
#     MeasurementUnitOID = T.String(required=True)

class CRFCompletionInstructions(OE.ODMElement):
    TranslatedText = T.ODMListObject(required=True, element_class=TranslatedText)


class ImplementationNotes(OE.ODMElement):
    TranslatedText = T.ODMListObject(required=True, element_class=TranslatedText)


class CDISCNotes(OE.ODMElement):
    """A human-readable error message associated with a RangeCheck.

    Attributes:
        TranslatedText (list, required): One or more language-tagged text
            blocks containing the error message.
    """
    TranslatedText = T.ODMListObject(required=True, element_class=TranslatedText)


class CodeListRef(OE.ODMElement):
    """A reference from an ItemDef to its associated CodeList.

    Attributes:
        CodeListOID (str, required): OID of the referenced CodeList.
    """

    CodeListOID = T.OIDRef("CodeListOID", required=True)


class ValueListRef(OE.ODMElement):
    """A reference from an ItemDef to a ValueListDef.

    .. versionadded:: 0.2.1

    Attributes:
        ValueListOID (str, required): OID of the referenced ValueListDef.
    """

    ValueListOID = T.OIDRef(required=True)


class ItemDef(OE.ODMElement):
    """ represents ODM v2.0 ItemDef and can serialize as JSON or XML - ordering of properties matters """

    OID = T.OID(required=True)
    Name = T.Name(required=True)
    DataType = T.ValueSetString(required=True)
    Length = T.PositiveInteger()
    DisplayFormat = T.String()
    VariableSet = T.String()
    CommentOID = T.OIDRef(required=False)
    Description = T.ODMObject(element_class=Description)
    Definition = T.ODMObject(element_class=Definition)
    Question = T.ODMObject(element_class=Question)
    Prompt = T.ODMObject(element_class=Prompt)
    CRFCompletionInstructions = T.ODMObject(element_class=CRFCompletionInstructions)
    ImplementationNotes = T.ODMObject(element_class=ImplementationNotes)
    CDISCNotes = T.ODMObject(element_class=CDISCNotes)
    RangeCheck = T.ODMListObject(element_class=RangeCheck)
    CodeListRef = T.ODMObject(element_class=CodeListRef)
    ValueListRef = T.ODMObject(element_class=ValueListRef)
    Coding = T.ODMListObject(element_class=Coding)
    Alias = T.ODMListObject(element_class=Alias)


class Decode(OE.ODMElement):
    """The decoded (display) text for a CodeListItem value.

    Attributes:
        TranslatedText (list, required): One or more language-tagged text
            blocks with the decoded label for the coded value.
    """

    TranslatedText = T.ODMListObject(required=True, element_class=TranslatedText)


class CodeListItem(OE.ODMElement):
    """ represents ODM CodeListItem element that is a child of CodeList and can serialize as JSON or XML """

    CodedValue = T.String(required=True)
    Rank = T.Float(required=False)
    Other = T.ValueSetString(required=False)
    OrderNumber = T.PositiveInteger(required=False)
    ExtendedValue = T.ValueSetString(required=False)
    CommentOID = T.OIDRef(required=False)
    Description = T.ODMObject(element_class=Description)
    Decode = T.ODMObject(element_class=Decode)
    Coding = T.ODMListObject(element_class=Coding)
    Alias = T.ODMListObject(element_class=Alias)


# TODO Deprecated
# class ExternalCodeList(OE.ODMElement):
#     """A reference to a code list defined externally, outside the ODM document.
#
#     Attributes:
#         Dictionary (str): Name of the external dictionary or terminology.
#         Version (str): Version of the external dictionary.
#         ref (str): A reference identifier within the external dictionary.
#         href (str): A URL pointing to the external code list resource.
#     """
#
#     Dictionary = T.String(required=False)
#     Version = T.String(required=False)
#     ref = T.String(required=False)
#     href = T.String(required=False)

class CodeList(OE.ODMElement):
    """ represents ODM CodeList element that can serialize as JSON or XML """

    OID = T.OID(required=True)
    Name = T.Name(required=True)
    DataType = T.ValueSetString(required=True)
    CommentOID = T.OIDRef(required=False)
    StandardOID = T.OIDRef(required=False)
    IsNonStandard = T.ValueSetString(required=False)
    Description = T.ODMObject(element_class=Description)
    CodeListItem = T.ODMListObject(element_class=CodeListItem)
    Coding = T.ODMListObject(element_class=Coding)
    Alias = T.ODMListObject(element_class=Alias)


class ConditionDef(OE.ODMElement):
    """Defines a Boolean condition used to control collection of items or events.

    ConditionDef is referenced by CollectionExceptionConditionOID attributes
    on ItemRef, ItemGroupRef, StudyEventRef, and StudyEventGroupRef.

    .. versionchanged:: 0.2.1
       Aligned with the ODM 2.0 XSD: ``MethodSignature`` was added and
       ``Description`` became required. Both are ``minOccurs="1"`` in the
       XSD.

    Attributes:
        OID (str, required): Unique identifier.
        Name (str, required): Human-readable name.
        CommentOID (str): OID of an associated CommentDef.
        Description (required): Description of the condition.
        MethodSignature (required): The formal input/output signature of the
            condition's expressions.
        FormalExpression (list): One or more formal expressions encoding the
            condition logic.
        Alias (list): Alternative identifiers in external contexts.
    """

    OID = T.OID(required=True)
    Name = T.Name(required=True)
    CommentOID = T.OIDRef(required=False)
    Description = T.ODMObject(required=True, element_class=Description)
    MethodSignature = T.ODMObject(required=True, element_class=MethodSignature)
    FormalExpression = T.ODMListObject(element_class=FormalExpression)
    Alias = T.ODMListObject(element_class=Alias)


class MethodDef(OE.ODMElement):
    """ represents ODM v2.0 MethodDef and can serialize as JSON or XML """

    OID = T.OID(required=True)
    Name = T.Name(required=True)
    Type = T.ValueSetString()
    CommentOID = T.OIDRef(required=False)
    Description = T.ODMObject(required=True, element_class=Description)
    MethodSignature = T.ODMObject(required=True, element_class=MethodSignature)
    FormalExpression = T.ODMListObject(element_class=FormalExpression)
    Alias = T.ODMListObject(element_class=Alias)
    DocumentRef = T.ODMListObject(element_class=DocumentRef)


class StudyEventGroupRef(OE.ODMElement):
    """A reference to a StudyEventGroupDef within an ExceptionEvent or similar element.

    Attributes:
        StudyEventGroupOID (str, required): OID of the referenced
            StudyEventGroupDef.
        OrderNumber (int): Position of this reference in the sequence (a positive
            integer).
        Mandatory (str, required): Whether this study event group is
            mandatory ("Yes" or "No").
        CollectionExceptionConditionOID (str): OID of a ConditionDef that,
            when true, suppresses collection of this event group.
        Description: Optional description.
    """

    StudyEventGroupOID = T.OIDRef(required=True)
    OrderNumber = T.PositiveInteger()
    Mandatory = T.ValueSetString(required=True)
    CollectionExceptionConditionOID = T.OIDRef()
    Description = T.ODMObject(element_class=Description)


class WorkflowStart(OE.ODMElement):
    """Identifies the starting point of a WorkflowDef.

    Attributes:
        StartOID (str, required): OID reference to the first study event
            group or study event in the workflow.
    """

    StartOID = T.OIDRef(required=True)


class Transition(OE.ODMElement):
    """Defines a directed edge (transition) between two nodes in a workflow.

    Attributes:
        OID (str, required): Unique identifier.
        Name (str, required): Human-readable name.
        SourceOID (str, required): OID reference to the source workflow node.
        TargetOID (str, required): OID reference to the target workflow node.
        StartConditionOID (str): OID of a ConditionDef that must be true to
            enter this transition.
        EndConditionOID (str): OID of a ConditionDef that must be true to
            leave this transition.
    """

    OID = T.OID(required=True)
    Name = T.Name(required=True)
    SourceOID = T.OIDRef(required=True)
    TargetOID = T.OIDRef(required=True)
    StartConditionOID = T.OIDRef()
    EndConditionOID = T.OIDRef()


class TargetTransition(OE.ODMElement):
    """Associates a conditional transition with a branching decision point.

    Attributes:
        TargetTransitionOID (str, required): OID reference to the Transition
            that should be taken.
        ConditionOID (str): OID of the ConditionDef that must be true to
            take this transition.
    """

    TargetTransitionOID = T.OIDRef(required=True)
    ConditionOID = T.OIDRef()


class DefaultTransition(OE.ODMElement):
    """Specifies the fallback transition taken when no other branch condition is met.

    Attributes:
        TargetTransitionOID (str, required): OID reference to the Transition
            used when none of the conditional branches apply.
    """

    TargetTransitionOID = T.OIDRef(required=True)


class Branching(OE.ODMElement):
    """Defines a branching decision point within a workflow.

    Attributes:
        OID (str, required): Unique identifier.
        Name (str, required): Human-readable name.
        Type (str, required): Branching type; controls whether one or
            multiple branches may be taken simultaneously.
        TargetTransition (list, required): One or more conditional
            transitions that may be taken at this branch.
        DefaultTransition (list): Zero or more default transitions taken
            when no conditional branch applies.
    """

    OID = T.OID(required=True)
    Name = T.Name(required=True)
    Type = T.ValueSetString(required=True)
    TargetTransition = T.ODMListObject(element_class=TargetTransition, required=True)
    DefaultTransition = T.ODMListObject(element_class=DefaultTransition)


class WorkflowEnd(OE.ODMElement):
    """Identifies an endpoint of a WorkflowDef.

    .. versionchanged:: 0.2.1
       Added ``_content``. The XSD types WorkflowEnd as ``xs:simpleContent``
       over ``text``, and the model had no text member at all.

    Attributes:
        EndOID (str, required): OID reference to the last study event group
            or study event in this workflow path.
        _content (str): Optional text describing the endpoint.
    """

    EndOID = T.OIDRef(required=True)
    _content = T.String()


class WorkflowDef(OE.ODMElement):
    """Defines a workflow (sequence of study events) in ODM 2.0.

    A workflow defines the possible paths through study events,
    including transitions, branching, and timing constraints.

    .. versionchanged:: 0.3.0
       ``Transition`` and ``Branching`` may interleave (the XSD's repeating
       ``WorkflowTransitionGroupDefinition``). The two lists are views onto one
       ordered sequence, so an interleaved order survives loading and is written
       back; read it with ``wf.children("Transition", "Branching")``.

    Attributes:
        OID (str, required): Unique identifier.
        Name (str, required): Human-readable name.
        Description: Optional description.
        WorkflowStart (required): Starting point OID reference.
        Transition (list): Directed edges between workflow nodes.
        Branching (list): Decision points where the path may branch.
        WorkflowEnd (list, required): One or more workflow end points.
    """

    OID = T.OID(required=True)
    Name = T.Name(required=True)
    Description = T.ODMObject(element_class=Description)
    WorkflowStart = T.ODMObject(element_class=WorkflowStart, required=True)
    Transition = T.ODMListObject(element_class=Transition, group="WorkflowTransitionGroupDefinition")
    Branching = T.ODMListObject(element_class=Branching, group="WorkflowTransitionGroupDefinition")
    WorkflowEnd = T.ODMListObject(element_class=WorkflowEnd, required=True)


class AbsoluteTimingConstraint(OE.ODMElement):
    """Defines an absolute time-based constraint for a study event.

    Specifies when a study event should occur relative to an absolute
    date/time, with allowed pre- and post-windows.

    .. versionchanged:: 0.3.0
       ``TimepointTarget`` accepts the XSD's whole union of full and partial
       dates, times and datetimes. It previously accepted only the
       dash-placeholder form, rejecting values such as ``2021-01-01``.

    Attributes:
        OID (str, required): Unique identifier.
        Name (str, required): Human-readable name.
        StudyEventGroupOID (str): OID of the constrained study event group.
        StudyEventOID (str): OID of the constrained study event.
        TimepointTarget (str, required): Target date, time or datetime for
            when the event should occur; each may be partial, e.g.
            ``2021-01-01``, ``2021-01``, ``09:00`` or ``2021-01-01T09:00:00``.
        TimepointPreWindow (str): ISO 8601 duration for the allowable
            window before the target.
        TimepointPostWindow (str): ISO 8601 duration for the allowable
            window after the target.
        Description: Optional description.
    """

    OID = T.OID(required=True)
    Name = T.Name(required=True)
    StudyEventGroupOID = T.OIDRef()
    StudyEventOID = T.OIDRef()
    TimepointTarget = T.TimepointString(required=True)
    TimepointPreWindow = T.DurationDateTimeString()
    TimepointPostWindow = T.DurationDateTimeString()
    Description = T.ODMObject(element_class=Description)


class RelativeTimingConstraint(OE.ODMElement):
    """Defines a relative time-based constraint between two study events.

    Specifies when a successor event should occur relative to a predecessor
    event, with allowed pre- and post-windows.

    .. versionchanged:: 0.2.1
       The four ``Predecessor*``/``Successor*`` OID attributes were replaced
       by ``PredecessorOID`` and ``SuccessorOID``. The XSD names only those
       two, and either may reference any structural element, so the split by
       event-vs-group was both wrong and unnecessary.

    Attributes:
        OID (str, required): Unique identifier.
        Name (str, required): Human-readable name.
        PredecessorOID (str): OID of the predecessor structural element.
        SuccessorOID (str): OID of the successor structural element.
        Type (str): The type of relative timing relationship.
        TimepointRelativeTarget (str, required): ISO 8601 duration from the
            predecessor to the target timepoint.
        TimepointPreWindow (str): ISO 8601 duration for the allowable
            window before the target.
        TimepointPostWindow (str): ISO 8601 duration for the allowable
            window after the target.
        Description: Optional description.
    """

    OID = T.OID(required=True)
    Name = T.Name(required=True)
    PredecessorOID = T.OIDRef()
    SuccessorOID = T.OIDRef()
    Type = T.ValueSetString()
    TimepointRelativeTarget = T.DurationDateTimeString(required=True)
    TimepointPreWindow = T.DurationDateTimeString()
    TimepointPostWindow = T.DurationDateTimeString()
    Description = T.ODMObject(element_class=Description)


class TransitionTimingConstraint(OE.ODMElement):
    """Defines a timing constraint on a workflow transition.

    Specifies how long after a predecessor event a given workflow
    transition should occur.

    .. versionchanged:: 0.2.1
       ``TimepointRelativeTarget`` was replaced by the XSD's
       ``TimepointTarget``, and the missing ``Type`` attribute was added.

    Attributes:
        OID (str, required): Unique identifier.
        Name (str, required): Human-readable name.
        TransitionOID (str, required): OID of the Transition being constrained.
        MethodOID (str): OID of a MethodDef used to compute the target time.
        Type (str): The type of relative timing relationship.
        TimepointTarget (str, required): ISO 8601 duration for the nominal
            timepoint relative to the predecessor.
        TimepointPreWindow (str): ISO 8601 duration for the allowable
            window before the target.
        TimepointPostWindow (str): ISO 8601 duration for the allowable
            window after the target.
        Description: Optional description.
    """

    OID = T.OID(required=True)
    Name = T.Name(required=True)
    TransitionOID = T.OIDRef(required=True)
    MethodOID = T.OIDRef()
    Type = T.ValueSetString()
    TimepointTarget = T.DurationDateTimeString(required=True)
    TimepointPreWindow = T.DurationDateTimeString()
    TimepointPostWindow = T.DurationDateTimeString()
    Description = T.ODMObject(element_class=Description)


class DurationTimingConstraint(OE.ODMElement):
    """Defines a constraint on the expected duration of a structural element.

    Specifies the nominal duration for an arm, epoch, or similar structural
    element, with allowed pre- and post-windows.

    Attributes:
        OID (str, required): Unique identifier.
        Name (str, required): Human-readable name.
        StructuralElementOID (str, required): OID of the structural element
            (e.g. an Arm or Epoch) whose duration is constrained.
        DurationTarget (str, required): ISO 8601 duration for the expected
            length of the structural element.
        DurationPreWindow (str): ISO 8601 duration for the allowable
            window before the target duration.
        DurationPostWindow (str): ISO 8601 duration for the allowable
            window after the target duration.
        Description: Optional description.
    """

    OID = T.OID(required=True)
    Name = T.Name(required=True)
    StructuralElementOID = T.OIDRef(required=True)
    DurationTarget = T.DurationDateTimeString(required=True)
    DurationPreWindow = T.DurationDateTimeString()
    DurationPostWindow = T.DurationDateTimeString()
    Description = T.ODMObject(element_class=Description)


class StudyTiming(OE.ODMElement):
    """A named container grouping all timing constraints for a study.

    Attributes:
        OID (str, required): Unique identifier.
        Name (str, required): Human-readable name.
        AbsoluteTimingConstraint (list): Absolute time-based constraints.
        RelativeTimingConstraint (list): Relative time-based constraints
            between events.
        TransitionTimingConstraint (list): Timing constraints on workflow
            transitions.
        DurationTimingConstraint (list): Duration constraints on structural
            elements.
    """

    OID = T.OID(required=True)
    Name = T.Name(required=True)
    AbsoluteTimingConstraint = T.ODMListObject(element_class=AbsoluteTimingConstraint)
    RelativeTimingConstraint = T.ODMListObject(element_class=RelativeTimingConstraint)
    TransitionTimingConstraint = T.ODMListObject(element_class=TransitionTimingConstraint)
    DurationTimingConstraint = T.ODMListObject(element_class=DurationTimingConstraint)


class StudyTimings(OE.ODMElement):
    """The set of StudyTiming containers belonging to a Protocol.

    .. versionadded:: 0.2.1
       Added to align with the ODM 2.0 XSD, where timing lives under
       ``Protocol/StudyTimings`` rather than directly on MetaDataVersion.

    Attributes:
        StudyTiming (list, required): One or more StudyTiming containers.
    """

    StudyTiming = T.ODMListObject(required=True, element_class=StudyTiming)


class ParameterValue(OE.ODMElement):
    """The value of a StudyParameter.

    .. versionadded:: 0.2.1

    Attributes:
        Value (str, required): The parameter value.
        Coding (list): External terminology codings for the value.
    """

    Value = T.String(required=True)
    Coding = T.ODMListObject(element_class=Coding)


class StudyParameter(OE.ODMElement):
    """A single named parameter in the StudySummary.

    .. versionadded:: 0.2.1

    Attributes:
        OID (str, required): Unique identifier.
        Term (str, required): The parameter's term, e.g. "Trial Blinding Schema".
        ShortName (str): A short form of the term.
        ParameterValue (required): The parameter's value.
        Coding (list): External terminology codings for the parameter.
    """

    OID = T.OID(required=True)
    Term = T.Name(required=True)
    ShortName = T.Name()
    ParameterValue = T.ODMObject(required=True, element_class=ParameterValue)
    Coding = T.ODMListObject(element_class=Coding)


class StudySummary(OE.ODMElement):
    """The set of summary parameters describing a study.

    .. versionadded:: 0.2.1

    Attributes:
        StudyParameter (list, required): One or more study parameters.
    """

    StudyParameter = T.ODMListObject(required=True, element_class=StudyParameter)


class TrialPhase(OE.ODMElement):
    """The phase of the trial.

    .. versionadded:: 0.2.1

    Attributes:
        Value (str, required): The trial phase, e.g. "PHASE III TRIAL".
        Description: Optional description.
    """

    Value = T.ValueSetString(required=True)
    Description = T.ODMObject(element_class=Description)


class StudyIndication(OE.ODMElement):
    """A condition the study is intended to address.

    .. versionadded:: 0.2.1

    Attributes:
        OID (str, required): Unique identifier.
        Description (required): Description of the indication.
        Coding (list): External terminology codings.
    """

    OID = T.OID(required=True)
    Description = T.ODMObject(required=True, element_class=Description)
    Coding = T.ODMListObject(element_class=Coding)


class StudyIndications(OE.ODMElement):
    """The set of indications for a study.

    .. versionadded:: 0.2.1

    Attributes:
        StudyIndication (list, required): One or more indications.
    """

    StudyIndication = T.ODMListObject(required=True,
                                      element_class=StudyIndication)


class StudyIntervention(OE.ODMElement):
    """A treatment or procedure administered during the study.

    .. versionadded:: 0.2.1

    Attributes:
        OID (str, required): Unique identifier.
        Description (required): Description of the intervention.
        Coding (list): External terminology codings.
    """

    OID = T.OID(required=True)
    Description = T.ODMObject(required=True, element_class=Description)
    Coding = T.ODMListObject(element_class=Coding)


class StudyInterventions(OE.ODMElement):
    """The set of interventions for a study.

    .. versionadded:: 0.2.1

    Attributes:
        StudyIntervention (list, required): One or more interventions.
    """

    StudyIntervention = T.ODMListObject(required=True,
                                        element_class=StudyIntervention)


class StudyInterventionRef(OE.ODMElement):
    """A reference to a StudyIntervention.

    .. versionadded:: 0.2.1

    Attributes:
        StudyInterventionOID (str, required): OID of the referenced
            StudyIntervention.
    """

    StudyInterventionOID = T.OIDRef(required=True)


class StudyEndPoint(OE.ODMElement):
    """A measurable outcome used to assess a study objective.

    .. versionadded:: 0.2.1

    Attributes:
        OID (str, required): Unique identifier.
        Name (str, required): Human-readable name.
        Type (str): Endpoint category, e.g. "Simple", "Composite".
        Level (str): "Primary", "Secondary" or "Exploratory".
        Description (required): Description of the endpoint.
        FormalExpression (list): Expressions defining the endpoint.
    """

    OID = T.OID(required=True)
    Name = T.Name(required=True)
    Type = T.ValueSetString()
    Level = T.ValueSetString()
    Description = T.ODMObject(required=True, element_class=Description)
    FormalExpression = T.ODMListObject(element_class=FormalExpression)


class StudyEndPoints(OE.ODMElement):
    """The set of endpoints for a study.

    .. versionadded:: 0.2.1

    Attributes:
        StudyEndPoint (list, required): One or more endpoints.
    """

    StudyEndPoint = T.ODMListObject(required=True, element_class=StudyEndPoint)


class StudyEndPointRef(OE.ODMElement):
    """A reference to a StudyEndPoint.

    .. versionadded:: 0.2.1

    Attributes:
        StudyEndPointOID (str, required): OID of the referenced StudyEndPoint.
        OrderNumber (int): Position of this reference in the sequence.
    """

    StudyEndPointOID = T.OIDRef(required=True)
    OrderNumber = T.PositiveInteger()


class StudyObjective(OE.ODMElement):
    """A stated aim of the study.

    .. versionadded:: 0.2.1

    Attributes:
        OID (str, required): Unique identifier.
        Name (str, required): Human-readable name.
        Level (str): "Primary", "Secondary" or "Exploratory".
        Description: Optional description.
        StudyEndPointRef (list): Endpoints assessing this objective.
    """

    OID = T.OID(required=True)
    Name = T.Name(required=True)
    Level = T.ValueSetString()
    Description = T.ODMObject(element_class=Description)
    StudyEndPointRef = T.ODMListObject(element_class=StudyEndPointRef)


class StudyObjectives(OE.ODMElement):
    """The set of objectives for a study.

    .. versionadded:: 0.2.1

    Attributes:
        StudyObjective (list, required): One or more objectives.
    """

    StudyObjective = T.ODMListObject(required=True,
                                     element_class=StudyObjective)


class StudyTargetPopulation(OE.ODMElement):
    """The population the study is intended to enrol.

    .. versionadded:: 0.2.1

    Attributes:
        OID (str, required): Unique identifier.
        Name (str, required): Human-readable name.
        Description (required): Description of the population.
        Coding (list): External terminology codings.
        FormalExpression (list): Expressions defining the population.
    """

    OID = T.OID(required=True)
    Name = T.Name(required=True)
    Description = T.ODMObject(required=True, element_class=Description)
    Coding = T.ODMListObject(element_class=Coding)
    FormalExpression = T.ODMListObject(element_class=FormalExpression)


class StudyTargetPopulationRef(OE.ODMElement):
    """A reference to the StudyTargetPopulation.

    .. versionadded:: 0.2.1

    Attributes:
        StudyTargetPopulationOID (str, required): OID of the referenced
            StudyTargetPopulation.
    """

    StudyTargetPopulationOID = T.OIDRef(required=True)


class IntercurrentEvent(OE.ODMElement):
    """An event occurring after treatment start that affects an estimand.

    .. versionadded:: 0.2.1

    Attributes:
        Description (required): Description of the event and its handling.
    """

    Description = T.ODMObject(required=True, element_class=Description)


class SummaryMeasure(OE.ODMElement):
    """The population-level summary an estimand reports.

    .. versionadded:: 0.2.1

    Attributes:
        Description (required): Description of the summary measure.
    """

    Description = T.ODMObject(required=True, element_class=Description)


class StudyEstimand(OE.ODMElement):
    """A precise description of the treatment effect the study estimates.

    .. versionadded:: 0.2.1

    Attributes:
        OID (str, required): Unique identifier.
        Name (str, required): Human-readable name.
        Level (str): "Primary", "Secondary" or "Exploratory".
        Description: Optional description.
        StudyTargetPopulationRef: The population the estimand applies to.
        StudyInterventionRef: The intervention under study.
        StudyEndPointRef: The endpoint being estimated.
        IntercurrentEvent (list): Events affecting the estimand and how they
            are handled.
        SummaryMeasure: The population-level summary reported.
    """

    OID = T.OID(required=True)
    Name = T.Name(required=True)
    Level = T.ValueSetString()
    Description = T.ODMObject(element_class=Description)
    StudyTargetPopulationRef = T.ODMObject(
        element_class=StudyTargetPopulationRef)
    StudyInterventionRef = T.ODMObject(element_class=StudyInterventionRef)
    StudyEndPointRef = T.ODMObject(element_class=StudyEndPointRef)
    IntercurrentEvent = T.ODMListObject(element_class=IntercurrentEvent)
    SummaryMeasure = T.ODMObject(element_class=SummaryMeasure)


class StudyEstimands(OE.ODMElement):
    """The set of estimands for a study.

    .. versionadded:: 0.2.1

    Attributes:
        StudyEstimand (list, required): One or more estimands.
    """

    StudyEstimand = T.ODMListObject(required=True, element_class=StudyEstimand)


class Criterion(OE.ODMElement):
    """A single inclusion or exclusion criterion.

    .. versionadded:: 0.2.1

    Attributes:
        OID (str, required): Unique identifier.
        Name (str, required): Human-readable name.
        ConditionOID (str, required): OID of the ConditionDef encoding the
            criterion.
        Description: Optional description.
        Coding (list): External terminology codings.
    """

    OID = T.OID(required=True)
    Name = T.Name(required=True)
    ConditionOID = T.OIDRef(required=True)
    Description = T.ODMObject(element_class=Description)
    Coding = T.ODMListObject(element_class=Coding)


class InclusionCriteria(OE.ODMElement):
    """The criteria a subject must meet to enter the study.

    .. versionadded:: 0.2.1

    Attributes:
        Criterion (list, required): One or more criteria.
    """

    Criterion = T.ODMListObject(required=True, element_class=Criterion)


class ExclusionCriteria(OE.ODMElement):
    """The criteria that disqualify a subject from the study.

    .. versionadded:: 0.2.1

    Attributes:
        Criterion (list, required): One or more criteria.
    """

    Criterion = T.ODMListObject(required=True, element_class=Criterion)


class InclusionExclusionCriteria(OE.ODMElement):
    """The study's eligibility criteria.

    .. versionadded:: 0.2.1

    Attributes:
        InclusionCriteria: Criteria for entering the study.
        ExclusionCriteria: Criteria that disqualify a subject.
    """

    InclusionCriteria = T.ODMObject(element_class=InclusionCriteria)
    ExclusionCriteria = T.ODMObject(element_class=ExclusionCriteria)


class Protocol(OE.ODMElement):
    """Defines the overall structure of the study protocol in ODM 2.0.

    Lists the study event groups that constitute the protocol, together with
    the study structure, its timing constraints, its workflow and any
    aliases.

    .. versionchanged:: 0.2.1
       Aligned with the ODM 2.0 XSD: ``StudyEventRef`` was removed -- the XSD
       reaches study events through ``StudyEventGroupRef`` ->
       ``StudyEventGroupDef`` -- and ``StudyTimings``, ``StudyEventGroupRef``
       and ``WorkflowRef`` were added.

    .. versionchanged:: 0.2.1
       The nine optional study-design children the XSD defines --
       ``StudySummary``, ``TrialPhase``, ``StudyIndications``,
       ``StudyInterventions``, ``StudyObjectives``, ``StudyEndPoints``,
       ``StudyTargetPopulation``, ``StudyEstimands`` and
       ``InclusionExclusionCriteria`` -- were added. All are
       ``minOccurs="0"``, so existing documents are unaffected.

    Attributes:
        Description: Optional human-readable description.
        StudySummary: Named summary parameters describing the study.
        StudyStructure: The arms and epochs that make up the study design.
        TrialPhase: The phase of the trial.
        StudyTimings: Container for the study's timing constraints.
        StudyIndications: The conditions the study addresses.
        StudyInterventions: The treatments administered during the study.
        StudyObjectives: The study's stated aims.
        StudyEndPoints: The outcomes used to assess the objectives.
        StudyTargetPopulation: The population the study intends to enrol.
        StudyEstimands: The treatment effects the study estimates.
        InclusionExclusionCriteria: The study's eligibility criteria.
        StudyEventGroupRef (list): Ordered references to the
            StudyEventGroupDef elements that make up this protocol.
        WorkflowRef: Reference to the workflow that governs the protocol.
        Alias (list): Alternative names for this protocol in external contexts.
    """

    Description = T.ODMObject(element_class=Description)
    StudySummary = T.ODMObject(element_class=StudySummary)
    StudyStructure = T.ODMObject(element_class=StudyStructure)
    TrialPhase = T.ODMObject(element_class=TrialPhase)
    StudyTimings = T.ODMObject(element_class=StudyTimings)
    StudyIndications = T.ODMObject(element_class=StudyIndications)
    StudyInterventions = T.ODMObject(element_class=StudyInterventions)
    StudyObjectives = T.ODMObject(element_class=StudyObjectives)
    StudyEndPoints = T.ODMObject(element_class=StudyEndPoints)
    StudyTargetPopulation = T.ODMObject(element_class=StudyTargetPopulation)
    StudyEstimands = T.ODMObject(element_class=StudyEstimands)
    InclusionExclusionCriteria = T.ODMObject(
        element_class=InclusionExclusionCriteria)
    StudyEventGroupRef = T.ODMListObject(element_class=StudyEventGroupRef)
    WorkflowRef = T.ODMObject(element_class=WorkflowRef)
    Alias = T.ODMListObject(element_class=Alias)


class StudyEventGroupDef(OE.ODMElement):
    """Defines a group of study events associated with a specific arm and epoch.

    StudyEventGroupDef maps a set of study events to their position in the
    trial by linking them to a particular Arm and Epoch.

    .. versionchanged:: 0.2.1
       Aligned with the ODM 2.0 XSD. The required child group and the
       optional WorkflowRef and Coding children were added -- before this
       the element could not satisfy its own content model. On the attribute
       side ``CommentOID`` was added, and ``ArmOID`` and ``EpochOID`` were
       relaxed from required to optional to match ``use="optional"`` in the
       XSD's StudyEventGroupDefAttributeDefinition group.

    .. versionchanged:: 0.3.0
       The XSD models the children as a repeating group,
       ``(StudyEventGroupRef?, StudyEventRef?)`` with ``maxOccurs="unbounded"``,
       which permits the two to interleave. The two lists are now views onto one
       ordered sequence, so an interleaved order survives loading and is written
       back; previously every StudyEventGroupRef was written before every
       StudyEventRef. Read the combined order with
       ``segd.children("StudyEventGroupRef", "StudyEventRef")``.

    Attributes:
        OID (str, required): Unique identifier.
        Name (str, required): Human-readable name.
        ArmOID (str): OID of the Arm this event group belongs to.
        EpochOID (str): OID of the Epoch this event group belongs to.
        CommentOID (str): OID of an associated CommentDef.
        Description: Optional description.
        StudyEventGroupRef (list): References to nested study event groups.
        StudyEventRef (list): References to the study events in this group.
        WorkflowRef: Reference to the workflow governing this event group.
        Coding (list): External terminology codings for this event group.
    """

    OID = T.OID(required=True)
    Name = T.Name(required=True)
    ArmOID = T.OIDRef(required=False)
    EpochOID = T.OIDRef(required=False)
    CommentOID = T.OIDRef(required=False)
    Description = T.ODMObject(element_class=Description)
    StudyEventGroupRef = T.ODMListObject(element_class=StudyEventGroupRef, group="StudyEventDefGroup")
    StudyEventRef = T.ODMListObject(element_class=StudyEventRef, group="StudyEventDefGroup")
    WorkflowRef = T.ODMObject(element_class=WorkflowRef)
    Coding = T.ODMListObject(element_class=Coding)


class MetaDataVersion(OE.ODMElement):
    """A versioned snapshot of all metadata for a study in ODM 2.0.

    MetaDataVersion holds the complete metadata definition including
    the protocol, study structure, workflows, event/item group/item
    definitions, code lists, conditions, and methods. Timing constraints
    hang off Protocol/StudyTimings, not off MetaDataVersion.

    .. versionchanged:: 0.2.1
       ``StudyTiming`` was removed; the ODM 2.0 XSD has no such
       MetaDataVersion child. Use ``Protocol.StudyTimings.StudyTiming``.
       ``CommentDef`` was added at its XSD position, making it possible for
       a ``CommentOID`` reference to resolve under ``verify_oids()``.
       ``Leaf`` was added at its XSD position (last), so a ``DocumentRef``
       can point at a Leaf that actually exists in the document -- the XSD
       types ``DocumentRef/@LeafID`` as ``xs:IDREF``, so without a Leaf any
       DocumentRef-bearing document failed schema validation.

    Attributes:
        OID (str, required): Unique identifier for this metadata version.
        Name (str, required): Human-readable name.
        Description: Optional description.
        Include: Reference to metadata imported from another study.
        Protocol: The protocol defining the ordered set of study events.
        StudyStructure: Arms and epochs that make up the study design.
        WorkflowDef (list): Workflow definitions.
        StudyEventGroupDef (list): Study event group definitions.
        StudyEventDef (list): Study event definitions.
        ItemGroupDef (list): Item group (dataset) definitions.
        ItemDef (list): Item (variable) definitions.
        CodeList (list): Controlled terminology code lists.
        ConditionDef (list): Condition definitions used for collection
            exception logic.
        MethodDef (list): Method (derivation/computation) definitions.
        CommentDef (list): Comment definitions targeted by the CommentOID
            attributes elsewhere in the metadata.
        Leaf (list): Document locations targeted by DocumentRef/@LeafID.
    """

    OID = T.OID(required=True)
    Name = T.Name(required=True)
    CommentOID = T.OIDRef(required=False)
    Description = T.ODMObject(element_class=Description)
    Include = T.ODMObject(element_class=Include)
    Standards = T.ODMObject(element_class=Standards)
    AnnotatedCRF = T.ODMObject(element_class=AnnotatedCRF)
    SupplementalDoc = T.ODMObject(element_class=SupplementalDoc)
    ValueListDef = T.ODMListObject(element_class=ValueListDef)
    WhereClauseDef = T.ODMListObject(element_class=WhereClauseDef)
    Protocol = T.ODMObject(element_class=Protocol)
    WorkflowDef = T.ODMListObject(element_class=WorkflowDef)
    StudyEventGroupDef = T.ODMListObject(element_class=StudyEventGroupDef)
    StudyEventDef = T.ODMListObject(element_class=StudyEventDef)
    ItemGroupDef = T.ODMListObject(element_class=ItemGroupDef)
    ItemDef = T.ODMListObject(element_class=ItemDef)
    CodeList = T.ODMListObject(element_class=CodeList)
    ConditionDef = T.ODMListObject(element_class=ConditionDef)
    MethodDef = T.ODMListObject(element_class=MethodDef)
    CommentDef = T.ODMListObject(element_class=CommentDef)
    Leaf = T.ODMListObject(element_class=Leaf)


class UserName(OE.ODMElement):
    """The login name (username) used by a User to authenticate.

    Attributes:
        _content (str): The login name string.
    """

    _content = T.String(required=False)


class Prefix(OE.ODMElement):
    """An honorific preceding a User's name, e.g. "Dr".

    .. versionadded:: 0.2.1
       The XSD models Prefix as a User child *element*; the model previously
       carried it as a User attribute.

    Attributes:
        _content (str): The prefix string.
    """

    _content = T.String(required=False)


class Suffix(OE.ODMElement):
    """A qualifier following a User's name, e.g. "PhD".

    .. versionadded:: 0.2.1
       The XSD models Suffix as a User child *element*; the model previously
       carried it as a User attribute.

    Attributes:
        _content (str): The suffix string.
    """

    _content = T.String(required=False)


class FullName(OE.ODMElement):
    """The full legal name of a User.

    Attributes:
        _content (str): The full name string.
    """

    _content = T.String(required=False)


class GivenName(OE.ODMElement):
    """The first (given) name of a User.

    Attributes:
        _content (str): The first name string.
    """

    _content = T.String(required=False)


class FamilyName(OE.ODMElement):
    """The last (family) name of a User.

    Attributes:
        _content (str): The last name string.
    """

    _content = T.String(required=False)


class StreetName(OE.ODMElement):
    """A line of a street address for a User's Address.

    Attributes:
        _content (str): One street address line.
    """

    _content = T.String(required=False)


class City(OE.ODMElement):
    """The city component of a User's Address.

    Attributes:
        _content (str): The city name.
    """

    _content = T.String(required=False)


class StateProv(OE.ODMElement):
    """The state or province component of a User's Address.

    Attributes:
        _content (str): The state or province name or code.
    """

    _content = T.String(required=False)


class Country(OE.ODMElement):
    """The country component of a User's Address.

    Attributes:
        _content (str): ISO 3166-1 alpha-2 country code.
    """

    _content = T.ValueSetString(required=False)


class PostalCode(OE.ODMElement):
    """The postal or ZIP code component of a User's Address.

    Attributes:
        _content (str): The postal code string.
    """

    _content = T.String(required=False)


class OtherText(OE.ODMElement):
    """Additional free-form address text not captured by other Address children.

    Attributes:
        _content (str): Free-form address text.
    """

    _content = T.String(required=False)


class HouseNumber(OE.ODMElement):
    """The house or building number part of an Address.

    .. versionadded:: 0.2.1

    Attributes:
        _content (str): The house number.
    """

    _content = T.String(required=False)


class GeoPosition(OE.ODMElement):
    """The geographic coordinates of an Address.

    .. versionadded:: 0.2.1

    Attributes:
        Longitude (float): Degrees east of the prime meridian.
        Latitude (float): Degrees north of the equator.
        Altitude (float): Height above sea level.
    """

    Longitude = T.Float()
    Latitude = T.Float()
    Altitude = T.Float()


class Address(OE.ODMElement):
    """A postal address for a User.

    Attributes:
        StreetName: The street address line.
        City: City name.
        StateProv: State or province.
        Country: Country code.
        PostalCode: Postal or ZIP code.
        OtherText: Any additional address information.
    """

    StreetName = T.ODMObject(element_class=StreetName)
    HouseNumber = T.ODMObject(element_class=HouseNumber)
    City = T.ODMObject(element_class=City)
    StateProv = T.ODMObject(element_class=StateProv)
    Country = T.ODMObject(element_class=Country)
    PostalCode = T.ODMObject(element_class=PostalCode)
    GeoPosition = T.ODMObject(element_class=GeoPosition)
    OtherText = T.ODMObject(element_class=OtherText)


class LocationRef(OE.ODMElement):
    """The Location at which an audited change was made or a signature was given.

    Used in AuditRecord and Signature.

    .. versionchanged:: 0.3.0
       The docstring described the ODM 1.3.2 usage; the element itself is unchanged.

    Attributes:
        LocationOID (str, required): OID of the referenced Location in AdminData.
    """

    LocationOID = T.OIDRef(required=True)


# ---------------------------------------------------------------------------
# Audit trail, values and queries (ODM-clinicaldata.xsd, ODM-foundation.xsd).
# Declared before Location, which holds Query elements.
# ---------------------------------------------------------------------------

class UserRef(OE.ODMElement):
    """The User who made an audited change or gave a signature.

    Used in AuditRecord and Signature.

    .. versionadded:: 0.3.0

    Attributes:
        UserOID (str, required): OID of the referenced User in AdminData.
    """

    UserOID = T.OIDRef(required=True)


class DateTimeStamp(OE.ODMElement):
    """When an audited change was made or a signature was given.

    The XSD types the text as ``xs:dateTime``, so an empty ``<DateTimeStamp/>`` is
    invalid and ``_content`` is required.

    .. versionadded:: 0.3.0

    Attributes:
        _content (str, required): An ``xs:dateTime`` value.
    """

    _content = T.DateTimeString(required=True)


class ReasonForChange(OE.ODMElement):
    """Why an audited value was changed.

    .. versionadded:: 0.3.0

    Attributes:
        _content (str): The reason, as free text.
    """

    _content = T.String(required=False)


class SourceID(OE.ODMElement):
    """An identifier for the source of an audited value, such as a source document.

    .. versionadded:: 0.3.0

    Attributes:
        _content (str): The source identifier, as free text.
    """

    _content = T.String(required=False)


class AuditRecord(OE.ODMElement):
    """Who changed a piece of clinical data, where, when and why.

    ODM 2.0 places an AuditRecord after the data it audits, with no ``AuditRecords``
    container, and drops the ODM 1.3.2 ``ID`` attribute.

    .. versionadded:: 0.3.0

    Attributes:
        EditPoint (str): "Monitoring", "DataManagement" or "DBAudit".
        UsedMethod (str): "Yes" when the value was imputed or derived by a method.
            ODM 1.3.2 called this ``UsedImputationMethod``.
        UserRef (UserRef, required): The User who made the change.
        LocationRef (LocationRef, required): Where the change was made.
        DateTimeStamp (DateTimeStamp, required): When the change was made.
        ReasonForChange (ReasonForChange): Why the value was changed.
        SourceID (SourceID): The source of the value.
    """

    EditPoint = T.ValueSetString(required=False)
    UsedMethod = T.ValueSetString(required=False)
    UserRef = T.ODMObject(required=True, element_class=UserRef)
    LocationRef = T.ODMObject(required=True, element_class=LocationRef)
    DateTimeStamp = T.ODMObject(required=True, element_class=DateTimeStamp)
    ReasonForChange = T.ODMObject(element_class=ReasonForChange)
    SourceID = T.ODMObject(element_class=SourceID)


class Value(OE.ODMElement):
    """One value of an ItemData, or the text of a Query.

    ODM 2.0 holds values in Value child elements, not in an ``ItemData/@Value``
    attribute. An ItemData may carry several, ordered by ``SeqNum``.

    .. versionadded:: 0.3.0

    Attributes:
        SeqNum (int): Position of this value among the ItemData's values.
        _content (str): The value, as text (an empty value is schema-valid).
    """

    SeqNum = T.PositiveInteger(required=False)
    _content = T.String(required=False)


class Query(OE.ODMElement):
    """A data query raised on a Location or on a piece of clinical data.

    Query OIDs must be unique like any other OID, but nothing references a Query,
    so :func:`~odmlib.oid_generator.create_oid_checker` never reports one as
    unreferenced.

    .. versionadded:: 0.3.0

    Attributes:
        OID (str, required): Unique identifier.
        Source (str, required): Who raised the query: "System",
            "Data Management", "Site Monitor", "Coding System" or
            "Safety Reviewer".
        Target (str): What the query is about, as free text.
        Type (str): "Manual" or "System".
        State (str, required): "Candidate", "Open", "Answered", "Closed",
            "Cancelled" or "Resolved".
        LastUpdateDatetime (str, required): ``xs:dateTime`` of the last change.
        Name (str): A name for the query.
        Value (Value, required): The query text.
        AuditRecord (list): The query's history.
    """

    OID = T.OID(required=True)
    Source = T.ValueSetString(required=True)
    Target = T.String(required=False)
    Type = T.ValueSetString(required=False)
    State = T.ValueSetString(required=True)
    LastUpdateDatetime = T.DateTimeString(required=True)
    Name = T.Name(required=False)
    Value = T.ODMObject(required=True, element_class=Value)
    AuditRecord = T.ODMListObject(element_class=AuditRecord)


# TODO deprecated
# class Certificate(OE.ODMElement):
#     """A digital certificate associated with a User for signature purposes.
#
#     Attributes:
#         _content (str, required): The certificate data (typically base64-encoded).
#     """
#
#     _content = T.String(required=True)


class Image(OE.ODMElement):
    """An image associated with a User."""
    ImageFileName = T.FileName(required=False)
    href = T.String(required=False)
    MimeType = T.String(required=False)

# TODO ensure the type information for TelecomType is there
class Telecom(OE.ODMElement):
    """Telecommunications contact information for a User or Organization.

    .. versionchanged:: 0.2.1
       ``value`` was corrected to ``Value`` to match
       TelecomAttributeDefinition in the ODM 2.0 XSD. The lower-case spelling
       made every document containing a Telecom schema-invalid.

    Attributes:
        TelecomType (str, required): Kind of contact, e.g. "Email", "Phone".
        Value (str, required): The address or number itself.
    """

    TelecomType = T.ValueSetString(required=True)
    Value = T.String(required=True)


class Organization(OE.ODMElement):
    """An organization taking part in the study, held in AdminData.

    .. versionchanged:: 0.2.1
       Replaced a text-only leaf carried over from ODM 1.3.2 -- orphaned in
       the ODM 2.0 model, referenced by nothing -- with the element the ODM
       2.0 XSD defines. Organization is now an AdminData child in its own
       right; a User links to one through ``OrganizationOID``.

    Attributes:
        OID (str, required): Unique identifier.
        Name (str, required): Name of the organization.
        Role (str): The organization's role in the study.
        Type (str, required): Category, e.g. "Sponsor", "Site", "CRO".
        LocationOID (str): OID of the organization's Location.
        PartOfOrganizationOID (str): OID of a parent Organization.
        Description: Optional description.
        Address (list): One or more postal addresses.
        Telecom (list): One or more contact points.
    """

    OID = T.OID(required=True)
    Name = T.Name(required=True)
    Role = T.String()
    Type = T.ValueSetString(required=True)
    LocationOID = T.OIDRef()
    PartOfOrganizationOID = T.OIDRef()
    Description = T.ODMObject(element_class=Description)
    Address = T.ODMListObject(element_class=Address)
    Telecom = T.ODMListObject(element_class=Telecom)


class User(OE.ODMElement):
    """A user (person) who can be referenced in an ODM administrative context.

    User records appear in the AdminData section and are referenced by
    AuditRecord and Signature elements within clinical data.

    .. versionchanged:: 0.2.1
       ``Prefix`` and ``Suffix`` became child elements, matching the XSD;
       they were modelled as attributes. ``DisplayName`` was removed -- it
       is not part of the ODM 2.0 XSD.

    Attributes:
        OID (str, required): Unique identifier.
        UserType (str): Role category of the user, e.g. "Sponsor",
            "Investigator", "Lab", "Other".
        OrganizationOID (str): OID of the Organization the user belongs to.
        LocationOID (str): OID of the user's Location.
        UserName: The user's login name.
        Prefix: Honorific preceding the name.
        Suffix: Qualifier following the name.
        FullName: Full legal name.
        GivenName: Given (first) name.
        FamilyName: Family (last) name.
        Image: Picture of the user.
        Address (list): One or more postal addresses.
        Telecom (list): One or more contact points.
    """

    OID = T.OID(required=True)
    UserType = T.ValueSetString()
    OrganizationOID = T.OIDRef()
    LocationOID = T.OIDRef()
    UserName = T.ODMObject(element_class=UserName)
    Prefix = T.ODMObject(element_class=Prefix)
    Suffix = T.ODMObject(element_class=Suffix)
    FullName = T.ODMObject(element_class=FullName)
    GivenName = T.ODMObject(element_class=GivenName)
    FamilyName = T.ODMObject(element_class=FamilyName)
    Image = T.ODMObject(element_class=Image)
    Address = T.ODMListObject(element_class=Address)
    Telecom = T.ODMListObject(element_class=Telecom)


class MetaDataVersionRef(OE.ODMElement):
    """Associates a Location with a specific MetaDataVersion and its effective date.

    Attributes:
        StudyOID (str, required): OID reference to the Study whose metadata
            is referenced.
        MetaDataVersionOID (str, required): OID reference to the
            MetaDataVersion.
        EffectiveDate (str, required): ISO 8601 date from which this metadata
            version became effective at the location.
    """

    StudyOID = T.OIDRef(required=True)
    MetaDataVersionOID = T.OIDRef(required=True)
    EffectiveDate = T.DateString(required=True)


class Location(OE.ODMElement):
    """Defines a physical or logical location (e.g. a site) in the administrative data.

    Attributes:
        OID (str, required): Unique identifier.
        Name (str, required): Human-readable name of the location.
        LocationType (str): Category of location, e.g. "Sponsor", "Site",
            "CRO", "Lab".
        MetaDataVersionRef (list, required): One or more references to the
            metadata versions effective at this location.
        Address (list): Postal addresses.
        Telecom (list): Contact points.
        Query (list): Queries raised on this location.

    .. versionchanged:: 0.3.0
       Added ``Query``.
    """

    OID = T.OID(required=True)
    Name = T.Name(required=True)
    Role = T.String(required=False)
    OrganizationOID = T.OIDRef()
    Description = T.ODMObject(element_class=Description)
    MetaDataVersionRef = T.ODMListObject(required=True, element_class=MetaDataVersionRef)
    Address = T.ODMListObject(element_class=Address)
    Telecom = T.ODMListObject(element_class=Telecom)
    Query = T.ODMListObject(element_class=Query)


class Meaning(OE.ODMElement):
    """A human-readable description of the meaning of an electronic signature.

    Attributes:
        _content (str): Text describing what the signature signifies,
            e.g. "Approval" or "Author".
    """

    _content = T.String(required=False)


class LegalReason(OE.ODMElement):
    """The legal basis or reason for an electronic signature.

    Attributes:
        _content (str): Text describing the legal reason for the
            signature, e.g. "I approve this document".
    """

    _content = T.String(required=False)


class SignatureDef(OE.ODMElement):
    """Defines the type and meaning of an electronic signature in an ODM document.

    Attributes:
        OID (str, required): Unique identifier.
        Methodology (str): The methodology used (e.g. "Electronic" or
            "Digital").
        Meaning (required): Human-readable meaning of the signature.
        LegalReason (required): Legal reason text presented to the signer.
    """

    OID = T.OID(required=True)
    Methodology = T.ValueSetString()
    Meaning = T.ODMObject(required=True, element_class=Meaning)
    LegalReason = T.ODMObject(required=True, element_class=LegalReason)


class AdminData(OE.ODMElement):
    """Administrative data for a study, including users, locations, and signatures.

    Attributes:
        StudyOID (str): OID reference to the Study this admin data belongs to.
        User (list): User (person) records.
        Organization (list): Organization records.
        Location (list): Location (site) records.
        SignatureDef (list): Signature definition records.
    """

    StudyOID = T.OIDRef()
    User = T.ODMListObject(element_class=User)
    Organization = T.ODMListObject(element_class=Organization)
    Location = T.ODMListObject(element_class=Location)
    SignatureDef = T.ODMListObject(element_class=SignatureDef)


class Study(OE.ODMElement):
    """The root study element in an ODM 2.0 document.

    In ODM 2.0, StudyName and ProtocolName are scalar string attributes on
    Study itself rather than child elements, making the structure flatter
    than ODM 1.3.2.

    Attributes:
        OID (str, required): Unique identifier for the study.
        StudyName (str, required): Short name of the study.
        ProtocolName (str, required): Name of the protocol governing the study.
        Description: Optional human-readable description.
        MetaDataVersion (list): One or more versioned metadata snapshots.
    """

    OID = T.OID(required=True)
    StudyName = T.Name(required=True)
    ProtocolName = T.Name(required=True)
    VersionID = T.Name(required=False)
    VersionName = T.Name(required=False)
    Status = T.Name(required=False)
    Description = T.ODMObject(required=False, element_class=Description)
    MetaDataVersion = T.ODMListObject(required=True, element_class=MetaDataVersion)



# ---------------------------------------------------------------------------
# Signatures, annotations, ClinicalData, ReferenceData and Association
# (ODM-clinicaldata.xsd, ODM-referencedata.xsd, ODM-foundation.xsd).
#
# Unlike ODM 1.3.2, the data elements put AuditRecord, Signature and Annotation
# *after* their data children, followed by Query, with no AuditRecords /
# Signatures / Annotations containers. There is no FormData: StudyEventData holds
# ItemGroupData directly.
# ---------------------------------------------------------------------------

class SignatureRef(OE.ODMElement):
    """The SignatureDef that gives a Signature its meaning.

    .. versionadded:: 0.3.0

    Attributes:
        SignatureOID (str, required): OID of the SignatureDef in AdminData.
    """

    SignatureOID = T.OIDRef(required=True)


class Signature(OE.ODMElement):
    """An electronic signature on clinical data: who signed, where, when and why.

    .. versionadded:: 0.3.0

    Attributes:
        ID (str): An ``xs:ID`` for the signature (optional in ODM 2.0).
        UserRef (UserRef, required): The User who signed.
        LocationRef (LocationRef, required): Where the signature was given.
        SignatureRef (SignatureRef, required): The SignatureDef that applies.
        DateTimeStamp (DateTimeStamp, required): When the signature was given.
    """

    ID = T.ID(required=False)
    UserRef = T.ODMObject(required=True, element_class=UserRef)
    LocationRef = T.ODMObject(required=True, element_class=LocationRef)
    SignatureRef = T.ODMObject(required=True, element_class=SignatureRef)
    DateTimeStamp = T.ODMObject(required=True, element_class=DateTimeStamp)


class Comment(OE.ODMElement):
    """A comment in an Annotation, in one or more languages.

    ODM 2.0 holds the text in TranslatedText children; the ODM 1.3.2 Comment held
    it as text content.

    .. versionadded:: 0.3.0

    Attributes:
        SponsorOrSite (str): "Sponsor" or "Site".
        TranslatedText (list, required): The comment text.
    """

    SponsorOrSite = T.ValueSetString(required=False)
    TranslatedText = T.ODMListObject(required=True, element_class=TranslatedText)


class FlagValue(OE.ODMElement):
    """The value of a Flag, drawn from a CodeList.

    The XSD types the text as ``name`` (non-empty), so ``_content`` is required.

    .. versionadded:: 0.3.0

    Attributes:
        CodeListOID (str, required): The CodeList the value comes from.
        _content (str, required): The flag value.
    """

    CodeListOID = T.OIDRef(required=True)
    _content = T.Name(required=True)


class FlagType(OE.ODMElement):
    """The type of a Flag, drawn from a CodeList.

    The XSD types the text as ``name`` (non-empty), so ``_content`` is required.

    .. versionadded:: 0.3.0

    Attributes:
        CodeListOID (str, required): The CodeList the type comes from.
        _content (str, required): The flag type.
    """

    CodeListOID = T.OIDRef(required=True)
    _content = T.Name(required=True)


class Flag(OE.ODMElement):
    """A coded flag in an Annotation.

    .. versionadded:: 0.3.0

    Attributes:
        FlagValue (FlagValue, required): The flag's value.
        FlagType (FlagType): The flag's type.
    """

    FlagValue = T.ODMObject(required=True, element_class=FlagValue)
    FlagType = T.ODMObject(element_class=FlagType)


class Annotation(OE.ODMElement):
    """A comment, codings and flags attached to clinical data or to an Association.

    .. versionadded:: 0.3.0

    Attributes:
        SeqNum (int, required): Position of this annotation among its siblings.
        TransactionType (str): "Insert", "Update", "Remove", "Upsert" or "Context".
        ID (str): An ``xs:ID`` for the annotation.
        Comment (Comment): The comment text.
        Coding (list): Codes from external coding systems.
        Flag (list): Coded flags.
    """

    SeqNum = T.PositiveInteger(required=True)
    TransactionType = T.ValueSetString(required=False)
    ID = T.ID(required=False)
    Comment = T.ODMObject(element_class=Comment)
    Coding = T.ODMListObject(element_class=Coding)
    Flag = T.ODMListObject(element_class=Flag)


class InvestigatorRef(OE.ODMElement):
    """The investigator responsible for a subject.

    .. versionadded:: 0.3.0

    Attributes:
        UserOID (str, required): OID of the User in AdminData.
    """

    UserOID = T.OIDRef(required=True)


class SiteRef(OE.ODMElement):
    """The site at which a subject's data was collected.

    .. versionadded:: 0.3.0

    Attributes:
        LocationOID (str, required): OID of the Location in AdminData.
    """

    LocationOID = T.OIDRef(required=True)


class ItemData(OE.ODMElement):
    """The collected value or values of one item.

    Values are Value child elements: ODM 2.0 has no ``ItemData/@Value`` attribute
    and no typed ``ItemData[Type]`` variants. ``IsNull="Yes"`` marks an item with no
    value.

    .. versionadded:: 0.3.0

    Attributes:
        ItemOID (str, required): The ItemDef this data is for.
        TransactionType (str): "Insert", "Update", "Remove", "Upsert" or "Context".
        IsNull (str): "Yes" when the item has no value.
        Value (list): The values, ordered by ``SeqNum`` when there are several.
        AuditRecord (AuditRecord): Who changed the data, where, when and why.
        Signature (Signature): An electronic signature on the data.
        Annotation (list): Comments, codings and flags.
        Query (list): Queries raised on the data.
    """

    ItemOID = T.OIDRef(required=True)
    TransactionType = T.ValueSetString(required=False)
    IsNull = T.ValueSetString(required=False)
    Value = T.ODMListObject(element_class=Value)
    AuditRecord = T.ODMObject(element_class=AuditRecord)
    Signature = T.ODMObject(element_class=Signature)
    Annotation = T.ODMListObject(element_class=Annotation)
    Query = T.ODMListObject(element_class=Query)


class ItemGroupData(OE.ODMElement):
    """The data of one item group, which may nest further item groups.

    The XSD lets ``ItemGroupData`` and ``ItemData`` children interleave in any order
    (the repeating ``ItemGroupDataGroup``). As in ItemGroupDef, the two lists are
    views onto one ordered sequence: a loaded ItemGroupData keeps its document order,
    a child appended to either list goes after every existing child, and
    serialization writes that order. Read the combined sequence with
    ``igd.children("ItemGroupData", "ItemData")``. ODM 2.0 JSON keeps one array per
    type, so it does not carry the interleaving.

    Iterating an ItemGroupData, and ``len()``, cover its ItemData only. It is always
    truthy, so one that holds only nested groups is not mistaken for an empty one.
    Children appended to its lists are not type-checked, as on every
    ``ODMListObject`` list.

    .. versionadded:: 0.3.0

    Attributes:
        ItemGroupOID (str, required): The ItemGroupDef this data is for.
        ItemGroupRepeatKey (str): Distinguishes repeats of a repeating group.
        TransactionType (str): "Insert", "Update", "Remove", "Upsert" or "Context".
        ItemGroupDataSeq (int): Position of the group in a dataset.
        ItemGroupData (list): Nested item groups.
        ItemData (list): The group's items.
        AuditRecord (AuditRecord): Who changed the data, where, when and why.
        Signature (Signature): An electronic signature on the data.
        Annotation (list): Comments, codings and flags.
        Query (list): Queries raised on the data.
    """

    ItemGroupOID = T.OIDRef(required=True)
    ItemGroupRepeatKey = T.NonEmptyString(required=False)
    TransactionType = T.ValueSetString(required=False)
    ItemGroupDataSeq = T.PositiveInteger(required=False)
    ItemGroupData = T.ODMListObject(element_class=T.SELF, group="ItemGroupDataGroup")
    ItemData = T.ODMListObject(element_class=ItemData, group="ItemGroupDataGroup")
    AuditRecord = T.ODMObject(element_class=AuditRecord)
    Signature = T.ODMObject(element_class=Signature)
    Annotation = T.ODMListObject(element_class=Annotation)
    Query = T.ODMListObject(element_class=Query)

    def __len__(self):
        return len(self.ItemData)

    def __getitem__(self, position):
        return self.ItemData[position]

    def __iter__(self):
        return iter(self.ItemData)

    def __bool__(self):
        return True


class StudyEventData(OE.ODMElement):
    """The data collected at one study event, as item groups.

    ODM 2.0 has no FormData: a form is an ``ItemGroupDef Type="Form"``, so its data
    is an ItemGroupData directly under StudyEventData.

    Iterating a StudyEventData, and ``len()``, cover its ItemGroupData. It is always
    truthy. Children appended to its lists are not type-checked, as on every
    ``ODMListObject`` list.

    .. versionadded:: 0.3.0

    Attributes:
        StudyEventOID (str, required): The StudyEventDef this data is for.
        StudyEventRepeatKey (str): Distinguishes repeats of a repeating event.
        TransactionType (str): "Insert", "Update", "Remove", "Upsert" or "Context".
        ItemGroupData (list): The event's item groups.
        AuditRecord (AuditRecord): Who changed the data, where, when and why.
        Signature (Signature): An electronic signature on the data.
        Annotation (list): Comments, codings and flags.
        Query (list): Queries raised on the data.
    """

    StudyEventOID = T.OIDRef(required=True)
    StudyEventRepeatKey = T.NonEmptyString(required=False)
    TransactionType = T.ValueSetString(required=False)
    ItemGroupData = T.ODMListObject(element_class=ItemGroupData)
    AuditRecord = T.ODMObject(element_class=AuditRecord)
    Signature = T.ODMObject(element_class=Signature)
    Annotation = T.ODMListObject(element_class=Annotation)
    Query = T.ODMListObject(element_class=Query)

    def __len__(self):
        return len(self.ItemGroupData)

    def __getitem__(self, position):
        return self.ItemGroupData[position]

    def __iter__(self):
        return iter(self.ItemGroupData)

    def __bool__(self):
        return True


class SubjectData(OE.ODMElement):
    """The clinical data of one subject.

    Iterating a SubjectData, and ``len()``, cover its StudyEventData. It is always
    truthy. Children appended to its lists are not type-checked, as on every
    ``ODMListObject`` list.

    .. versionadded:: 0.3.0

    Attributes:
        SubjectKey (str, required): Identifies the subject within the study.
        TransactionType (str): "Insert", "Update", "Remove", "Upsert" or "Context".
        InvestigatorRef (InvestigatorRef): The responsible investigator.
        SiteRef (SiteRef): The subject's site.
        StudyEventData (list): The subject's study events.
        AuditRecord (AuditRecord): Who changed the data, where, when and why.
        Signature (Signature): An electronic signature on the data.
        Annotation (list): Comments, codings and flags.
        Query (list): Queries raised on the data.
    """

    SubjectKey = T.NonEmptyString(required=True)
    TransactionType = T.ValueSetString(required=False)
    InvestigatorRef = T.ODMObject(element_class=InvestigatorRef)
    SiteRef = T.ODMObject(element_class=SiteRef)
    StudyEventData = T.ODMListObject(element_class=StudyEventData)
    AuditRecord = T.ODMObject(element_class=AuditRecord)
    Signature = T.ODMObject(element_class=Signature)
    Annotation = T.ODMListObject(element_class=Annotation)
    Query = T.ODMListObject(element_class=Query)

    def __len__(self):
        return len(self.StudyEventData)

    def __getitem__(self, position):
        return self.StudyEventData[position]

    def __iter__(self):
        return iter(self.StudyEventData)

    def __bool__(self):
        return True


class ClinicalData(OE.ODMElement):
    """The clinical data for one study and MetaDataVersion.

    Holds subject data, and item groups that belong to no subject (for example, data
    about a site). Iterating a ClinicalData, and ``len()``, cover its SubjectData.
    It is always truthy, so one that holds only top-level ItemGroupData is not
    mistaken for an empty one. Children appended to its lists are not type-checked,
    as on every ``ODMListObject`` list.

    Load one with :meth:`odmlib.loader.ODMLoader.ClinicalData`.

    .. versionadded:: 0.3.0

    Attributes:
        StudyOID (str, required): The Study the data belongs to.
        MetaDataVersionOID (str, required): The MetaDataVersion that defines it.
        SubjectData (list): Data per subject.
        ItemGroupData (list): Item groups that belong to no subject.
        AuditRecord (AuditRecord): Who changed the data, where, when and why.
        Signature (Signature): An electronic signature on the data.
        Annotation (list): Comments, codings and flags.
        Query (list): Queries raised on the data.
    """

    StudyOID = T.OIDRef(required=True)
    MetaDataVersionOID = T.OIDRef(required=True)
    SubjectData = T.ODMListObject(element_class=SubjectData)
    ItemGroupData = T.ODMListObject(element_class=ItemGroupData)
    AuditRecord = T.ODMObject(element_class=AuditRecord)
    Signature = T.ODMObject(element_class=Signature)
    Annotation = T.ODMListObject(element_class=Annotation)
    Query = T.ODMListObject(element_class=Query)

    def __len__(self):
        return len(self.SubjectData)

    def __getitem__(self, position):
        return self.SubjectData[position]

    def __iter__(self):
        return iter(self.SubjectData)

    def __bool__(self):
        return True


class ReferenceData(OE.ODMElement):
    """Reference data (for example, laboratory normal ranges) for a study.

    Its item groups are not tied to a subject. Load one with
    :meth:`odmlib.loader.ODMLoader.ReferenceData`.

    .. versionadded:: 0.3.0

    Attributes:
        StudyOID (str, required): The Study the data belongs to.
        MetaDataVersionOID (str, required): The MetaDataVersion that defines it.
        ItemGroupData (list): The reference data, as item groups.
        AuditRecord (AuditRecord): Who changed the data, where, when and why.
        Signature (Signature): An electronic signature on the data.
        Annotation (list): Comments, codings and flags.
    """

    StudyOID = T.OIDRef(required=True)
    MetaDataVersionOID = T.OIDRef(required=True)
    ItemGroupData = T.ODMListObject(element_class=ItemGroupData)
    AuditRecord = T.ODMObject(element_class=AuditRecord)
    Signature = T.ODMObject(element_class=Signature)
    Annotation = T.ODMListObject(element_class=Annotation)


class KeySet(OE.ODMElement):
    """Identifies one piece of data, at any level, for an Association.

    ODM 2.0 drops the ODM 1.3.2 ``FormOID``/``FormRepeatKey`` attributes and adds
    ``MetaDataVersionOID``.

    .. versionadded:: 0.3.0

    Attributes:
        StudyOID (str, required): The Study.
        SubjectKey (str): The subject.
        MetaDataVersionOID (str): The MetaDataVersion.
        StudyEventOID (str): The StudyEventDef.
        StudyEventRepeatKey (str): The repeat of the study event.
        ItemGroupOID (str): The ItemGroupDef.
        ItemGroupRepeatKey (str): The repeat of the item group.
        ItemOID (str): The ItemDef.
    """

    StudyOID = T.OIDRef(required=True)
    SubjectKey = T.NonEmptyString(required=False)
    MetaDataVersionOID = T.OIDRef(required=False)
    StudyEventOID = T.OIDRef(required=False)
    StudyEventRepeatKey = T.NonEmptyString(required=False)
    ItemGroupOID = T.OIDRef(required=False)
    ItemGroupRepeatKey = T.NonEmptyString(required=False)
    ItemOID = T.OIDRef(required=False)


class Association(OE.ODMElement):
    """An Annotation that links two pieces of data, each identified by a KeySet.

    The XSD requires exactly two KeySets. odmlib holds them in one list and does not
    enforce the count.

    .. versionadded:: 0.3.0

    Attributes:
        StudyOID (str, required): The Study.
        MetaDataVersionOID (str, required): The MetaDataVersion.
        KeySet (list, required): The two linked pieces of data.
        Annotation (Annotation, required): What links them.
    """

    StudyOID = T.OIDRef(required=True)
    MetaDataVersionOID = T.OIDRef(required=True)
    KeySet = T.ODMListObject(required=True, element_class=KeySet)
    Annotation = T.ODMObject(required=True, element_class=Annotation)

class ODM(OE.ODMElement):
    """The root element of an ODM 2.0 document.

    The ODM element carries file-level metadata (file type, creation time,
    originating system) and contains the Study elements that hold all
    study data and metadata. Uses namespace
    ``http://www.cdisc.org/ns/odm/v2.0``.

    Attributes:
        Description (str): A human-readable description of the file.
        FileType (str, required): "Snapshot" for a complete file or
            "Transactional" for an incremental update.
        Granularity (str): Level of data included, e.g. "All", "Metadata",
            "AdminData", "ReferenceData", "AllClinicalData".
        FileOID (str, required): A globally unique OID for this specific file.
        CreationDateTime (str, required): ISO 8601 datetime when the file
            was created.
        PriorFileOID (str): OID of the preceding file in a sequence.
        AsOfDateTime (str): ISO 8601 datetime indicating the currency of
            the data.
        ODMVersion (str): Version of the ODM standard, e.g. "2.0".
        Originator (str): Name of the organization that created the file.
        SourceSystem (str): Name of the software system that generated the
            file.
        SourceSystemVersion (str): Version of the source system.
        schemaLocation (str): The ``xsi:schemaLocation`` hint, written with the
            ``xs`` prefix as in the other ODM-family models. Other ``xsi:*``
            attributes in a source document are ignored on load.
        Description (Description): Human-readable description of the file.
        Study (list): One or more Study elements.
        AdminData (list): Administrative data for the study.
        ReferenceData (list): Reference data, such as laboratory normal ranges.
        ClinicalData (list): Clinical data, per study and MetaDataVersion.
        Association (list): Annotations linking two pieces of data.

    .. versionchanged:: 0.3.0
       Added ``schemaLocation``. A document carrying ``xsi:schemaLocation``
       previously failed to load. Added ``ReferenceData``, ``ClinicalData`` and
       ``Association``, which were dropped on load before.
    """
    FileType = T.ValueSetString(required=True)
    Granularity = T.ValueSetString(required=False)
    Context = T.ValueSetString(required=False)
    FileOID = T.OID(required=True)
    CreationDateTime = T.DateTimeString(required=True)
    PriorFileOID = T.OIDRef(required=False)
    AsOfDateTime = T.DateTimeString(required=False)
    ODMVersion = T.ValueSetString(required=False)
    Originator = T.String(required=False)
    SourceSystem = T.String(required=False)
    SourceSystemVersion = T.String(required=False)
    schemaLocation = T.String(required=False, namespace="xs")
    Description = T.ODMObject(required=False, element_class=Description)
    Study = T.ODMListObject(required=False, element_class=Study)
    AdminData = T.ODMListObject(required=False, element_class=AdminData)
    ReferenceData = T.ODMListObject(required=False, element_class=ReferenceData)
    ClinicalData = T.ODMListObject(required=False, element_class=ClinicalData)
    Association = T.ODMListObject(required=False, element_class=Association)
