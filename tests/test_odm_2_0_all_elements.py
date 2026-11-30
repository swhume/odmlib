"""Acceptance gate 2: one hand-built document that uses every ODM 2.0 element.

``V030_DEV_PLAN.md`` section 7, gate 2: "A hand-built document exercising all 149 XSD
elements validates, round-trips through XML and JSON, and has no rule-checker errors."
The alignment guard (``test_odm_2_0_xsd_alignment.py``) proves there is a class for
every element and that each is reachable from ``ODM``; this module proves the classes
work *together*, in one schema-valid document:

* every one of the 149 model classes appears at least once;
* the document validates against the bundled ODM 2.0 XSD;
* it round-trips through XML (byte for byte) and through JSON (``to_dict()`` equal);
* it passes ``validate()`` with the OID checker and the ODM 2.0 business rules.

The ClinicalData, ReferenceData, Association and AdminData parts come from
``test_odm_2_0_clinical_data.py`` (P4); the metadata and study design are built here.
"""
from unittest import TestCase

import odmlib.loader as LD
import odmlib.ns_registry as NS
import odmlib.odm_2_0.model as ODM2
import odmlib.odm_loader as OL
from odmlib import create_oid_checker, create_rule_checker
from odmlib.odm_parser import ODMSchemaValidator

try:
    from . import test_odm_2_0_clinical_data as P4
except ImportError:                     # run from inside tests/
    import test_odm_2_0_clinical_data as P4

ODM20 = "http://www.cdisc.org/ns/odm/v2.0"
NCI = "http://www.cdisc.org"


def _tt(text):
    return [ODM2.TranslatedText(_content=text, lang="en", Type="text/plain")]


def _desc(text):
    return ODM2.Description(TranslatedText=_tt(text))


def _in_model_order(element):
    """Put every element's children in model order (assignment order otherwise wins)."""
    names = list(type(element)._elems)
    present = [k for k in element.__dict__ if k in names]
    ordered = sorted(present, key=names.index)
    if present != ordered:
        moved = {k: element.__dict__.pop(k) for k in present}
        for k in ordered:
            element.__dict__[k] = moved[k]
    for k in ordered:
        value = element.__dict__[k]
        for child in (value if isinstance(value, list) else [value]):
            if isinstance(child, ODM2.OE.ODMElement):
                _in_model_order(child)
    return element


