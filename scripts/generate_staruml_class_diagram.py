"""Generate a StarUML 6 class diagram (.mdj) from core/models.py, RBAC-organized.

Run:  python scripts/generate_staruml_class_diagram.py
Then export: "C:\\Program Files\\StarUML\\StarUML.exe" image market_rental_class_diagram.mdj -f png -o out.png -s "@Diagram"
"""
import json, itertools

_ids = itertools.count(1)
def eid():
    return f"GRMD{next(_ids):012d}="

def ref(i): return {"$ref": i}

STYLE = {
    "visible": True, "enabled": True, "lineColor": "#000000",
    "fillColor": "#ffffff", "fontColor": "#000000", "font": "Arial;12;0",
    "parentStyle": False, "containerChangeable": True, "containerExtending": False,
}

LABEL_STYLE = dict(STYLE, containerChangeable=True, containerExtending=True, parentStyle=True)

MODEL_ID = eid(); DIAG_ID = eid()

def label(x, y, w, h, text=None, visible=True, halign=2):
    d = {"_type": "LabelView", "_id": eid(), "_parent": None,
         **LABEL_STYLE, "left": x, "top": y, "width": w, "height": h,
         "autoResize": False, "underline": False,
         "horizontalAlignment": halign, "verticalAlignment": 5}
    if text is not None: d["text"] = text
    if not visible: d["visible"] = False
    return d

def class_view(cls, x, y, w, h):
    n = len(cls["attrs"])
    name_h, attr_h, op_h = 24, 13 * n + 8, 10
    name_id, attr_id, op_id, tpl_id = eid(), eid(), eid(), eid()
    labels = [
        label(x, y + 6, w - 6, 12, None, visible=False),          # template label (hidden)
        label(x, y + 6, w - 6, 12, None, visible=False),          # stereotype (no text -> hidden)
        label(x, y + 6, w - 6, 12, cls["name"]),                   # name
        label(x, y + 18, w - 6, 12, None, visible=False),          # namespace
        label(x, y + 18, w - 6, 12, None, visible=False),          # property
    ]
    for L in labels: L["_parent"] = ref(name_id)
    name_comp = {
        "_type": "UMLNameCompartmentView", "_id": name_id, "_parent": ref(cls["view_id"]),
        "model": ref(cls["id"]),
        **STYLE, "parentStyle": True, "containerExtending": True,
        "left": x, "top": y, "width": w, "height": name_h, "autoResize": False,
        "subViews": labels,
        "stereotypeLabel": ref(labels[1]["_id"]), "nameLabel": ref(labels[2]["_id"]),
        "namespaceLabel": ref(labels[3]["_id"]), "propertyLabel": ref(labels[4]["_id"]),
    }
    attr_comp = {
        "_type": "UMLAttributeCompartmentView", "_id": attr_id, "_parent": ref(cls["view_id"]),
        "model": ref(cls["id"]),
        **STYLE, "parentStyle": True, "containerExtending": True,
        "left": x, "top": y + name_h, "width": w, "height": attr_h, "autoResize": False,
        "subViews": [],
    }
    op_comp = {
        "_type": "UMLOperationCompartmentView", "_id": op_id, "_parent": ref(cls["view_id"]),
        "model": ref(cls["id"]),
        **STYLE, "parentStyle": True, "containerExtending": True,
        "left": x, "top": y + name_h + attr_h, "width": w, "height": op_h, "autoResize": False,
        "subViews": [],
    }
    tpl_comp = {
        "_type": "UMLTemplateParameterCompartmentView", "_id": tpl_id, "_parent": ref(cls["view_id"]),
        "model": ref(cls["id"]), "visible": False,
        **{**STYLE, "visible": False}, "parentStyle": True, "containerExtending": True,
        "left": x, "top": y, "width": w, "height": 0, "autoResize": False, "subViews": [],
    }
    view = {
        "_type": "UMLClassView", "_id": cls["view_id"], "_parent": ref(DIAG_ID),
        "model": ref(cls["id"]),
        "subViews": [name_comp, attr_comp, op_comp, tpl_comp],
        **STYLE,
        "left": x, "top": y, "width": w, "height": h, "autoResize": False,
        "stereotypeDisplay": "label", "showVisibility": True, "showNamespace": False,
        "showProperty": True, "showType": True, "wordWrap": False,
        "suppressAttributes": False, "suppressOperations": False,
        "showMultiplicity": True, "showOperationSignature": True,
        "nameCompartment": ref(name_id), "attributeCompartment": ref(attr_id),
        "operationCompartment": ref(op_id), "templateParameterCompartment": ref(tpl_id),
    }
    return view

