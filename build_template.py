"""Build "Retail profit bridge.pbit" from code: data model, DAX measures and report pages.

Power BI Desktop opens the .pbit, asks for the data folder and loads the CSV files.
Keeping the model as text makes every measure readable and reviewable on GitHub.
"""
import json
import zipfile
from pathlib import Path

HERE = Path(__file__).parent
NAME = "Retail profit bridge.pbit"
INK, SOFT, BLUE, ORANGE, AQUA, LINE = "#24344F", "#55637A", "#257DE0", "#F47230", "#00B894", "#D3DCE5"
QUIET = "#A9BDD3"      # bars that are not the story

# ---------------------------------------------------------------- data model
TABLES = {
    "Date": ("dates.csv", {"Date": "dateTime", "Year": "int64", "MonthNumber": "int64", "Month": "string"}),
    "Product": ("products.csv", {"ProductKey": "int64", "ProductName": "string", "Category": "string",
                                 "UnitPrice": "double", "UnitCost": "double"}),
    "Store": ("stores.csv", {"StoreKey": "int64", "StoreName": "string", "Region": "string"}),
    "Sales": ("sales.csv", {"SalesKey": "int64", "OrderDate": "dateTime", "ProductKey": "int64", "StoreKey": "int64",
                            "Quantity": "int64", "DiscountRate": "double", "SalesAmount": "double", "CostAmount": "double"}),
    "Target": ("targets.csv", {"Month": "dateTime", "StoreKey": "int64", "TargetAmount": "double"}),
}
M_TYPES = {"dateTime": "type date", "int64": "Int64.Type", "double": "type number", "string": "type text"}
HIDDEN = {"Product": ["ProductKey"], "Store": ["StoreKey"], "Date": ["MonthNumber"],
          "Sales": list(TABLES["Sales"][1]), "Target": list(TABLES["Target"][1])}

EUR, PCT = "#,0", "0.0%;-0.0%;0.0%"
MEASURES = json.loads((HERE / "measures.json").read_text(encoding="utf-8"))


def csv_partition(table, file, columns):
    types = ", ".join(f'{{"{c}", {M_TYPES[t]}}}' for c, t in columns.items())
    return {"name": table, "mode": "import", "source": {"type": "m", "expression": [
        "let",
        f'    Source = Csv.Document(File.Contents(DataFolder & "\\{file}"), [Delimiter = ",", Encoding = 65001, QuoteStyle = QuoteStyle.None]),',
        "    Headers = Table.PromoteHeaders(Source, [PromoteAllScalars = true]),",
        f'    Typed = Table.TransformColumnTypes(Headers, {{{types}}}, "en-US")',
        "in",
        "    Typed"]}}


def column(table, name, kind):
    c = {"name": name, "dataType": kind, "sourceColumn": name, "summarizeBy": "none"}
    if kind == "dateTime":
        c["formatString"] = "yyyy-mm-dd"
    if name in HIDDEN.get(table, []):
        c["isHidden"] = True
    if table == "Date" and name == "Month":
        c["sortByColumn"] = "MonthNumber"
    if table == "Date" and name == "Date":
        c["isKey"] = True
    return c


def model(folder):
    tables = []
    for table, (file, columns) in TABLES.items():
        t = {"name": table, "columns": [column(table, c, k) for c, k in columns.items()],
             "partitions": [csv_partition(table, file, columns)]}
        if table == "Date":
            t["dataCategory"] = "Time"
        if table in MEASURES:
            t["measures"] = [{"name": n, "expression": m["dax"], "formatString": EUR if m["format"] == "number" else PCT,
                              "description": m["description"]} for n, m in MEASURES[table].items()]
        tables.append(t)
    tables.append({"name": "Bridge", "columns": [
        {"name": "Step", "dataType": "string", "sourceColumn": "Step", "summarizeBy": "none", "sortByColumn": "Order"},
        {"name": "Order", "dataType": "int64", "sourceColumn": "Order", "summarizeBy": "none", "isHidden": True}],
        "partitions": [{"name": "Bridge", "mode": "import", "source": {"type": "m", "expression":
            '#table(type table [Step = text, Order = Int64.Type], {{"Volume", 1}, {"Product mix", 2}, {"Price and discounts", 3}, {"Unit cost", 4}})'}}]})
    link = lambda name, a, ac, b, bc: {"name": name, "fromTable": a, "fromColumn": ac, "toTable": b, "toColumn": bc}
    return {"name": "SemanticModel", "compatibilityLevel": 1550, "model": {
        "culture": "en-US", "dataAccessOptions": {"legacyRedirects": True, "returnErrorValuesAsNull": True},
        "defaultPowerBIDataSourceVersion": "powerBI_V3", "sourceQueryCulture": "en-US", "tables": tables,
        "relationships": [link("r1", "Sales", "OrderDate", "Date", "Date"), link("r2", "Sales", "ProductKey", "Product", "ProductKey"),
                          link("r3", "Sales", "StoreKey", "Store", "StoreKey"), link("r4", "Target", "Month", "Date", "Date"),
                          link("r5", "Target", "StoreKey", "Store", "StoreKey")],
        "expressions": [{"name": "DataFolder", "kind": "m", "expression":
            f'"{folder}" meta [IsParameterQuery = true, Type = "Text", IsParameterQueryRequired = true]'}],
        "annotations": [{"name": "__PBI_TimeIntelligenceEnabled", "value": "0"}]}}