def _protocol():
    timing = ODM2.StudyTiming(
        OID="TIM.1", Name="Visit timing",
        AbsoluteTimingConstraint=[ODM2.AbsoluteTimingConstraint(
            OID="TIM.ABS", Name="Screening day", StudyEventOID="SE.1",
            TimepointTarget="2026-01-05", Description=_desc("Screening on day 1"))],
        RelativeTimingConstraint=[ODM2.RelativeTimingConstraint(
            OID="TIM.REL", Name="Follow-up after screening", PredecessorOID="SE.1",
            SuccessorOID="SE.FU", Type="FinishToStart", TimepointRelativeTarget="P7D")],
        TransitionTimingConstraint=[ODM2.TransitionTimingConstraint(
            OID="TIM.TRN", Name="Wait before follow-up", TransitionOID="TR.1",
            TimepointTarget="P7D")],
        DurationTimingConstraint=[ODM2.DurationTimingConstraint(
            OID="TIM.DUR", Name="Screening lasts a day", StructuralElementOID="SE.1",
            DurationTarget="P1D")])
    estimand = ODM2.StudyEstimand(
        OID="EST.1", Name="Primary estimand", Level="Primary", Description=_desc("Estimand"),
        StudyTargetPopulationRef=ODM2.StudyTargetPopulationRef(StudyTargetPopulationOID="POP.1"),
        StudyInterventionRef=ODM2.StudyInterventionRef(StudyInterventionOID="INT.1"),
        StudyEndPointRef=ODM2.StudyEndPointRef(StudyEndPointOID="EP.1"),
        IntercurrentEvent=[ODM2.IntercurrentEvent(Description=_desc("Rescue medication"))],
        SummaryMeasure=ODM2.SummaryMeasure(Description=_desc("Difference in means")))
    return ODM2.Protocol(
        Description=_desc("Protocol"),
        StudySummary=ODM2.StudySummary(StudyParameter=[ODM2.StudyParameter(
            OID="PARM.1", Term="Trial Type",
            ParameterValue=ODM2.ParameterValue(
                Value="TREATMENT", Coding=[ODM2.Coding(Code="C49656", System=NCI)]))]),
        StudyStructure=ODM2.StudyStructure(
            Description=_desc("Single arm"),
            Arm=[ODM2.Arm(OID="ARM.1", Name="Active", WorkflowRef=ODM2.WorkflowRef(
                WorkflowOID="WF.1"))],
            Epoch=[ODM2.Epoch(OID="EPOCH.1", Name="Screening", SequenceNumber=1)]),
        TrialPhase=ODM2.TrialPhase(Value="PHASE II TRIAL"),
        StudyTimings=ODM2.StudyTimings(StudyTiming=[timing]),
        StudyIndications=ODM2.StudyIndications(StudyIndication=[ODM2.StudyIndication(
            OID="IND.1", Description=_desc("Hypertension"))]),
        StudyInterventions=ODM2.StudyInterventions(StudyIntervention=[ODM2.StudyIntervention(
            OID="INT.1", Description=_desc("Study drug"))]),
        StudyObjectives=ODM2.StudyObjectives(StudyObjective=[ODM2.StudyObjective(
            OID="OBJ.1", Name="Efficacy", Level="Primary",
            StudyEndPointRef=[ODM2.StudyEndPointRef(StudyEndPointOID="EP.1", OrderNumber=1)])]),
        StudyEndPoints=ODM2.StudyEndPoints(StudyEndPoint=[ODM2.StudyEndPoint(
            OID="EP.1", Name="Change in SBP", Type="Simple", Level="Primary",
            Description=_desc("Change from baseline in systolic BP"),
            FormalExpression=[ODM2.FormalExpression(
                Context="R", ExternalCodeLib=ODM2.ExternalCodeLib(
                    Library="endpoints", Method="change_from_baseline"))])]),
        StudyTargetPopulation=ODM2.StudyTargetPopulation(
            OID="POP.1", Name="Adults", Description=_desc("Adults with hypertension")),
        StudyEstimands=ODM2.StudyEstimands(StudyEstimand=[estimand]),
        InclusionExclusionCriteria=ODM2.InclusionExclusionCriteria(
            InclusionCriteria=ODM2.InclusionCriteria(Criterion=[ODM2.Criterion(
                OID="CRIT.IN", Name="Adult", ConditionOID="CND.ADULT")]),
            ExclusionCriteria=ODM2.ExclusionCriteria(Criterion=[ODM2.Criterion(
                OID="CRIT.EX", Name="Pregnant", ConditionOID="CND.PREG")])),
        StudyEventGroupRef=[ODM2.StudyEventGroupRef(StudyEventGroupOID="SEG.ALL",
                                                    Mandatory="Yes")],
        WorkflowRef=ODM2.WorkflowRef(WorkflowOID="WF.1"),
        Alias=[ODM2.Alias(Context="nci:ExtCodeID", Name="C15206")])


def _workflow():
    return ODM2.WorkflowDef(
        OID="WF.1", Name="Visits", Description=_desc("Screening then follow-up"),
        WorkflowStart=ODM2.WorkflowStart(StartOID="SE.1"),
        Transition=[ODM2.Transition(OID="TR.1", Name="To follow-up", SourceOID="SE.1",
                                    TargetOID="SE.FU"),
                    ODM2.Transition(OID="TR.2", Name="Early stop", SourceOID="SE.1",
                                    TargetOID="SE.FU")],
        Branching=[ODM2.Branching(
            OID="BR.1", Name="Continue?", Type="Exclusive",
            TargetTransition=[ODM2.TargetTransition(TargetTransitionOID="TR.1",
                                                    ConditionOID="CND.ADULT")],
            DefaultTransition=[ODM2.DefaultTransition(TargetTransitionOID="TR.2")])],
        WorkflowEnd=[ODM2.WorkflowEnd(EndOID="SE.FU")])


