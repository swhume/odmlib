"""
Optional builder/fluent API for constructing ODM documents.

The builder provides a chainable interface for constructing complex
documents with less boilerplate. It wraps the standard odmlib model
classes and is purely additive — all existing APIs continue to work
unchanged.

Example::

    from odmlib.builder import ODMBuilder

    odm = (ODMBuilder("odm_1_3_2")
        .set_file(FileOID="F.001", FileType="Snapshot",
                  CreationDateTime="2024-01-01T00:00:00")
        .add_study(OID="S.001",
                   study_name="My Study",
                   study_description="A study",
                   protocol_name="PROT-001")
        .add_metadata_version(OID="MDV.001", Name="Version 1")
        .add_item_group_def(OID="IG.DM", Name="Demographics", Repeating="No")
        .add_item_ref(ItemOID="IT.SUBJID", Mandatory="Yes", OrderNumber=1)
        .add_item_ref(ItemOID="IT.AGE", Mandatory="No", OrderNumber=2)
        .build())

ODM 2.0 metadata (0.3.0) -- standards, comments, documents, value-level metadata,
origins and coding -- has its own ``add_*``/``with_*`` methods; see
:class:`ODMBuilder` and ``docs/source/guides/builder.rst``.
"""
from __future__ import annotations
from typing import Any, Optional
import importlib

import odmlib.odm_element as OE
import odmlib.typed as T
from odmlib.exceptions import OdmlibTypeError, OdmlibValidationError

#: What to use instead, for each ODM 1.3.2 construct that ODM 2.0 does not have.
_V2_REPLACEMENTS = {
    "FormDef": "a form is an ItemGroupDef with Type=\"Form\": use add_item_group_def(), "
               "then add_study_event_def() and add_item_group_ref()",
    "FormRef": "a StudyEventDef references its forms with ItemGroupRef: use "
               "add_study_event_def() then add_item_group_ref()",
    "BasicDefinitions/MeasurementUnit": "ODM 2.0 has no BasicDefinitions; point "
               "ItemRef/@UnitsItemOID at the item that holds the unit",
    "MeasurementUnitRef": "ODM 2.0 has no MeasurementUnitRef; point "
               "ItemRef/@UnitsItemOID at the item that holds the unit",
}


def _put_in_model_order(element: Any) -> None:
    """Reorder every element's children, recursively, into model declaration order.

    The builder appends children in call order, so ``add_item_def()`` before
    ``add_item_group_def()`` (or ``add_standard()`` after anything else) would leave
    ``__dict__`` out of order and ``validate()`` would report
    ``OdmlibElementOrderError``. XML output was already in model order; this makes
    ``to_dict()``/``to_json()`` and ``verify_order()`` agree. The members of an
    interleaved group keep their shared order: only the keys move.
    """
    elems = list(type(element)._elems)
    present = [key for key in element.__dict__ if key in elems]
    ordered = sorted(present, key=elems.index)
    if present != ordered:
        moved = {key: element.__dict__.pop(key) for key in present}
        for key in ordered:
            element.__dict__[key] = moved[key]
    for key in ordered:
        value = element.__dict__[key]
        for child in (value if isinstance(value, list) else [value]):
            if isinstance(child, OE.ODMElement):
                _put_in_model_order(child)


