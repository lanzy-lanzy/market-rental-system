"""Generate three StarUML 6 use case diagrams (.mdj) — Admin, Collector, Tenant.

Run:  python scripts/generate_staruml_usecase_diagrams.py
Export each diagram:
  "C:\\Program Files\\StarUML\\StarUML.exe" image market_rental_usecase_diagrams.mdj -f png -o out.png -s "@Admin Use Cases"
"""
import json, itertools

_ids = itertools.count(1)
def eid():
    return f"GRUC{next(_ids):012d}="

def ref(i): return {"$ref": i}

STYLE = {
    "visible": True, "enabled": True, "lineColor": "#000000",
    "fillColor": "#ffffff", "fontColor": "#000000", "font": "Arial;12;0",
    "parentStyle": False, "containerChangeable": True, "containerExtending": False,
}
LABEL_STYLE = dict(STYLE, containerChangeable=True, containerExtending=True, parentStyle=True)

PROJECT_ID = eid()
MODEL_ID = eid()

def label(x, y, w, h, text=None, visible=True):
    d = {"_type": "LabelView", "_id": eid(), "_parent": None,
         **LABEL_STYLE, "left": x, "top": y, "width": w, "height": h,
         "autoResize": False, "underline": False,
         "horizontalAlignment": 2, "verticalAlignment": 5}
    if text is not None: d["text"] = text
    if not visible: d["visible"] = False
    return d

def name_compartment(owner_view_id, model_id, x, y, w):
    nc_id = eid()
    labels = [
        label(x, y + 6, w - 6, 12, None, visible=False),
        label(x, y + 6, w - 6, 12, None, visible=False),   # stereotype
        label(x, y + 6, w - 6, 12, None),                  # name (text set below)
        label(x, y + 18, w - 6, 12, None, visible=False),
        label(x, y + 18, w - 6, 12, None, visible=False),
    ]
    for L in labels: L["_parent"] = ref(nc_id)
    return {
        "_type": "UMLNameCompartmentView", "_id": nc_id, "_parent": ref(owner_view_id),
        "model": ref(model_id),
        **STYLE, "parentStyle": True, "containerExtending": True,
        "left": x, "top": y, "width": w, "height": 24, "autoResize": False,
        "subViews": labels,
        "stereotypeLabel": ref(labels[1]["_id"]), "nameLabel": ref(labels[2]["_id"]),
        "namespaceLabel": ref(labels[3]["_id"]), "propertyLabel": ref(labels[4]["_id"]),
    }

def simple_element_view(vtype, model, x, y, w, h, show_label):
    """Actor / UseCase / UseCaseSubject view: name compartment + hidden attr/op compartments."""
    vid = eid()
    comps = []
    nc = name_compartment(vid, model["_id"], x, y, w)
    nc["subViews"][2]["text"] = model["name"]
    comps.append(nc)
    for ct, key in [("UMLAttributeCompartmentView", "attributeCompartment"),
                    ("UMLOperationCompartmentView", "operationCompartment")]:
        cid = eid()
        comps.append({"_type": ct, "_id": cid, "_parent": ref(vid), "model": ref(model["_id"]),
                      **STYLE, "parentStyle": True, "containerExtending": True,
                      "left": x, "top": y, "width": w, "height": 0, "autoResize": False,
                      "subViews": []})
    attr_id = comps[1]["_id"]; op_id = comps[2]["_id"]
    tpl_id = eid()
    comps.append({"_type": "UMLTemplateParameterCompartmentView", "_id": tpl_id,
                  "_parent": ref(vid), "model": ref(model["_id"]), "visible": False,
                  **{**STYLE, "visible": False}, "parentStyle": True, "containerExtending": True,
                  "left": x, "top": y, "width": w, "height": 0, "autoResize": False,
                  "subViews": []})
    view = {
        "_type": vtype, "_id": vid, "_parent": None, "model": ref(model["_id"]),
        "subViews": comps, **STYLE,
        "left": x, "top": y, "width": w, "height": h, "autoResize": False,
        "stereotypeDisplay": "label", "showVisibility": True, "showNamespace": False,
        "showProperty": True, "showType": True, "wordWrap": False,
        "suppressAttributes": True, "suppressOperations": True,
        "showMultiplicity": True, "showOperationSignature": True,
        "nameCompartment": ref(nc["_id"]), "attributeCompartment": ref(attr_id),
        "operationCompartment": ref(op_id), "templateParameterCompartment": ref(tpl_id),
    }
    if vtype in ("UMLActorView", "UMLClassView"):
        view["suppressReceptions"] = True
    return view