def _study():
    """P4's metadata, extended with every metadata and study-design element."""
    study = P4._metadata()
    mdv = study.MetaDataVersion[0]
    earlier = ODM2.MetaDataVersion(OID="MDV.0", Name="First version")
    study.MetaDataVersion.insert(0, earlier)

    mdv.Description = _desc("Every ODM 2.0 metadata element")
    mdv.Include = ODM2.Include(StudyOID="ST.1", MetaDataVersionOID="MDV.0")
    mdv.Standards = ODM2.Standards(Standard=[ODM2.Standard(
        OID="STD.1", Name="SDTMIG", Type="IG", Version="3.4", Status="Final")])
    mdv.AnnotatedCRF = ODM2.AnnotatedCRF(DocumentRef=[ODM2.DocumentRef(
        LeafID="LF.ACRF", PDFPageRef=[ODM2.PDFPageRef(Type="PhysicalRef", PageRefs="1")])])
    mdv.SupplementalDoc = ODM2.SupplementalDoc(DocumentRef=[ODM2.DocumentRef(LeafID="LF.GUIDE")])
    mdv.ValueListDef = [ODM2.ValueListDef(OID="VL.A", Description=_desc("By test"), ItemRef=[
        ODM2.ItemRef(ItemOID="IT.B", Mandatory="No", WhereClauseRef=[
            ODM2.WhereClauseRef(WhereClauseOID="WC.A")])])]
    mdv.WhereClauseDef = [ODM2.WhereClauseDef(OID="WC.A", RangeCheck=[ODM2.RangeCheck(
        ItemOID="IT.A", Comparator="EQ", CheckValue=[ODM2.CheckValue(_content="x")])])]
    mdv.Protocol = _protocol()
    mdv.WorkflowDef = [_workflow()]
    mdv.StudyEventGroupDef = [
        ODM2.StudyEventGroupDef(
            OID="SEG.ALL", Name="All visits", Description=_desc("Treatment period"),
            StudyEventGroupRef=[ODM2.StudyEventGroupRef(
                StudyEventGroupOID="SEG.FU", Mandatory="No",
                Description=_desc("Follow-up group"))],
            StudyEventRef=[ODM2.StudyEventRef(StudyEventOID="SE.1", Mandatory="Yes")],
            WorkflowRef=ODM2.WorkflowRef(WorkflowOID="WF.1"),
            Coding=[ODM2.Coding(Code="C98779", System=NCI)]),
        ODM2.StudyEventGroupDef(OID="SEG.FU", Name="Follow-up", StudyEventRef=[
            ODM2.StudyEventRef(StudyEventOID="SE.FU", Mandatory="No")]),
    ]
    mdv.StudyEventDef.append(ODM2.StudyEventDef(
        OID="SE.FU", Name="Follow-up", Repeating="No", Type="Scheduled",
        Alias=[ODM2.Alias(Context="CDASH", Name="FU")]))

    row = next(igd for igd in mdv.ItemGroupDef if igd.OID == "IG.ROW")
    row.Class = ODM2.Class(Name="BASIC DATA STRUCTURE", SubClass=[
        ODM2.SubClass(Name="TIME-TO-EVENT"),
        ODM2.SubClass(Name="MEDICAL DEVICE TIME-TO-EVENT", ParentClass="TIME-TO-EVENT")])
    row.WorkflowRef = ODM2.WorkflowRef(WorkflowOID="WF.1")
    row.ItemRef[0].Origin = [ODM2.Origin(
        Type="Derived", Description=_desc("From the source system"),
        SourceItems=ODM2.SourceItems(SourceItem=[ODM2.SourceItem(
            ItemOID="IT.A", Resource=[ODM2.Resource(
                Type="ODM", Name="IT.A", Selection=[ODM2.Selection(Path="/ODM")])])]),
        DocumentRef=[ODM2.DocumentRef(LeafID="LF.GUIDE")])]
    row.Leaf = ODM2.Leaf(ID="LF.ROWS", href="rows.xpt", Title=ODM2.Title(_content="Rows"))

    item = next(i for i in mdv.ItemDef if i.OID == "IT.A")
    item.Description = _desc("Item A")
    item.Definition = ODM2.Definition(TranslatedText=_tt("The A value"))
    item.Question = ODM2.Question(TranslatedText=_tt("What is A?"))
    item.Prompt = ODM2.Prompt(TranslatedText=_tt("A"))
    item.CRFCompletionInstructions = ODM2.CRFCompletionInstructions(TranslatedText=_tt("Enter A"))
    item.ImplementationNotes = ODM2.ImplementationNotes(TranslatedText=_tt("Free text"))
    item.CDISCNotes = ODM2.CDISCNotes(TranslatedText=_tt("Not an SDTM variable"))
    item.RangeCheck = [ODM2.RangeCheck(
        Comparator="NE", SoftHard="Soft", CheckValue=[ODM2.CheckValue(_content="none")],
        ErrorMessage=ODM2.ErrorMessage(TranslatedText=_tt("A must not be none")))]
    item.CodeListRef = ODM2.CodeListRef(CodeListOID="CL.FLAG")
    item.ValueListRef = ODM2.ValueListRef(ValueListOID="VL.A")
    item.Coding = [ODM2.Coding(Code="C25365", System=NCI)]
    item.Alias = [ODM2.Alias(Context="SDTM", Name="AVAL")]

    mdv.CodeList[0].CodeListItem[0].Decode = ODM2.Decode(TranslatedText=_tt("Reviewed"))
    mdv.ConditionDef = [
        ODM2.ConditionDef(
            OID="CND.ADULT", Name="Adult", Description=_desc("Age 18 or over"),
            MethodSignature=ODM2.MethodSignature(
                Parameter=[ODM2.Parameter(Name="age", DataType="integer")],
                ReturnValue=[ODM2.ReturnValue(Name="adult", DataType="boolean")]),
            FormalExpression=[ODM2.FormalExpression(
                Context="Python", Code=ODM2.Code(_content="age >= 18"))],
            Alias=[ODM2.Alias(Context="CDASH", Name="ADULT")]),
        ODM2.ConditionDef(OID="CND.PREG", Name="Pregnant", Description=_desc("Pregnant"),
                          MethodSignature=ODM2.MethodSignature()),
    ]
    mdv.MethodDef = [ODM2.MethodDef(
        OID="MT.1", Name="Derive A", Type="Computation", Description=_desc("Copy A"),
        MethodSignature=ODM2.MethodSignature(),
        FormalExpression=[ODM2.FormalExpression(Context="Python", Code=ODM2.Code(_content="a"))],
        DocumentRef=[ODM2.DocumentRef(LeafID="LF.GUIDE")])]
    mdv.CommentDef = [ODM2.CommentDef(OID="COM.1", Description=_desc("A comment"),
                                      DocumentRef=[ODM2.DocumentRef(LeafID="LF.GUIDE")])]
    mdv.Leaf = [ODM2.Leaf(ID="LF.ACRF", href="acrf.pdf", Title=ODM2.Title(_content="aCRF")),
                ODM2.Leaf(ID="LF.GUIDE", href="guide.pdf", Title=ODM2.Title(_content="Guide"))]
    return study