class ODMBuilder:
    """Fluent builder for constructing ODM documents.

    Maintains state for the currently active Study, MetaDataVersion,
    and ItemGroupDef so that ``add_*`` calls automatically append to
    the right parent.

    Works with ``odm_1_3_2``, ``define_2_0``, ``define_2_1`` and
    ``odm_2_0``.  Model-shape differences are handled automatically —
    notably the ODM 2.0 ``Study`` (scalar ``StudyName`` / ``ProtocolName``,
    no ``GlobalVariables``) and its object-valued ``Description``.  Note
    that ODM 2.0 is structurally flatter: ``StudyEventDef`` references
    ``ItemGroupRef`` directly (there is no ``FormDef`` / ``FormRef``), so
    the form-level helpers do not apply to ``odm_2_0``.

    **ODM 2.0 metadata (0.3.0).** :meth:`add_standard`, :meth:`add_comment_def`,
    :meth:`add_leaf`, :meth:`add_where_clause_def`, :meth:`add_value_list_def`,
    :meth:`add_nested_item_group_ref`, :meth:`with_document_ref`,
    :meth:`with_value_list_ref`, :meth:`with_where_clause_ref`, :meth:`with_coding`,
    :meth:`with_origin`, :meth:`with_prompt`, :meth:`with_definition` and
    :meth:`with_completion_instructions` work only with ``odm_2_0``; under any other
    model they raise ``RuntimeError``. Build Define-XML with the model classes.

    **Which element a call targets.** ``add_item_ref`` goes to the most recent
    ItemGroupDef or ValueListDef. Most ``with_*`` methods target the most recent
    element of the types each one names; :meth:`attach_to_current` tries every
    active element, most recently added first.

    The builder does not check OIDs: a duplicate or dangling OID is reported by
    ``validate(oid_checker=create_oid_checker(...))`` on the built document.

    :param model_package: The odmlib model package to use.
        Defaults to ``"odm_1_3_2"``.
    """

    def __init__(self, model_package: str = "odm_1_3_2") -> None:
        self._model_package = model_package
        self._model = importlib.import_module(f"odmlib.{model_package}.model")
        self._file_attrs: dict[str, Any] = {}
        self._studies: list = []
        self._current_study: Any = None
        self._current_mdv: Any = None
        self._current_igd: Any = None
        self._current_item_def: Any = None
        self._current_form_def: Any = None
        self._current_sed: Any = None
        self._current_vld: Any = None
        self._current_item_ref: Any = None
        # where add_item_ref() appends: the latest ItemGroupDef or ValueListDef
        self._ref_container: Any = None
        # every element the builder created in the current scope, oldest first
        self._recent: list = []

    # ------------------------------------------------------------------
    # Context tracking
    # ------------------------------------------------------------------

    def _push(self, element: Any) -> Any:
        """Record *element* as the most recently created one."""
        self._recent = [e for e in self._recent if e is not element]
        self._recent.append(element)
        return element

    def _latest(self, *class_names: str) -> Any:
        """The most recently created element whose class is one of *class_names*."""
        for element in reversed(self._recent):
            if type(element).__name__ in class_names:
                return element
        return None

    def _reset_scope(self, *keep: Any) -> None:
        """Forget the definitions of the previous Study or MetaDataVersion."""
        self._current_igd = None
        self._current_item_def = None
        self._current_sed = None
        self._current_form_def = None
        self._current_vld = None
        self._current_item_ref = None
        self._ref_container = None
        self._recent = [e for e in keep if e is not None]

    def _require_mdv(self, method: str) -> Any:
        if self._current_mdv is None:
            raise RuntimeError(f"Call add_metadata_version() before {method}()")
        return self._current_mdv

    # ------------------------------------------------------------------
    # Model-shape detection
    # ------------------------------------------------------------------

    def _uses_global_variables(self) -> bool:
        """Whether the active model uses the ODM 1.3.2 study structure.

        ODM 1.3.2 and the Define-XML models nest study identification under
        a ``GlobalVariables`` element (with ``StudyName`` /
        ``StudyDescription`` / ``ProtocolName`` child elements) and model
        ``MetaDataVersion.Description`` as a plain string.  ODM 2.0 has a
        flatter shape: scalar ``StudyName`` / ``ProtocolName`` attributes on
        ``Study``, an object-valued ``Study.Description``, and an
        object-valued ``MetaDataVersion.Description``.  Presence of the
        ``GlobalVariables`` class is a precise proxy for that distinction.
        """
        return hasattr(self._model, "GlobalVariables")

    def _translated_text(self, **kw: Any) -> Any:
        """Construct a model ``TranslatedText``.

        ODM 2.0 makes ``TranslatedText/@Type`` required (a free-text media
        type per the XSD). For the ODM 2.0 model shape this helper defaults
        ``Type="text/plain"`` so builder output is schema- and model-valid;
        an explicit ``Type`` in ``kw`` always wins. For ODM 1.3.2 / Define
        (which have a ``GlobalVariables`` element and no required ``Type``)
        the kwargs are passed through unchanged, so output is byte-identical
        to before.
        """
        M = self._model
        if not self._uses_global_variables() and "Type" not in kw:
            kw["Type"] = "text/plain"
        return M.TranslatedText(**kw)

    def _formal_expression(self, context: str, expression: str) -> Any:
        """Construct a model ``FormalExpression`` carrying *expression*.

        ODM 1.3.2 / Define-XML hold the expression as element text
        (``_content``).  ODM 2.0 made FormalExpression element-based: the
        XSD requires a choice of ``Code`` (inline source) or
        ``ExternalCodeLib``, so the expression is wrapped in a ``Code``
        child.  Callers pass plain text either way.

        .. versionadded:: 0.2.1
        """
        M = self._model
        if self._uses_global_variables():
            return M.FormalExpression(Context=context, _content=expression)
        return M.FormalExpression(Context=context, Code=M.Code(_content=expression))

    # ------------------------------------------------------------------
    # File-level
    # ------------------------------------------------------------------

    def set_file(self, **kwargs: Any) -> ODMBuilder:
        """Set ODM file-level attributes (FileOID, FileType, CreationDateTime, …).

        These are passed directly to the ``ODM`` constructor when
        :meth:`build` is called.

        :returns: self, for chaining.
        """
        self._file_attrs = kwargs
        return self

    # ------------------------------------------------------------------
    # Study
    # ------------------------------------------------------------------

    def add_study(self, OID: str, study_name: str,
                  study_description: str, protocol_name: str,
                  **kwargs: Any) -> ODMBuilder:
        """Add a Study element.

        The Study is constructed in whichever shape the active model uses:

        - **ODM 1.3.2 / Define-XML:** a ``GlobalVariables`` element wrapping
          ``StudyName`` / ``StudyDescription`` / ``ProtocolName`` children.
        - **ODM 2.0:** scalar ``StudyName`` / ``ProtocolName`` attributes on
          ``Study`` plus an object-valued ``Description`` (there is no
          ``GlobalVariables`` element in ODM 2.0).

        :param OID: Study OID.
        :param study_name: Study name (StudyName content/attribute).
        :param study_description: Study description.
        :param protocol_name: Protocol name (ProtocolName content/attribute).
        :param kwargs: Additional Study attributes.
        :returns: self, for chaining.
        """
        M = self._model
        if self._uses_global_variables():
            sn = M.StudyName(_content=study_name)
            sd = M.StudyDescription(_content=study_description)
            pn = M.ProtocolName(_content=protocol_name)
            gv = M.GlobalVariables(StudyName=sn, StudyDescription=sd,
                                   ProtocolName=pn)
            self._current_study = M.Study(OID=OID, GlobalVariables=gv, **kwargs)
        else:
            # ODM 2.0: StudyName/ProtocolName are scalar attributes; the
            # description is an object-valued Description element.
            desc = M.Description(TranslatedText=[
                self._translated_text(_content=study_description, lang="en")])
            self._current_study = M.Study(
                OID=OID, StudyName=study_name, ProtocolName=protocol_name,
                Description=desc, **kwargs)
        self._studies.append(self._current_study)
        # a new Study starts a new scope: stale pointers from a previous
        # study must not receive later with_*/attach_to_current() calls
        self._current_mdv = None
        self._reset_scope(self._current_study)
        return self

    # ------------------------------------------------------------------
    # MetaDataVersion
    # ------------------------------------------------------------------

    def add_metadata_version(self, **kwargs: Any) -> ODMBuilder:
        """Add a MetaDataVersion to the current Study.

        :param kwargs: MetaDataVersion attributes (OID, Name, …).
        :returns: self, for chaining.
        :raises RuntimeError: if no Study has been added yet.
        """
        if self._current_study is None:
            raise RuntimeError("Call add_study() before add_metadata_version()")
        M = self._model
        self._current_mdv = M.MetaDataVersion(**kwargs)
        self._current_study.MetaDataVersion.append(self._current_mdv)
        # a new MetaDataVersion starts a new scope for definitions
        self._reset_scope(self._current_study, self._current_mdv)
        return self

    # ------------------------------------------------------------------
    # ItemGroupDef
    # ------------------------------------------------------------------

    def add_item_group_def(self, **kwargs: Any) -> ODMBuilder:
        """Add an ItemGroupDef to the current MetaDataVersion.

        :param kwargs: ItemGroupDef attributes (OID, Name, Repeating, …).
        :returns: self, for chaining.
        :raises RuntimeError: if no MetaDataVersion has been added yet.
        """
        if self._current_mdv is None:
            raise RuntimeError("Call add_metadata_version() before add_item_group_def()")
        M = self._model
        self._current_igd = self._push(M.ItemGroupDef(**kwargs))
        self._current_mdv.ItemGroupDef.append(self._current_igd)
        self._ref_container = self._current_igd
        self._current_item_ref = None
        # the new ItemGroupDef is now the "most recent element": clear the
        # previous ItemDef so with_description()/with_alias() target this one
        self._current_item_def = None
        return self

    # ------------------------------------------------------------------
    # ItemRef
    # ------------------------------------------------------------------

    def add_item_ref(self, **kwargs: Any) -> ODMBuilder:
        """Add an ItemRef to the current ItemGroupDef or ValueListDef.

        The ItemRef goes to whichever of the two was added most recently, and
        becomes the target of :meth:`with_where_clause_ref` and
        :meth:`with_origin`.

        .. versionchanged:: 0.3.0
           Also appends to a ValueListDef added with :meth:`add_value_list_def`.

        :param kwargs: ItemRef attributes (ItemOID, Mandatory, OrderNumber, …).
        :returns: self, for chaining.
        :raises RuntimeError: if no ItemGroupDef or ValueListDef has been added yet.
        """
        if self._ref_container is None:
            raise RuntimeError(
                "Call add_item_group_def() or add_value_list_def() before add_item_ref()")
        M = self._model
        self._current_item_ref = self._push(M.ItemRef(**kwargs))
        self._ref_container.ItemRef.append(self._current_item_ref)
        return self

    # ------------------------------------------------------------------
    # ItemDef
    # ------------------------------------------------------------------

    def add_item_def(self, **kwargs: Any) -> ODMBuilder:
        """Add an ItemDef to the current MetaDataVersion.

        :param kwargs: ItemDef attributes (OID, Name, DataType, …).
        :returns: self, for chaining.
        :raises RuntimeError: if no MetaDataVersion has been added yet.
        """
        if self._current_mdv is None:
            raise RuntimeError("Call add_metadata_version() before add_item_def()")
        M = self._model
        self._current_item_def = self._push(M.ItemDef(**kwargs))
        self._current_mdv.ItemDef.append(self._current_item_def)
        return self

    # ------------------------------------------------------------------
    # CodeList
    # ------------------------------------------------------------------

    def add_code_list(self, OID: str, Name: str, DataType: str,
                      items: Optional[list] = None,
                      **kwargs: Any) -> ODMBuilder:
        """Add a CodeList to the current MetaDataVersion.

        :param OID: CodeList OID.
        :param Name: CodeList name.
        :param DataType: Coded value data type.
        :param items: Optional list of dicts.  Each dict must have a
            ``"CodedValue"`` key and may have a ``"Decode"`` key
            (a plain English label string).  If ``"Decode"`` is present
            a CodeListItem is created.  Without it, ODM 1.3.2 and
            Define-XML get an EnumeratedItem; ODM 2.0, which has no
            EnumeratedItem, gets a CodeListItem with no Decode.  Under
            ``odm_2_0`` a ``"Coding"`` key (a list of dicts of Coding
            attributes, e.g. ``{"Code": "C20197", "System": "..."}``) codes
            that item.
        :param kwargs: Additional CodeList attributes.
        :returns: self, for chaining.
        :raises RuntimeError: if no MetaDataVersion has been added yet, or
            ``"Coding"`` is given under a model other than ``odm_2_0``.

        .. versionchanged:: 0.3.0
           Under ``odm_2_0`` an item without a Decode becomes a CodeListItem
           (it raised ``AttributeError``), and items accept ``"Coding"``.
        """
        if self._current_mdv is None:
            raise RuntimeError("Call add_metadata_version() before add_code_list()")
        M = self._model
        is_v2 = not self._uses_global_variables()
        cl = self._push(M.CodeList(OID=OID, Name=Name, DataType=DataType, **kwargs))
        for item in items or ():
            coded_value = item["CodedValue"]
            decode_text = item.get("Decode")
            if decode_text:
                decode = M.Decode(TranslatedText=[
                    self._translated_text(_content=decode_text, lang="en")])
                element = M.CodeListItem(CodedValue=coded_value, Decode=decode)
            elif is_v2:
                element = M.CodeListItem(CodedValue=coded_value)
            else:
                element = M.EnumeratedItem(CodedValue=coded_value)
            if item.get("Coding"):
                self._require_v2("CodeListItem/Coding")
                element.Coding = [M.Coding(**coding) for coding in item["Coding"]]
            if isinstance(element, M.CodeListItem):
                cl.CodeListItem.append(element)
            else:
                cl.EnumeratedItem.append(element)
        self._current_mdv.CodeList.append(cl)
        return self

    # ------------------------------------------------------------------
    # Description helper
    # ------------------------------------------------------------------

    def with_description(self, text: str, lang: str = "en") -> ODMBuilder:
        """Attach a Description to the most recently created element.

        Applies to the most recently created ItemGroupDef or ItemDef.
        Falls back to the current MetaDataVersion if neither is set.

        :param text: Description text.
        :param lang: Language code (default ``"en"``).
        :returns: self, for chaining.
        """
        M = self._model
        desc = M.Description(TranslatedText=[
            self._translated_text(_content=text, lang=lang)])
        if self._current_item_def is not None:
            self._current_item_def.Description = desc
        elif self._current_igd is not None:
            self._current_igd.Description = desc
        elif self._current_mdv is not None:
            if self._uses_global_variables():
                # ODM 1.3.2 / Define: MetaDataVersion.Description is a String.
                self._current_mdv.Description = text
            else:
                # ODM 2.0: MetaDataVersion.Description is a Description object.
                self._current_mdv.Description = desc
        return self

    # ------------------------------------------------------------------
    # Protocol / StudyEventDef / StudyEventRef
    # ------------------------------------------------------------------

    def _require_v1(self, feature: str) -> None:
        """Raise if the active model is ODM 2.0 (which lacks ``feature``).

        .. versionchanged:: 0.3.0
           The message names the ODM 2.0 replacement for *feature*; it used to
           describe FormDef whatever the feature was.
        """
        if not self._uses_global_variables():
            hint = _V2_REPLACEMENTS.get(feature)
            raise RuntimeError(
                f"{feature} is not part of ODM 2.0" + (f": {hint}." if hint else "."))

    def _require_v2(self, feature: str) -> None:
        """Raise unless the active model is ODM 2.0, the only one these methods support."""
        if self._model_package != "odm_2_0":
            raise RuntimeError(
                f"{feature} is built by ODMBuilder only for model_package='odm_2_0' "
                f"(this builder uses '{self._model_package}'). For ODM 1.3.2 or "
                f"Define-XML, construct it with the model classes and attach() it.")

    def add_study_event_def(self, **kwargs: Any) -> ODMBuilder:
        """Add a StudyEventDef to the current MetaDataVersion.

        The StudyEventDef is appended to ``MetaDataVersion.StudyEventDef``
        and becomes the *current* study event so that subsequent
        :meth:`add_form_ref` (ODM 1.3.2) or :meth:`add_item_group_ref`
        (ODM 2.0) calls attach to it.  This does *not* create a Protocol
        reference — use :meth:`add_study_event_ref` for that.

        :param kwargs: StudyEventDef attributes (OID, Name, Repeating, Type, …).
        :returns: self, for chaining.
        :raises RuntimeError: if no MetaDataVersion has been added yet.
        """
        if self._current_mdv is None:
            raise RuntimeError("Call add_metadata_version() before add_study_event_def()")
        M = self._model
        self._current_sed = self._push(M.StudyEventDef(**kwargs))
        self._current_form_def = None
        self._current_mdv.StudyEventDef.append(self._current_sed)
        return self

    def add_study_event_ref(self, **kwargs: Any) -> ODMBuilder:
        """Add a StudyEventRef to the current MetaDataVersion's Protocol.

        The Protocol element is created automatically if it does not exist
        yet.

        **ODM 1.3.2 / Define-XML only.**  The ODM 2.0 XSD has no
        ``Protocol/StudyEventRef``: a Protocol references
        ``StudyEventGroupRef``, and ``StudyEventRef`` lives one level down on
        ``StudyEventGroupDef``.  Calling this under ``odm_2_0`` therefore
        raises rather than emitting schema-invalid markup — build the
        StudyEventGroupDef yourself and graft it on with :meth:`attach`.

        .. versionchanged:: 0.2.1
           Raises under ``odm_2_0`` instead of silently producing an invalid
           ``Protocol/StudyEventRef``.

        :param kwargs: StudyEventRef attributes (StudyEventOID, Mandatory,
            OrderNumber, …).
        :returns: self, for chaining.
        :raises RuntimeError: if no MetaDataVersion has been added yet, or
            if the active model is ODM 2.0.
        """
        if self._current_mdv is None:
            raise RuntimeError("Call add_metadata_version() before add_study_event_ref()")
        M = self._model
        if not self._uses_global_variables():
            raise RuntimeError(
                "Protocol/StudyEventRef is not part of ODM 2.0. A Protocol "
                "references StudyEventGroupRef, and StudyEventRef belongs to "
                "StudyEventGroupDef — build the StudyEventGroupDef and its "
                "refs directly and attach() them to the MetaDataVersion.")
        if self._current_mdv.Protocol is None:
            self._current_mdv.Protocol = M.Protocol()
        self._current_mdv.Protocol.StudyEventRef.append(M.StudyEventRef(**kwargs))
        return self

    # ------------------------------------------------------------------
    # FormDef / FormRef (ODM 1.3.2 / Define-XML only)
    # ------------------------------------------------------------------

    def add_form_def(self, **kwargs: Any) -> ODMBuilder:
        """Add a FormDef to the current MetaDataVersion (ODM 1.3.2 only).

        Becomes the current form so that :meth:`add_item_group_ref`
        attaches its ItemGroupRefs here.

        :param kwargs: FormDef attributes (OID, Name, Repeating, …).
        :returns: self, for chaining.
        :raises RuntimeError: if no MetaDataVersion yet, or model is ODM 2.0.
        """
        if self._current_mdv is None:
            raise RuntimeError("Call add_metadata_version() before add_form_def()")
        self._require_v1("FormDef")
        M = self._model
        self._current_form_def = self._push(M.FormDef(**kwargs))
        self._current_mdv.FormDef.append(self._current_form_def)
        return self

    def add_form_ref(self, **kwargs: Any) -> ODMBuilder:
        """Add a FormRef to the current StudyEventDef (ODM 1.3.2 only).

        :param kwargs: FormRef attributes (FormOID, Mandatory, OrderNumber, …).
        :returns: self, for chaining.
        :raises RuntimeError: if no StudyEventDef yet, or model is ODM 2.0.
        """
        self._require_v1("FormRef")
        if self._current_sed is None:
            raise RuntimeError("Call add_study_event_def() before add_form_ref()")
        M = self._model
        self._current_sed.FormRef.append(M.FormRef(**kwargs))
        return self

    def add_item_group_ref(self, **kwargs: Any) -> ODMBuilder:
        """Add an ItemGroupRef to the appropriate parent.

        In ODM 1.3.2 / Define-XML the ItemGroupRef is added to the current
        FormDef (call :meth:`add_form_def` first).  In ODM 2.0 — which has
        no FormDef — it is added to the current StudyEventDef (call
        :meth:`add_study_event_def` first).

        :param kwargs: ItemGroupRef attributes (ItemGroupOID, Mandatory, …).
        :returns: self, for chaining.
        :raises RuntimeError: if the required parent has not been added yet.
        """
        M = self._model
        if self._uses_global_variables():
            if self._current_form_def is None:
                raise RuntimeError("Call add_form_def() before add_item_group_ref()")
            self._current_form_def.ItemGroupRef.append(M.ItemGroupRef(**kwargs))
        else:
            if self._current_sed is None:
                raise RuntimeError(
                    "Call add_study_event_def() before add_item_group_ref()")
            self._current_sed.ItemGroupRef.append(M.ItemGroupRef(**kwargs))
        return self

    # ------------------------------------------------------------------
    # MethodDef / ConditionDef
    # ------------------------------------------------------------------

    def add_method_def(self, OID: str, Name: str, Type: str, description: str,
                        formal_expression: Optional[str] = None,
                        expression_context: str = "Python",
                        lang: str = "en", **kwargs: Any) -> ODMBuilder:
        """Add a MethodDef to the current MetaDataVersion.

        MethodDef requires a Description; it is built from ``description``.
        An optional FormalExpression is added when ``formal_expression`` is
        given.

        ``formal_expression`` is plain text for every model.  Under
        ``odm_2_0`` it is wrapped in the ``Code`` child the XSD requires;
        under ODM 1.3.2 / Define-XML it stays element text.

        Under ``odm_2_0`` the XSD also makes ``MethodSignature`` a required
        child of MethodDef, so an empty one is emitted for you (both of its
        children are optional, so ``<MethodSignature/>`` is valid); populate
        it via :meth:`attach` if the method takes parameters.  ODM 1.3.2
        adds no MethodSignature.

        .. versionchanged:: 0.2.1
           ``formal_expression`` is now valid under ``odm_2_0``, and a
           MethodSignature is emitted there, so the output is schema-valid.

        :param OID: Method OID.
        :param Name: Method name.
        :param Type: Method type (e.g. "Computation", "Imputation").
        :param description: Human-readable description text.
        :param formal_expression: Optional expression source code.
        :param expression_context: FormalExpression Context (e.g. "Python",
            "SAS"); used only when ``formal_expression`` is given.
        :param lang: Language code for the Description (default ``"en"``).
        :param kwargs: Additional MethodDef attributes.
        :returns: self, for chaining.
        :raises RuntimeError: if no MetaDataVersion has been added yet.
        """
        if self._current_mdv is None:
            raise RuntimeError("Call add_metadata_version() before add_method_def()")
        M = self._model
        desc = M.Description(TranslatedText=[
            self._translated_text(_content=description, lang=lang)])
        md = self._push(M.MethodDef(OID=OID, Name=Name, Type=Type, Description=desc,
                                    **kwargs))
        if not self._uses_global_variables():
            md.MethodSignature = M.MethodSignature()
        if formal_expression is not None:
            md.FormalExpression.append(
                self._formal_expression(expression_context, formal_expression))
        self._current_mdv.MethodDef.append(md)
        return self

    def add_condition_def(self, OID: str, Name: str,
                          description: Optional[str] = None,
                          formal_expression: Optional[str] = None,
                          expression_context: str = "Python",
                          lang: str = "en", **kwargs: Any) -> ODMBuilder:
        """Add a ConditionDef to the current MetaDataVersion.

        Under ``odm_2_0`` the XSD makes both ``Description`` and
        ``MethodSignature`` required children, so ``description`` is
        mandatory there and an empty ``MethodSignature`` is emitted for you
        (both of its children are optional, so ``<MethodSignature/>`` is
        valid).  Populate it further via :meth:`attach` if the condition's
        expressions take parameters.  ODM 1.3.2 is unchanged: ``description``
        stays optional and no MethodSignature is added.

        ``formal_expression`` is plain text for every model; under
        ``odm_2_0`` it is wrapped in a ``Code`` child (see
        :meth:`add_method_def`).

        .. versionchanged:: 0.2.1
           Produces schema-valid output under ``odm_2_0``.

        :param OID: Condition OID.
        :param Name: Condition name.
        :param description: Description text. Required under ``odm_2_0``,
            optional for ODM 1.3.2.
        :param formal_expression: Optional expression source code.
        :param expression_context: FormalExpression Context; used only when
            ``formal_expression`` is given.
        :param lang: Language code for the Description (default ``"en"``).
        :param kwargs: Additional ConditionDef attributes.
        :returns: self, for chaining.
        :raises RuntimeError: if no MetaDataVersion has been added yet, or
            if ``description`` is omitted under ``odm_2_0``.
        """
        if self._current_mdv is None:
            raise RuntimeError("Call add_metadata_version() before add_condition_def()")
        M = self._model
        is_v2 = not self._uses_global_variables()
        if is_v2 and description is None:
            raise RuntimeError(
                "ConditionDef requires a Description in ODM 2.0 — pass "
                "description= to add_condition_def().")
        cd = self._push(M.ConditionDef(OID=OID, Name=Name, **kwargs))
        if description is not None:
            cd.Description = M.Description(TranslatedText=[
                self._translated_text(_content=description, lang=lang)])
        if is_v2:
            cd.MethodSignature = M.MethodSignature()
        if formal_expression is not None:
            cd.FormalExpression.append(
                self._formal_expression(expression_context, formal_expression))
        self._current_mdv.ConditionDef.append(cd)
        return self

    # ------------------------------------------------------------------
    # MeasurementUnit (ODM 1.3.2 / Define-XML only)
    # ------------------------------------------------------------------

    def add_measurement_unit(self, OID: str, Name: str, symbol: str,
                             lang: str = "en", **kwargs: Any) -> ODMBuilder:
        """Add a MeasurementUnit to the Study's BasicDefinitions.

        BasicDefinitions is created automatically if absent.  Not available
        in ODM 2.0 (which has no BasicDefinitions/MeasurementUnit).

        :param OID: MeasurementUnit OID.
        :param Name: MeasurementUnit name.
        :param symbol: Symbol text (wrapped in Symbol/TranslatedText).
        :param lang: Language code for the Symbol (default ``"en"``).
        :param kwargs: Additional MeasurementUnit attributes.
        :returns: self, for chaining.
        :raises RuntimeError: if no Study yet, or model is ODM 2.0.
        """
        if self._current_study is None:
            raise RuntimeError("Call add_study() before add_measurement_unit()")
        self._require_v1("BasicDefinitions/MeasurementUnit")
        M = self._model
        if self._current_study.BasicDefinitions is None:
            self._current_study.BasicDefinitions = M.BasicDefinitions()
        sym = M.Symbol(TranslatedText=[
            self._translated_text(_content=symbol, lang=lang)])
        self._current_study.BasicDefinitions.MeasurementUnit.append(
            M.MeasurementUnit(OID=OID, Name=Name, Symbol=sym, **kwargs))
        return self

    # ------------------------------------------------------------------
    # ItemDef enrichers (operate on the most recent ItemDef)
    # ------------------------------------------------------------------

    def _require_item_def(self, method: str) -> Any:
        if self._current_item_def is None:
            raise RuntimeError(f"Call add_item_def() before {method}()")
        return self._current_item_def

    def with_question(self, text: str, lang: str = "en") -> ODMBuilder:
        """Set the Question on the most recently created ItemDef.

        :param text: Question text.
        :param lang: Language code (default ``"en"``).
        :returns: self, for chaining.
        :raises RuntimeError: if no ItemDef has been added yet.
        """
        item = self._require_item_def("with_question")
        M = self._model
        item.Question = M.Question(TranslatedText=[
            self._translated_text(_content=text, lang=lang)])
        return self

    def with_codelist_ref(self, codelist_oid: str) -> ODMBuilder:
        """Attach a CodeListRef to the most recently created ItemDef.

        :param codelist_oid: OID of the referenced CodeList.
        :returns: self, for chaining.
        :raises RuntimeError: if no ItemDef has been added yet.
        """
        item = self._require_item_def("with_codelist_ref")
        item.CodeListRef = self._model.CodeListRef(CodeListOID=codelist_oid)
        return self

    def with_measurement_unit_ref(self, mu_oid: str) -> ODMBuilder:
        """Add a MeasurementUnitRef to the most recent ItemDef (ODM 1.3.2 only).

        :param mu_oid: OID of the referenced MeasurementUnit.
        :returns: self, for chaining.
        :raises RuntimeError: if no ItemDef yet, or model is ODM 2.0.
        """
        item = self._require_item_def("with_measurement_unit_ref")
        self._require_v1("MeasurementUnitRef")
        item.MeasurementUnitRef.append(
            self._model.MeasurementUnitRef(MeasurementUnitOID=mu_oid))
        return self

    def with_range_check(self, comparator: Optional[str], check_values: list,
                         soft_hard: str = "Soft",
                         **kwargs: Any) -> ODMBuilder:
        """Add a RangeCheck to the most recently created ItemDef.

        :param comparator: Comparator (e.g. "GE", "LE", "IN"); may be None.
        :param check_values: List of check values (rendered as CheckValue).
        :param soft_hard: SoftHard flag (default ``"Soft"``).
        :param kwargs: Additional RangeCheck attributes.
        :returns: self, for chaining.
        :raises RuntimeError: if no ItemDef has been added yet.
        """
        item = self._require_item_def("with_range_check")
        M = self._model
        rc_kwargs: dict[str, Any] = {"SoftHard": soft_hard}
        if comparator is not None:
            rc_kwargs["Comparator"] = comparator
        rc_kwargs["CheckValue"] = [
            M.CheckValue(_content=str(v)) for v in check_values]
        rc_kwargs.update(kwargs)
        item.RangeCheck.append(M.RangeCheck(**rc_kwargs))
        return self

    def with_alias(self, context: str, name: str) -> ODMBuilder:
        """Add an Alias to the most recent ItemDef (or ItemGroupDef).

        Applies to the most recently created ItemDef; falls back to the
        current ItemGroupDef.

        :param context: Alias Context.
        :param name: Alias Name.
        :returns: self, for chaining.
        :raises RuntimeError: if neither an ItemDef nor ItemGroupDef exists.
        """
        M = self._model
        alias = M.Alias(Context=context, Name=name)
        if self._current_item_def is not None:
            self._current_item_def.Alias.append(alias)
        elif self._current_igd is not None:
            self._current_igd.Alias.append(alias)
        else:
            raise RuntimeError(
                "Call add_item_def() or add_item_group_def() before with_alias()")
        return self

    # ------------------------------------------------------------------
    # ODM 2.0 metadata (0.3.0; odm_2_0 only)
    # ------------------------------------------------------------------

    def add_standard(self, OID: str, Name: str, Type: str, Version: str, Status: str,
                     PublishingSet: Optional[str] = None,
                     **kwargs: Any) -> ODMBuilder:
        """Add a Standard to the current MetaDataVersion's Standards (ODM 2.0 only).

        The Standards element is created when the first Standard is added.

        .. versionadded:: 0.3.0

        :param OID: Standard OID, referenced by ``StandardOID`` attributes.
        :param Name: The standard, e.g. ``"SDTMIG"``, ``"CDISC/NCI"``, ``"CDASHIG"``.
        :param Type: ``"IG"`` or ``"CT"``.
        :param Version: Version of the standard.
        :param Status: Publication status, e.g. ``"Final"``.
        :param PublishingSet: For CT, the publishing set, e.g. ``"SDTM"``.
        :param kwargs: Additional Standard attributes (CommentOID).
        :returns: self, for chaining.
        :raises RuntimeError: if no MetaDataVersion yet, or the model is not ODM 2.0.
        """
        self._require_v2("Standard")
        mdv = self._require_mdv("add_standard")
        M = self._model
        if mdv.__dict__.get("Standards") is None:
            mdv.Standards = M.Standards()
        attrs = {"OID": OID, "Name": Name, "Type": Type, "Version": Version,
                 "Status": Status}
        if PublishingSet is not None:
            attrs["PublishingSet"] = PublishingSet
        mdv.Standards.Standard.append(self._push(M.Standard(**attrs, **kwargs)))
        return self

    def add_comment_def(self, OID: str, text: str, lang: str = "en",
                        **kwargs: Any) -> ODMBuilder:
        """Add a CommentDef to the current MetaDataVersion (ODM 2.0 only).

        The CommentDef becomes the target of :meth:`with_document_ref`.

        .. versionadded:: 0.3.0

        :param OID: CommentDef OID, referenced by ``CommentOID`` attributes.
        :param text: The comment, as its Description.
        :param lang: Language code (default ``"en"``).
        :param kwargs: Additional CommentDef attributes.
        :returns: self, for chaining.
        :raises RuntimeError: if no MetaDataVersion yet, or the model is not ODM 2.0.
        """
        self._require_v2("CommentDef")
        mdv = self._require_mdv("add_comment_def")
        M = self._model
        desc = M.Description(TranslatedText=[self._translated_text(_content=text, lang=lang)])
        mdv.CommentDef.append(self._push(M.CommentDef(OID=OID, Description=desc, **kwargs)))
        return self

    def add_leaf(self, ID: str, href: str, title: str) -> ODMBuilder:
        """Add a Leaf (an external document) to the current MetaDataVersion (ODM 2.0 only).

        .. versionadded:: 0.3.0

        :param ID: Leaf ID, referenced by ``DocumentRef/@LeafID``.
        :param href: Location of the document, e.g. ``"acrf.pdf"``.
        :param title: Document title.
        :returns: self, for chaining.
        :raises RuntimeError: if no MetaDataVersion yet, or the model is not ODM 2.0.
        """
        self._require_v2("Leaf")
        mdv = self._require_mdv("add_leaf")
        M = self._model
        mdv.Leaf.append(self._push(M.Leaf(ID=ID, href=href, Title=M.Title(_content=title))))
        return self

    def with_document_ref(self, leaf_id: str, pages: Any = None,
                          page_type: str = "PhysicalRef", *,
                          first_page: Optional[int] = None,
                          last_page: Optional[int] = None) -> ODMBuilder:
        """Add a DocumentRef to the most recent CommentDef, MethodDef or Origin (ODM 2.0 only).

        ``pages`` (a string such as ``"3 5"``, or a list of page numbers) becomes
        ``PDFPageRef/@PageRefs``; ``first_page``/``last_page`` give a range instead.
        With none of them, the DocumentRef has no PDFPageRef.

        .. versionadded:: 0.3.0

        :param leaf_id: ID of the Leaf the reference points at.
        :param pages: Page references, as a string or a list of numbers.
        :param page_type: ``"PhysicalRef"`` (default) or ``"NamedDestination"``.
        :param first_page: First page of a range.
        :param last_page: Last page of a range.
        :returns: self, for chaining.
        :raises RuntimeError: if no CommentDef, MethodDef or Origin has been
            added, or the model is not ODM 2.0.
        """
        self._require_v2("DocumentRef")
        target = self._latest("CommentDef", "MethodDef", "Origin")
        if target is None:
            raise RuntimeError("Call add_comment_def(), add_method_def() or with_origin() "
                               "before with_document_ref()")
        M = self._model
        ref = M.DocumentRef(LeafID=leaf_id)
        if pages is not None or first_page is not None or last_page is not None:
            page_attrs: dict[str, Any] = {"Type": page_type}
            if pages is not None:
                page_attrs["PageRefs"] = (pages if isinstance(pages, str)
                                          else " ".join(str(p) for p in pages))
            if first_page is not None:
                page_attrs["FirstPage"] = first_page
            if last_page is not None:
                page_attrs["LastPage"] = last_page
            ref.PDFPageRef = [M.PDFPageRef(**page_attrs)]
        target.DocumentRef.append(ref)
        return self

    def add_where_clause_def(self, OID: str, range_checks: list,
                             **kwargs: Any) -> ODMBuilder:
        """Add a WhereClauseDef to the current MetaDataVersion (ODM 2.0 only).

        Each range check is a ``RangeCheck`` element or a dict of its attributes
        plus ``"CheckValue"`` (one value or a list)::

            .add_where_clause_def("WC.VSTESTCD.SYSBP", [
                {"ItemOID": "IT.VSTESTCD", "Comparator": "EQ", "CheckValue": "SYSBP"}])

        .. versionadded:: 0.3.0

        :param OID: WhereClauseDef OID, referenced by ``WhereClauseRef``.
        :param range_checks: At least one range check; the conditions are ANDed.
        :param kwargs: Additional WhereClauseDef attributes (CommentOID).
        :returns: self, for chaining.
        :raises RuntimeError: if no MetaDataVersion yet, or the model is not ODM 2.0.
        :raises OdmlibValidationError: if ``range_checks`` is empty (the XSD
            requires at least one).
        """
        self._require_v2("WhereClauseDef")
        mdv = self._require_mdv("add_where_clause_def")
        M = self._model
        checks = []
        for check in range_checks or ():
            if isinstance(check, OE.ODMElement):
                checks.append(check)
                continue
            attrs = dict(check)
            values = attrs.pop("CheckValue", [])
            if not isinstance(values, (list, tuple)):
                values = [values]
            attrs["CheckValue"] = [M.CheckValue(_content=str(v)) for v in values]
            checks.append(M.RangeCheck(**attrs))
        if not checks:
            raise OdmlibValidationError(
                f"WhereClauseDef {OID} needs at least one range check",
                element_type="WhereClauseDef")
        mdv.WhereClauseDef.append(
            self._push(M.WhereClauseDef(OID=OID, RangeCheck=checks, **kwargs)))
        return self

    def add_value_list_def(self, OID: str, description: Optional[str] = None,
                           lang: str = "en", **kwargs: Any) -> ODMBuilder:
        """Add a ValueListDef to the current MetaDataVersion (ODM 2.0 only).

        Its ItemRefs follow with :meth:`add_item_ref`, which appends to the most
        recent ItemGroupDef or ValueListDef, and each ItemRef can take a
        :meth:`with_where_clause_ref`. Point an ItemDef at it with
        :meth:`with_value_list_ref`.

        .. versionadded:: 0.3.0

        :param OID: ValueListDef OID.
        :param description: Optional Description text.
        :param lang: Language code for the Description (default ``"en"``).
        :param kwargs: Additional ValueListDef attributes.
        :returns: self, for chaining.
        :raises RuntimeError: if no MetaDataVersion yet, or the model is not ODM 2.0.
        """
        self._require_v2("ValueListDef")
        mdv = self._require_mdv("add_value_list_def")
        M = self._model
        vld = M.ValueListDef(OID=OID, **kwargs)
        if description is not None:
            vld.Description = M.Description(TranslatedText=[
                self._translated_text(_content=description, lang=lang)])
        self._current_vld = self._push(vld)
        mdv.ValueListDef.append(vld)
        self._ref_container = vld
        self._current_item_ref = None
        return self

    def with_value_list_ref(self, value_list_oid: str) -> ODMBuilder:
        """Set the ValueListRef of the most recent ItemDef (ODM 2.0 only).

        .. versionadded:: 0.3.0

        :param value_list_oid: OID of the ValueListDef.
        :returns: self, for chaining.
        :raises RuntimeError: if no ItemDef yet, or the model is not ODM 2.0.
        """
        self._require_v2("ValueListRef")
        item = self._require_item_def("with_value_list_ref")
        item.ValueListRef = self._model.ValueListRef(ValueListOID=value_list_oid)
        return self

    def with_where_clause_ref(self, where_clause_oid: str) -> ODMBuilder:
        """Add a WhereClauseRef to the most recent ItemRef (ODM 2.0 only).

        .. versionadded:: 0.3.0

        :param where_clause_oid: OID of the WhereClauseDef.
        :returns: self, for chaining.
        :raises RuntimeError: if no ItemRef yet, or the model is not ODM 2.0.
        """
        self._require_v2("WhereClauseRef")
        if self._current_item_ref is None:
            raise RuntimeError("Call add_item_ref() before with_where_clause_ref()")
        self._current_item_ref.WhereClauseRef.append(
            self._model.WhereClauseRef(WhereClauseOID=where_clause_oid))
        return self

    def with_coding(self, Code: Optional[str], System: str, **kwargs: Any) -> ODMBuilder:
        """Add a Coding to the most recent ItemDef, ItemGroupDef, CodeListItem or StudyEventDef.

        After :meth:`add_code_list` the target is that list's last CodeListItem;
        to code the other items, give each item dict a ``"Coding"`` list. ODM 2.0
        only.

        .. versionadded:: 0.3.0

        :param Code: The code, e.g. ``"C25150"``.
        :param System: The code system, e.g. ``"http://www.cdisc.org"``.
        :param kwargs: Additional Coding attributes (SystemName, SystemVersion,
            Label, href, ref, CommentOID).
        :returns: self, for chaining.
        :raises RuntimeError: if no such element has been added, the code list has
            no items, or the model is not ODM 2.0.
        """
        self._require_v2("Coding")
        target = self._latest("ItemDef", "ItemGroupDef", "CodeList", "StudyEventDef")
        if target is None:
            raise RuntimeError("Call add_item_def(), add_item_group_def(), add_code_list() "
                               "or add_study_event_def() before with_coding()")
        if type(target).__name__ == "CodeList":
            items = target.__dict__.get("CodeListItem") or []
            if not items:
                raise RuntimeError(f"CodeList {target.OID} has no CodeListItem to code")
            target = items[-1]
        attrs = dict(kwargs, System=System)
        if Code is not None:
            attrs["Code"] = Code
        target.Coding.append(self._model.Coding(**attrs))
        return self

    def with_origin(self, Type: str, Source: Optional[str] = None,
                    source_items: Optional[list] = None,
                    description: Optional[str] = None,
                    lang: str = "en") -> ODMBuilder:
        """Add an Origin to the most recent ItemRef or ItemGroupDef (ODM 2.0 only).

        ODM 2.0 puts Origin on ItemRef and ItemGroupDef, not on ItemDef. The new
        Origin becomes the target of :meth:`with_document_ref`.

        Each source item is a ``SourceItem`` element or a dict of its attributes
        plus ``"Resource"``, a list of ``Resource`` elements or attribute dicts
        (the XSD requires at least one)::

            .with_origin("Collected", "Investigator", description="From the CRF")
            .with_origin("Derived", source_items=[
                {"ItemOID": "IT.VSORRES", "Resource": [{"Type": "ODM", "Name": "VSORRES"}]}])

        .. versionadded:: 0.3.0

        :param Type: Origin type, e.g. ``"Collected"``, ``"Derived"``.
        :param Source: Origin source, e.g. ``"Investigator"``.
        :param source_items: Optional source items (wrapped in SourceItems).
        :param description: Optional Description text.
        :param lang: Language code for the Description (default ``"en"``).
        :returns: self, for chaining.
        :raises RuntimeError: if no ItemRef or ItemGroupDef yet, or the model is
            not ODM 2.0.
        """
        self._require_v2("Origin")
        target = self._latest("ItemRef", "ItemGroupDef")
        if target is None:
            raise RuntimeError("Call add_item_ref() or add_item_group_def() before with_origin()")
        M = self._model
        origin = M.Origin(Type=Type, **({"Source": Source} if Source is not None else {}))
        if description is not None:
            origin.Description = M.Description(TranslatedText=[
                self._translated_text(_content=description, lang=lang)])
        if source_items:
            built = []
            for item in source_items:
                if isinstance(item, OE.ODMElement):
                    built.append(item)
                    continue
                attrs = dict(item)
                resources = [r if isinstance(r, OE.ODMElement) else M.Resource(**r)
                             for r in attrs.pop("Resource", [])]
                built.append(M.SourceItem(Resource=resources, **attrs))
            origin.SourceItems = M.SourceItems(SourceItem=built)
        target.Origin.append(self._push(origin))
        return self

    def _item_def_text(self, method: str, field: str, text: str, lang: str) -> ODMBuilder:
        self._require_v2(field)
        item = self._require_item_def(method)
        M = self._model
        setattr(item, field, getattr(M, field)(TranslatedText=[
            self._translated_text(_content=text, lang=lang)]))
        return self

    def with_prompt(self, text: str, lang: str = "en") -> ODMBuilder:
        """Set the Prompt (the short CRF label) of the most recent ItemDef (ODM 2.0 only).

        .. versionadded:: 0.3.0
        """
        return self._item_def_text("with_prompt", "Prompt", text, lang)

    def with_definition(self, text: str, lang: str = "en") -> ODMBuilder:
        """Set the Definition of the most recent ItemDef (ODM 2.0 only).

        .. versionadded:: 0.3.0
        """
        return self._item_def_text("with_definition", "Definition", text, lang)

    def with_completion_instructions(self, text: str, lang: str = "en") -> ODMBuilder:
        """Set the CRFCompletionInstructions of the most recent ItemDef (ODM 2.0 only).

        .. versionadded:: 0.3.0
        """
        return self._item_def_text("with_completion_instructions",
                                   "CRFCompletionInstructions", text, lang)

    def add_nested_item_group_ref(self, **kwargs: Any) -> ODMBuilder:
        """Add an ItemGroupRef to the current ItemGroupDef (ODM 2.0 only).

        This nests one ItemGroupDef in another, e.g. a section in a form.
        ItemRefs and nested ItemGroupRefs keep the order you add them in, which
        the XSD allows (``ItemGroupDefGroup``); read it back with
        ``igd.children("ItemRef", "ItemGroupRef")``. To reference an
        ItemGroupDef from a StudyEventDef, use :meth:`add_item_group_ref`.

        .. versionadded:: 0.3.0

        :param kwargs: ItemGroupRef attributes (ItemGroupOID, Mandatory, OrderNumber, …).
        :returns: self, for chaining.
        :raises RuntimeError: if no ItemGroupDef yet, or the model is not ODM 2.0.
        """
        self._require_v2("ItemGroupDef/ItemGroupRef")
        if self._current_igd is None:
            raise RuntimeError("Call add_item_group_def() before add_nested_item_group_ref()")
        self._current_igd.ItemGroupRef.append(self._model.ItemGroupRef(**kwargs))
        return self

    # ------------------------------------------------------------------
    # Generic escape hatch
    # ------------------------------------------------------------------

    def _find_elem_field(self, parent: Any, element: Any):
        """Return ``(field, descriptor)`` on *parent* that accepts *element*.

        Prefers an exact class match, falling back to a subclass match
        (so a Define-XML subclass element still resolves).  Returns
        ``None`` if *parent* has no child field for *element*'s type.
        """
        elems = type(parent)._elems
        fallback = None
        for field, descr in elems.items():
            ec = getattr(descr, "element_class", None)
            if ec is None:
                continue
            if type(element) is ec:
                return field, descr
            if fallback is None and isinstance(element, ec):
                fallback = (field, descr)
        return fallback

    def _attach(self, parent: Any, element: Any) -> None:
        if not isinstance(element, OE.ODMElement):
            raise OdmlibTypeError(
                f"attach() expects an ODMElement, got "
                f"{type(element).__name__}")
        match = self._find_elem_field(parent, element)
        if match is None:
            accepted = sorted({
                d.element_class.__name__
                for d in type(parent)._elems.values()
                if getattr(d, "element_class", None) is not None})
            raise OdmlibTypeError(
                f"{type(parent).__name__} cannot hold "
                f"{type(element).__name__}. Accepted child elements: "
                f"{', '.join(accepted)}")
        field, descr = match
        if isinstance(descr, T.ODMListObject):
            getattr(parent, field).append(element)
        else:
            setattr(parent, field, element)

    def attach(self, parent: Any, element: Any) -> ODMBuilder:
        """Attach a pre-built ODMElement onto an explicit parent element.

        Escape hatch for any model element that has no dedicated
        ``add_*`` method.  The target child field is resolved from the
        parent's model definition — appended if it is a list element,
        assigned otherwise.

        :param parent: An ODMElement already in the tree being built
            (e.g. a value returned via :attr:`current`).
        :param element: A pre-built ODMElement to attach.
        :returns: self, for chaining.
        :raises OdmlibTypeError: if *element* is not an ODMElement or *parent*
            has no child field able to hold it.
        """
        self._attach(parent, element)
        return self

    def attach_to_current(self, element: Any) -> ODMBuilder:
        """Attach a pre-built ODMElement to the most recently added parent that accepts it.

        Tries every element the builder has created in the current
        MetaDataVersion (ItemGroupDef, ItemRef, ItemDef, CodeList, StudyEventDef,
        FormDef, MethodDef, ...), most recent first, then the MetaDataVersion and
        the Study, and attaches to the first that can hold *element*'s type.

        .. versionchanged:: 0.3.0
           Most recently added first. It used a fixed order (ItemDef, FormDef,
           StudyEventDef, ItemGroupDef, ...), so after ``add_study_event_def()``
           then ``add_item_group_def()`` an element both accept went to the
           StudyEventDef.

        :param element: A pre-built ODMElement to attach.
        :returns: self, for chaining.
        :raises OdmlibTypeError: if no active element can hold *element*.
        """
        for parent in reversed(self._recent):
            if self._find_elem_field(parent, element) is not None:
                self._attach(parent, element)
                return self
        raise OdmlibTypeError(
            f"No active element can hold {type(element).__name__}; "
            f"use attach(parent, element) with an explicit parent.")

    @property
    def current(self) -> dict:
        """The active context elements, for use with :meth:`attach`.

        Keys: ``study``, ``mdv``, ``item_group_def``, ``item_def``,
        ``form_def``, ``study_event_def``, ``value_list_def``, ``item_ref``
        (value is ``None`` if not set).

        .. versionchanged:: 0.3.0
           Added ``value_list_def`` and ``item_ref``.
        """
        return {
            "study": self._current_study,
            "mdv": self._current_mdv,
            "item_group_def": self._current_igd,
            "item_def": self._current_item_def,
            "form_def": self._current_form_def,
            "study_event_def": self._current_sed,
            "value_list_def": self._current_vld,
            "item_ref": self._current_item_ref,
        }

    # ------------------------------------------------------------------
    # Build
    # ------------------------------------------------------------------

    def build(self) -> Any:
        """Construct and return the top-level ODM object.

        Every element's children are put in model order, so the result passes
        ``verify_order()`` whatever order the ``add_*`` calls came in.

        .. versionchanged:: 0.3.0
           Children are put in model order. Calling ``add_item_def()`` before
           ``add_item_group_def()`` used to give a document whose ``validate()``
           reported ``OdmlibElementOrderError``.

        :returns: An ``ODM`` instance containing all added elements.
        """
        M = self._model
        odm = M.ODM(Study=self._studies, **self._file_attrs)
        _put_in_model_order(odm)
        return odm