# ---- class definitions (name, x, y, w, attrs[(name,type)], h computed) ----
RAW = [
 ("SystemSetting", 40, 80, 220, [
   ("municipality_name","CharField(200)"),("market_name","CharField(200)"),
   ("office_name","CharField(200)"),("receipt_prefix","CharField(20)"),
   ("default_due_day","PositiveIntegerField"),("penalty_type","CharField(20)"),
   ("penalty_value","DecimalField(10,2)"),("grace_period","PositiveIntegerField")]),
 ("User", 320, 80, 220, [
   ("username","CharField(150)"),("email","EmailField"),("is_staff","BooleanField"),
   ("is_superuser","BooleanField"),("is_active","BooleanField")]),
 ("UserProfile", 320, 210, 220, [
   ("user","OneToOneField -> User"),("role","CharField(admin|collector|tenant)"),
   ("phone","CharField(20)"),("address","TextField"),("must_change_password","BooleanField")]),
 ("AuditLog", 40, 240, 220, [
   ("user","ForeignKey -> User [null]"),("action","CharField(100)"),("module","CharField(100)"),
   ("description","TextField"),("ip_address","GenericIPAddressField"),("created_at","DateTimeField")]),
 ("MarketSection", 580, 80, 220, [
   ("name","CharField(100) [UQ]"),("description","TextField")]),
 ("StallType", 580, 170, 220, [
   ("name","CharField(100) [UQ]"),("description","TextField")]),
 ("Stall", 820, 80, 220, [
   ("stall_number","CharField(20) [UQ]"),("section","ForeignKey -> MarketSection"),
   ("stall_type","ForeignKey -> StallType [null]"),("size","DecimalField(8,2)"),
   ("monthly_rate","DecimalField(10,2)"),("status","CharField [Vacant/Occupied]")]),
 ("Tenant", 40, 400, 220, [
   ("tenant_id","CharField(20) [UQ]"),("user","OneToOneField -> User [null]"),
   ("full_name","CharField(200)"),("address","TextField"),("contact_number","CharField(20)"),
   ("business_name","CharField(200)"),("email","EmailField"),("status","CharField [Active]")]),
 ("RentalContract", 320, 400, 220, [
   ("tenant","ForeignKey -> Tenant"),("stall","ForeignKey -> Stall"),
   ("start_date","DateField"),("end_date","DateField [null]"),
   ("monthly_rent","DecimalField(10,2)"),("due_day","PositiveIntegerField"),
   ("security_deposit","DecimalField(10,2)"),("status","CharField [Active/Expired]")]),
 ("PenaltySetting", 600, 400, 220, [
   ("contract","ForeignKey -> RentalContract"),("penalty_type","CharField [fixed/%]"),
   ("penalty_value","DecimalField(10,2)"),("grace_period","PositiveIntegerField"),
   ("due_day","PositiveIntegerField"),("is_active","BooleanField")]),
 ("Billing", 860, 400, 220, [
   ("tenant","ForeignKey -> Tenant"),("stall","ForeignKey -> Stall"),
   ("contract","ForeignKey -> RentalContract"),("billing_month","PositiveIntegerField"),
   ("billing_year","PositiveIntegerField"),("rental_amount","DecimalField(10,2)"),
   ("penalty_amount","DecimalField(10,2)"),("total_due","DecimalField(10,2)"),
   ("amount_paid","DecimalField(10,2)"),("balance","DecimalField(10,2)"),
   ("due_date","DateField"),("status","CharField [Unpaid/Partial/Paid]")]),
 ("Notice", 1140, 400, 220, [
   ("tenant","ForeignKey -> Tenant"),("notice_type","CharField(30)"),
   ("notice_number","CharField(50) [UQ]"),("date_issued","DateField"),
   ("is_served","BooleanField"),("served_date","DateField [null]"),("content","TextField")]),
 ("Payment", 860, 660, 220, [
   ("receipt_number","CharField(50) [UQ]"),("tenant","ForeignKey -> Tenant"),
   ("stall","ForeignKey -> Stall"),("billing","ForeignKey -> Billing"),
   ("amount_paid","DecimalField(10,2)"),("payment_date","DateField"),
   ("payment_method","CharField [Cash/GCash]"),("official_receipt_no","CharField(50)"),
   ("collected_by","ForeignKey -> User [null]"),("status","CharField [Paid/Partial]")]),
 ("TenantLedger", 1140, 660, 220, [
   ("tenant","ForeignKey -> Tenant"),("billing","ForeignKey -> Billing"),
   ("payment","ForeignKey -> Payment [null]"),("transaction_date","DateField"),
   ("description","CharField(255)"),("debit","DecimalField(10,2)"),
   ("credit","DecimalField(10,2)"),("balance","DecimalField(10,2)")]),
]