# ---------------------------------------------------------------- report pages
def lit(v):
    if isinstance(v, bool):
        v = str(v).lower()
    elif isinstance(v, (int, float)):
        v = f"{v}D"
    else:
        v = f"'{v}'"
    return {"expr": {"Literal": {"Value": v}}}


def fill(c):
    return {"solid": {"color": lit(c)}}


def props(**kw):
    return [{"properties": kw}]


def visual(i, kind, box, roles, title=None, objects=None, order=None, names=None, title_style=None):
    """roles: {role: [("m" or "c", table, field), ...]}"""
    alias, select, projections = {}, [], {}
    for role, fields in roles.items():
        for k, table, field in fields:
            a = alias.setdefault(table, f"t{len(alias)}")
            ref = f"{table}.{field}"
            select.append({("Measure" if k == "m" else "Column"): {"Expression": {"SourceRef": {"Source": a}}, "Property": field},
                           "Name": ref, "NativeReferenceName": field})
            projections.setdefault(role, []).append({"queryRef": ref, **({"active": True} if k == "c" and kind != "tableEx" else {})})
    query = {"Version": 2, "From": [{"Name": a, "Entity": t, "Type": 0} for t, a in alias.items()], "Select": select}
    if order:
        k, table, field, direction = order
        query["OrderBy"] = [{"Direction": direction, "Expression": {("Measure" if k == "m" else "Column"): {
            "Expression": {"SourceRef": {"Source": alias[table]}}, "Property": field}}}]
    vc = {"background": props(show=lit(True), color=fill("#FFFFFF"), transparency=lit(0)),
          "border": props(show=lit(True), color=fill(LINE), radius=lit(10)),
          "title": props(show=lit(bool(title)), text=lit(title or ""), **{"fontSize": lit(13), "bold": lit(True), "fontColor": fill(INK), **(title_style or {})})}
    single = {"visualType": kind, "projections": projections, "prototypeQuery": query, "drillFilterOtherVisuals": True,
              "objects": objects or {}, "vcObjects": vc}
    if names:
        single["columnProperties"] = {ref: {"displayName": shown} for ref, shown in names.items()}
    return container(i, box, single)


def text(i, box, runs, background=None, radius=0):
    paragraphs = [{"textRuns": [{"value": v, "textStyle": {"fontSize": f"{s}pt", "color": c, **({"fontWeight": "bold"} if b else {})}}]} for v, s, c, b in runs]
    return container(i, box, {"visualType": "textbox", "drillFilterOtherVisuals": True, "objects": {"general": [{"properties": {"paragraphs": paragraphs}}]},
                              "vcObjects": {"background": props(show=lit(bool(background)), color=fill(background or "#FFFFFF"), transparency=lit(0)),
                                            "border": props(show=lit(bool(radius)), color=fill(LINE), radius=lit(radius)),
                                            "padding": props(left=lit(18), top=lit(8))}})


def header(title, subtitle):
    """Dark band across the page with the question the page answers."""
    return text(1, (0, 0, 1280, 84), [(title, 22, "#FFFFFF", True), (subtitle, 11, "#C9D6E4", False)], INK)


def only(category, colour):
    """Give one category its own colour, so the eye goes there first."""
    return {"properties": {"fill": fill(colour)}, "selector": {"data": [{"scopeId": {"Comparison": {"ComparisonKind": 0,
            "Left": {"Column": {"Expression": {"SourceRef": {"Entity": "Product"}}, "Property": "Category"}},
            "Right": {"Literal": {"Value": f"'{category}'"}}}}}]}}


def container(i, box, single):
    x, y, w, h = box
    pos = {"x": x, "y": y, "z": i * 1000, "width": w, "height": h, "tabOrder": i * 1000}
    config = {"name": f"visual{i:014d}", "layouts": [{"id": 0, "position": pos}], "singleVisual": single}
    return {"x": x, "y": y, "z": i * 1000, "width": w, "height": h, "tabOrder": i * 1000, "config": json.dumps(config), "filters": "[]"}