def _address():
    return ODM2.Address(
        StreetName=ODM2.StreetName(_content="Main Street"),
        HouseNumber=ODM2.HouseNumber(_content="1"),
        City=ODM2.City(_content="Springfield"),
        StateProv=ODM2.StateProv(_content="IL"),
        Country=ODM2.Country(_content="US"),
        PostalCode=ODM2.PostalCode(_content="62701"),
        GeoPosition=ODM2.GeoPosition(Longitude=-89.65, Latitude=39.78),
        OtherText=ODM2.OtherText(_content="Suite 100"))


def _admin_data():
    admin = P4._admin_data()
    user = admin.User[0]
    user.UserType = "Investigator"
    user.OrganizationOID = "ORG.1"
    user.UserName = ODM2.UserName(_content="jdoe")
    user.Prefix = ODM2.Prefix(_content="Dr.")
    user.Suffix = ODM2.Suffix(_content="MD")
    user.FullName = ODM2.FullName(_content="Jane Doe")
    user.GivenName = ODM2.GivenName(_content="Jane")
    user.FamilyName = ODM2.FamilyName(_content="Doe")
    user.Image = ODM2.Image(ImageFileName="jdoe.png", MimeType="image/png")
    user.Address = [_address()]
    user.Telecom = [ODM2.Telecom(TelecomType="Email", Value="jdoe@example.org")]
    admin.Organization = [ODM2.Organization(
        OID="ORG.1", Name="Hospital", Type="Site", LocationOID="LOC.1",
        Description=_desc("Study site"), Address=[_address()],
        Telecom=[ODM2.Telecom(TelecomType="Phone", Value="+1 555 0100")])]
    location = admin.Location[0]
    location.Address = [_address()]
    location.Telecom = [ODM2.Telecom(TelecomType="URL", Value="https://example.org")]
    return admin