classes = []
for name, x, y, w, attrs in RAW:
    cid, vid = eid(), eid()
    h = 24 + (13 * len(attrs) + 8) + 10
    classes.append({"name": name, "id": cid, "view_id": vid, "x": x, "y": y, "w": w, "h": h,
                    "attrs": attrs})
C = {c["name"]: c for c in classes}

def class_models():
    out = []
    for c in classes:
        m = {"_type": "UMLClass", "_id": c["id"], "_parent": ref(MODEL_ID), "name": c["name"],
             "ownedElements": [], "visibility": "public",
             "attributes": [{"_type": "UMLAttribute", "_id": eid(), "_parent": ref(c["id"]),
                             "name": a, "visibility": "protected", "isStatic": False,
                             "isLeaf": False, "type": t, "isReadOnly": False,
                             "isOrdered": False, "isUnique": False, "isDerived": False,
                             "aggregation": "none", "isID": False} for a, t in c["attrs"]],
             "operations": [], "isAbstract": False, "isFinalSpecification": False,
             "isLeaf": False, "isActive": False}
        out.append(m)
    return out

# associations: (tail, head, tailMult, headMult, route)
ASSCS = [
 ("User","UserProfile","1","1",    [(430,187),(430,210)]),
 ("User","AuditLog","1","0..*",    [(320,150),(300,150),(300,300),(260,300)]),
 ("User","Payment","1","0..*",     [(540,133),(555,133),(555,375),(830,375),(830,700),(860,700)]),
 ("MarketSection","Stall","1","0..*",[(800,114),(820,114)]),
 ("StallType","Stall","1","0..*",  [(800,204),(810,204),(810,160),(820,160)]),
 ("Stall","RentalContract","1","0..*",[(930,200),(930,385),(440,385),(440,400)]),
 ("Tenant","RentalContract","1","0..*",[(260,470),(320,470)]),
 ("RentalContract","Billing","1","0..*",[(440,546),(440,608),(900,608),(900,598)]),
 ("RentalContract","PenaltySetting","1","0..*",[(540,480),(600,480)]),
 ("Tenant","Billing","1","0..*",   [(160,546),(160,625),(940,625),(940,598)]),
 ("Billing","Payment","1","0..*",  [(990,598),(990,660)]),
 ("Tenant","Notice","1","0..*",    [(260,420),(290,420),(290,345),(1200,345),(1200,400)]),
 ("Billing","TenantLedger","1","0..*",[(1080,430),(1110,430),(1110,700),(1140,700)]),
 ("Payment","TenantLedger","0..1","0..*",[(1080,730),(1140,730)]),
]