def card(i, x, measure, title, colour=INK):
    return visual(i, "card", (x, 100, 232, 88), {"Values": [("m", "Sales", measure)]}, title,
                  {"labels": props(fontSize=lit(24), color=fill(colour), labelDisplayUnits=lit(1)), "categoryLabels": props(show=lit(False))},
                  title_style={"fontSize": lit(11), "bold": lit(False), "fontColor": fill(SOFT), "alignment": lit("center")})


AXES = {"categoryAxis": props(showAxisTitle=lit(False), labelColor=fill(SOFT), fontSize=lit(10)),
        "valueAxis": props(show=lit(False), showAxisTitle=lit(False), gridlineShow=lit(False)),
        "legend": props(show=lit(False)), "labels": props(show=lit(True), color=fill(INK), fontSize=lit(10), labelDisplayUnits=lit(1000), labelPrecision=lit(0))}


def page(number, name, visuals):
    year = {"name": f"year{number}", "type": "Categorical", "howCreated": 1,
            "expression": {"Column": {"Expression": {"SourceRef": {"Entity": "Date"}}, "Property": "Year"}},
            "filter": {"Version": 2, "From": [{"Name": "d", "Entity": "Date", "Type": 0}], "Where": [{"Condition": {"In": {
                "Expressions": [{"Column": {"Expression": {"SourceRef": {"Source": "d"}}, "Property": "Year"}}],
                "Values": [[{"Literal": {"Value": "2025L"}}]]}}}]}}
    config = {"objects": {"background": props(color=fill("#EDF2F6"), transparency=lit(0))}}
    return {"id": number, "name": f"page{number:016d}", "displayName": name, "ordinal": number, "displayOption": 1, "width": 1280, "height": 720,
            "filters": json.dumps([year]), "config": json.dumps(config), "visualContainers": visuals}


def layout(open_page=0):
    s = lambda f: ("m", "Sales", f)
    region = lambda i: visual(i, "slicer", (1008, 9, 248, 66), {"Values": [("c", "Store", "Region")]}, None,
                              {"data": props(mode=lit("Dropdown")), "header": props(show=lit(True), fontColor=fill(SOFT))})
    labels = props(show=lit(True), color=fill(INK), fontSize=lit(10), labelPosition=lit("OutsideEnd"))
    first = [
        header("Sales grew in 2025, so why did profit fall?", "Gross profit 2025 against 2024, in euros. All data is synthetic."),
        region(2), card(3, 24, "Sales", "Sales"), card(4, 274, "Sales change %", "Sales against last year"),
        card(5, 524, "Gross profit", "Gross profit"), card(6, 774, "Gross profit change %", "Gross profit against last year", ORANGE),
        card(7, 1024, "Gross margin %", "Gross margin"),
        visual(8, "waterfallChart", (24, 204, 606, 430), {"Category": [("c", "Bridge", "Step")], "Y": [s("Bridge value")]},
               "What moved gross profit, thousand euros",
               {**AXES, "sentimentColors": props(increaseFill=fill(BLUE), decreaseFill=fill(ORANGE), totalFill=fill(INK))},
               ("c", "Bridge", "Step", 1)),
        visual(9, "clusteredBarChart", (650, 204, 606, 207), {"Category": [("c", "Product", "Category")], "Y": [s("Price effect")]},
               "Profit lost to lower prices and discounts, thousand euros",
               {**AXES, "dataPoint": props(defaultColor=fill(QUIET)) + [only("Furniture", ORANGE)]}, ("m", "Sales", "Price effect", 1)),
        visual(10, "clusteredBarChart", (650, 427, 606, 207), {"Category": [("c", "Product", "Category")], "Y": [s("Average discount %")]},
               "Average discount in 2025", {**AXES, "dataPoint": props(defaultColor=fill(QUIET)) + [only("Furniture", ORANGE)], "labels": labels},
               ("m", "Sales", "Average discount %", 2)),
        text(11, (24, 650, 1232, 50), [("All regions together: furniture was sold at an average discount of 11.8%, against about 3% elsewhere. "
                                        "That cost 58 thousand euros and used up most of the gain from higher volume.", 12, INK, False)], "#FFFFFF", 10),
    ]
    second = [
        header("Which stores missed the target?", "Sales 2025 against target, in euros. The target is last year plus 5%."),
        region(2),
        visual(3, "lineChart", (24, 100, 606, 534), {"Category": [("c", "Date", "Month")], "Y": [s("Sales"), s("Target sales")]},
               "Monthly sales and target, thousand euros",
               {"categoryAxis": props(showAxisTitle=lit(False), labelColor=fill(SOFT)),
                "valueAxis": props(showAxisTitle=lit(False), labelColor=fill(SOFT), labelDisplayUnits=lit(1000), gridlineColor=fill(LINE), start=lit(0)),
                "legend": props(show=lit(True), position=lit("Top"), labelColor=fill(SOFT)), "lineStyles": props(strokeWidth=lit(3)),
                "dataPoint": [{"properties": {"fill": fill(BLUE)}, "selector": {"metadata": "Sales.Sales"}},
                              {"properties": {"fill": fill("#9C9C9C")}, "selector": {"metadata": "Sales.Target sales"}}]},
               ("c", "Date", "Month", 1)),
        visual(4, "tableEx", (650, 100, 606, 534), {"Values": [("c", "Store", "StoreName"), s("Sales"), s("Target sales"), s("Against target"), s("Against target %")]},
               "Stores, furthest below target first",
               {"grid": props(gridHorizontalColor=fill(LINE), textSize=lit(13)), "columnHeaders": props(fontColor=fill(SOFT)),
                "columnFormatting": [{"properties": {"dataBars": {"positiveColor": fill("#9CC3F0"), "negativeColor": fill("#F9B896"), "axisColor": fill(LINE),
                                                                  "reverseDirection": lit(False), "hideText": lit(False)}},
                                      "selector": {"metadata": "Sales.Against target"}}]},
               ("m", "Sales", "Against target", 1),
               {"Store.StoreName": "Store", "Sales.Target sales": "Target", "Sales.Against target": "Gap", "Sales.Against target %": "Gap %"}),
        text(5, (24, 650, 1232, 50), [("All regions together: 7 of 12 stores missed the target. The three stores in the South were each more than 12% short.", 12, INK, False)], "#FFFFFF", 10),
    ]
    version = {"visual": "1.8.96", "report": "2.0.96", "page": "1.3.96"}
    return {"id": 0, "theme": "Bridge.json", "filters": "[]", "layoutOptimization": 0,
            "resourcePackages": [{"resourcePackage": {"name": "RegisteredResources", "type": 1, "disabled": False,
                                                      "items": [{"type": 201, "path": "Bridge.json", "name": "Bridge.json"}]}}],
            "sections": [page(0, "Why profit fell", first), page(1, "Stores and targets", second)],
            "config": json.dumps({"version": "5.68", "themeCollection": {"customTheme": {"name": "Bridge.json", "type": 1, "version": version}},
                                  "activeSectionIndex": open_page, "defaultDrillFilterOtherVisuals": True,
                                  "settings": {"useNewFilterPaneExperience": True, "useStylableVisualContainerHeader": True},
                                  "objects": {"outspacePane": props(expanded=lit(False), visible=lit(False))}})}