# ---------------- content per role (mirrors DIAGRAMS.md figures 3.5a/b/c) ----------------
ROLES = [
    ("Admin Use Cases", "Administrator", "Public Market Rental System - Administrator Subsystem", [
        "Manage User Accounts and RBAC Roles",
        "Configure System Settings and Penalty Rules",
        "Manage Market Sections and Stalls",
        "Register Tenants and Approve Contracts",
        "Monitor Overdue Accounts and Delinquencies",
        "Generate Periodic Collection Reports",
        "Inspect System-Wide Audit Logs"]),
    ("Collector Use Cases", "Market Collector", "Public Market Rental System - Collector Subsystem", [
        "Search and Verify Tenant Account",
        "Check Outstanding Balance and Surcharges",
        "Process Rental Payment (Full / Partial)",
        "Issue Official Receipt (OR) Number",
        "Post Transaction to Tenant Ledger",
        "Generate Daily Collection Summary",
        "Issue Payment Reminder Notices"]),
    ("Tenant Use Cases", "Tenant / Stallholder", "Public Market Rental System - Tenant Self-Service Portal", [
        "Log In and Update Temporary Password",
        "View Personal Profile and Stall Details",
        "View Monthly Billing Statements",
        "Check Real-Time Balance and Applicable Dues",
        "Review Chronological Payment History",
        "View Statement of Account (Tenant Ledger)",
        "Receive and Acknowledge Municipal Notices"]),
]

UC_W, UC_H = 400, 72
UC_X = 340
UC_TOP0, UC_STEP = 95, 100
ACTOR_X, ACTOR_W, ACTOR_H = 70, 90, 120
SUBJ_X, SUBJ_Y, SUBJ_W = 250, 55, 560
SUBJ_H = UC_TOP0 + 7 * UC_STEP - SUBJ_Y + 10