def assoc_models_and_views():
    models, views = [], []
    for tail, head, m1, m2, pts in ASSCS:
        t, h = C[tail], C[head]
        aid = eid()
        end1 = {"_type": "UMLAssociationEnd", "_id": eid(), "_parent": ref(aid),
                "reference": ref(t["id"]), "name": "", "visibility": "public",
                "navigable": "unspecified", "aggregation": "none", "multiplicity": m1,
                "defaultValue": "", "isReadOnly": False, "isOrdered": False,
                "isUnique": False, "isDerived": False, "isID": False}
        end2 = {"_type": "UMLAssociationEnd", "_id": eid(), "_parent": ref(aid),
                "reference": ref(h["id"]), "name": "", "visibility": "public",
                "navigable": "unspecified", "aggregation": "none", "multiplicity": m2,
                "defaultValue": "", "isReadOnly": False, "isOrdered": False,
                "isUnique": False, "isDerived": False, "isID": False}
        models.append({"_type": "UMLAssociation", "_id": aid, "_parent": ref(MODEL_ID),
                       "name": "", "ownedElements": [], "visibility": "public",
                       "end1": end1, "end2": end2, "isDerived": False})
        views.append({"_type": "UMLAssociationView", "_id": eid(), "_parent": ref(DIAG_ID),
                      "model": ref(aid), **STYLE,
                      "head": ref(h["view_id"]), "tail": ref(t["view_id"]),
                      "lineStyle": 0,
                      "points": ";".join(f"{x}:{y}" for x, y in pts),
                      "stereotypeDisplay": "label", "showVisibility": True,
                      "showProperty": True, "showMultiplicity": True, "showType": True})
    return models, views

def notes():
    out_v = []
    specs = [("«RBAC: ADMIN»  accounts · master data · settings · audit", 40, 30, 560, 22),
             ("«RBAC: COLLECTOR»\ncontracts · billing · notices", 40, 362, 230, 30),
             ("«COLLECTOR writes / TENANT reads»\nreceipts & ledgers", 1140, 585, 220, 40)]
    for text, x, y, w, h in specs:
        out_v.append({"_type": "UMLNoteView", "_id": eid(), "_parent": ref(DIAG_ID),
                      "left": x, "top": y, "width": w, "height": h, "autoResize": False,
                      "text": text, "wordWrap": True, "horzAlign": 0, "vertAlign": 3,
                      "visible": True, "font": "Arial;11;1"})
    return out_v

am, av = assoc_models_and_views()
nv = notes()
class_views = [class_view(c, c["x"], c["y"], c["w"], c["h"]) for c in classes]

diagram = {"_type": "UMLClassDiagram", "_id": DIAG_ID, "_parent": ref(MODEL_ID),
           "name": "Class Diagram", "visible": True, "showName": True,
           "owner": ref(MODEL_ID), "ownedViews": nv + class_views + av}

model = {"_type": "UMLModel", "_id": MODEL_ID, "_parent": None, "name": "MarketRentalSystem",
         "ownedElements": class_models() + am + [diagram], "visibility": "public"}
project = {"_type": "Project", "_id": eid(), "name": "market_rental_class_diagram",
           "ownedElements": [model]}
model["_parent"] = ref(project["_id"])

with open("market_rental_class_diagram.mdj", "w", encoding="utf-8") as f:
    json.dump(project, f, indent=1, ensure_ascii=False)
print("wrote market_rental_class_diagram.mdj",
      "classes:", len(classes), "assocs:", len(am), "views:", len(diagram["ownedViews"]))