THEME = {"name": "Bridge", "dataColors": [BLUE, ORANGE, AQUA, "#F2A600", "#6A4CE2"], "foreground": INK, "background": "#FFFFFF", "tableAccent": BLUE,
         "textClasses": {"callout": {"fontFace": "Segoe UI Semibold"}, "title": {"fontFace": "Segoe UI Semibold"}, "label": {"fontFace": "Segoe UI"}}}
CONTENT_TYPES = ('\ufeff<?xml version="1.0" encoding="utf-8"?><Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types">'
                 '<Default Extension="json" ContentType="" />'
                 + "".join(f'<Override PartName="/{p}" ContentType="{t}" />' for p, t in
                           [("Version", ""), ("DataModelSchema", ""), ("DiagramLayout", ""), ("Report/Layout", ""),
                            ("Settings", "application/json"), ("Metadata", "application/json")]) + "</Types>")


def build(folder="C:\\retail-sales-power-bi\\data", target=HERE / NAME):
    wide = lambda o: (o if isinstance(o, str) else json.dumps(o, ensure_ascii=False)).encode("utf-16-le")
    with zipfile.ZipFile(target, "w", zipfile.ZIP_DEFLATED) as z:
        z.writestr("Version", wide("1.28"))
        z.writestr("[Content_Types].xml", CONTENT_TYPES.encode("utf-8"))
        z.writestr("DataModelSchema", wide(model(folder)))
        z.writestr("DiagramLayout", wide({"version": "1.1.0", "diagrams": []}))
        z.writestr("Report/Layout", wide(layout()))
        z.writestr("Settings", wide({"Version": 4, "ReportSettings": {}, "QueriesSettings": {"TypeDetectionEnabled": True, "RelationshipImportEnabled": True, "Version": "2.138.184.0"}}))
        z.writestr("Metadata", wide({"Version": 5, "AutoCreatedRelationships": [], "CreatedFrom": "OnPrem", "CreatedFromRelease": "2026.01"}))
        z.writestr("Report/StaticResources/RegisteredResources/Bridge.json", json.dumps(THEME))
    print("Wrote", target.name)


if __name__ == "__main__":
    build()