def every_element_document():
    """An ODM 2.0 document in which each of the 149 model classes occurs."""
    odm = ODM2.ODM(
        FileType="Snapshot", Granularity="All", FileOID="ODM.GATE2", ODMVersion="2.0",
        CreationDateTime="2026-11-30T12:00:00", Description=_desc("Acceptance gate 2"),
        Study=[_study()], AdminData=[_admin_data()], ReferenceData=[P4._reference_data()],
        ClinicalData=[P4._clinical_data()], Association=[P4._association()])
    return _in_model_order(odm)


def model_classes():
    return {name for name in dir(ODM2)
            if isinstance(getattr(ODM2, name), type)
            and issubclass(getattr(ODM2, name), ODM2.OE.ODMElement)
            and getattr(ODM2, name) is not ODM2.OE.ODMElement}


def classes_used(root):
    found, stack = set(), [root]
    while stack:
        element = stack.pop()
        found.add(type(element).__name__)
        for value in element.__dict__.values():
            for child in (value if isinstance(value, list) else [value]):
                if isinstance(child, ODM2.OE.ODMElement):
                    stack.append(child)
    return found


class TestEveryElementDocument(TestCase):

    @classmethod
    def setUpClass(cls):
        cls.validator = ODMSchemaValidator(standard="odm", version="2.0")

    def setUp(self):
        NS.NamespaceRegistry(prefix="odm", uri=ODM20, is_default=True, is_reset=True)
        self.odm = every_element_document()

    def test_uses_all_149_classes(self):
        classes = model_classes()
        self.assertEqual(len(classes), 149)
        self.assertEqual(sorted(classes - classes_used(self.odm)), [])

    def test_validates_against_the_xsd(self):
        errors = [str(e).splitlines()[0]
                  for e in self.validator.xsd.iter_errors(self.odm.to_xml_string())]
        self.assertEqual(errors, [])

    def test_round_trips_through_xml(self):
        xml = self.odm.to_xml_string()
        loader = LD.ODMLoader(OL.XMLODMLoader(model_package="odm_2_0"))
        loaded = loader.create_odmlib(loader.load_odm_string(xml), "ODM")
        self.assertEqual(loaded.to_xml_string(), xml)
        self.assertEqual(classes_used(loaded), classes_used(self.odm))

    def test_round_trips_through_json(self):
        loader = LD.ODMLoader(OL.JSONODMLoader(model_package="odm_2_0"))
        loaded = loader.create_odmlib(loader.load_odm_string(self.odm.to_json()), "ODM")
        self.assertEqual(loaded.to_dict(), self.odm.to_dict())
        errors = [str(e).splitlines()[0]
                  for e in self.validator.xsd.iter_errors(loaded.to_xml_string())]
        self.assertEqual(errors, [])

    def test_passes_order_oid_and_business_rule_checks(self):
        checker = create_rule_checker("odm_2_0")
        errors = self.odm.validate(collect_errors=True,
                                   oid_checker=create_oid_checker("odm_2_0"),
                                   rule_checker=checker)
        self.assertEqual([str(e).splitlines()[0] for e in errors], [])
        self.assertEqual(checker.findings, [])
        self.assertEqual(checker.skipped, [])