models, diagrams = [], []
for diag_name, actor_name, subject_name, ucs in ROLES:
    DIAG_ID = eid()
    diag_models, diag_views, assoc_views = [], [], []

    actor = {"_type": "UMLActor", "_id": eid(), "_parent": ref(MODEL_ID),
             "name": actor_name, "ownedElements": [], "visibility": "public",
             "isAbstract": False, "isLeaf": False, "isRoot": False}
    actor_view = simple_element_view("UMLActorView", actor, ACTOR_X, 390, ACTOR_W, ACTOR_H, True)
    actor_view["_parent"] = ref(DIAG_ID)

    subject = {"_type": "UMLUseCaseSubject", "_id": eid(), "_parent": ref(MODEL_ID),
               "name": subject_name, "ownedElements": [], "visibility": "public"}
    subject_view = simple_element_view("UMLUseCaseSubjectView", subject, SUBJ_X, SUBJ_Y,
                                       SUBJ_W, SUBJ_H, True)
    subject_view["_parent"] = ref(DIAG_ID)
    subject_view["zIndex"] = -1
    subject_view["selectZIndex"] = -1
    subject_view["suppressReceptions"] = True

    for i, ucname in enumerate(ucs):
        uc = {"_type": "UMLUseCase", "_id": eid(), "_parent": ref(MODEL_ID),
              "name": ucname, "ownedElements": [], "visibility": "public",
              "extensionPoints": [], "isAbstract": False, "isLeaf": False, "isRoot": False}
        y = UC_TOP0 + i * UC_STEP
        uc_view = simple_element_view("UMLUseCaseView", uc, UC_X, y, UC_W, UC_H, True)
        uc_view["_parent"] = ref(DIAG_ID)

        aid = eid()
        corridor_x = 175 + i * 10
        mid_y = y + UC_H / 2
        start_y = 402 + i * 16
        route = f"{ACTOR_X + ACTOR_W}:{start_y};{corridor_x}:{start_y};{corridor_x}:{mid_y:.0f};{UC_X}:{mid_y:.0f}"
        end1 = {"_type": "UMLAssociationEnd", "_id": eid(), "_parent": ref(aid),
                "reference": ref(actor["_id"]), "name": "", "visibility": "public",
                "navigable": "unspecified", "aggregation": "none", "multiplicity": "",
                "defaultValue": "", "isReadOnly": False, "isOrdered": False,
                "isUnique": False, "isDerived": False, "isID": False}
        end2 = {"_type": "UMLAssociationEnd", "_id": eid(), "_parent": ref(aid),
                "reference": ref(uc["_id"]), "name": "", "visibility": "public",
                "navigable": "unspecified", "aggregation": "none", "multiplicity": "",
                "defaultValue": "", "isReadOnly": False, "isOrdered": False,
                "isUnique": False, "isDerived": False, "isID": False}
        assoc = {"_type": "UMLAssociation", "_id": aid, "_parent": ref(MODEL_ID),
                 "name": "", "ownedElements": [], "visibility": "public",
                 "end1": end1, "end2": end2, "isDerived": False}
        assoc_view = {"_type": "UMLAssociationView", "_id": eid(), "_parent": ref(DIAG_ID),
                      "model": ref(aid), **STYLE,
                      "head": ref(uc_view["_id"]), "tail": ref(actor_view["_id"]),
                      "lineStyle": 0,
                      "points": route,
                      "stereotypeDisplay": "label", "showVisibility": True,
                      "showProperty": True, "showMultiplicity": True, "showType": True}

        diag_models.extend([uc, assoc])
        diag_views.append(uc_view)
        assoc_views.append(assoc_view)

    # boundary first (zIndex -1), then all nodes, then all edges (StarUML arranges in order)
    diag_views = [subject_view, actor_view] + diag_views + assoc_views
    models.extend([actor, subject] + diag_models)

    diagram = {"_type": "UMLUseCaseDiagram", "_id": DIAG_ID, "_parent": ref(MODEL_ID),
               "name": diag_name, "visible": True, "showName": True,
               "owner": ref(MODEL_ID), "ownedViews": diag_views}
    diagrams.append(diagram)

model = {"_type": "UMLModel", "_id": MODEL_ID, "_parent": ref(PROJECT_ID),
         "name": "MarketRentalUseCases", "ownedElements": models + diagrams,
         "visibility": "public"}
project = {"_type": "Project", "_id": PROJECT_ID, "name": "market_rental_usecase_diagrams",
           "ownedElements": [model]}

# ---- validate: unique ids, every $ref resolves ----
blob = json.dumps(project)
def walk_ids(o):
    if isinstance(o, dict):
        if "_id" in o: yield o["_id"]
        for v in o.values(): yield from walk_ids(v)
    elif isinstance(o, list):
        for v in o: yield from walk_ids(v)
def walk_refs(o):
    if isinstance(o, dict):
        if "$ref" in o: yield o["$ref"]
        for v in o.values(): yield from walk_refs(v)
    elif isinstance(o, list):
        for v in o: yield from walk_refs(v)
ids = set(walk_ids(project)); refs = list(walk_refs(project))
dangling = [r for r in refs if r not in ids]
assert len(ids) == len(list(walk_ids(project))), "duplicate ids"
assert not dangling, f"dangling refs: {dangling[:5]}"

with open("market_rental_usecase_diagrams.mdj", "w", encoding="utf-8") as f:
    json.dump(project, f, indent=1, ensure_ascii=False)
print("wrote market_rental_usecase_diagrams.mdj | ids:", len(ids),
      "refs:", len(refs), "diagrams:", len(diagrams))
