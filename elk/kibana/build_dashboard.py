#!/usr/bin/env python3
"""Generate dashboard.ndjson: the data view, Lens panels, a saved search and
the "Distributed Object Store" dashboard, in Kibana's saved-objects format.

    python3 elk/kibana/build_dashboard.py      # rewrites elk/kibana/dashboard.ndjson

Import with the Ansible elk role, or by hand:
    curl -X POST localhost:5601/api/saved_objects/_import?overwrite=true \
         -H 'kbn-xsrf: true' -F file=@elk/kibana/dashboard.ndjson
"""
import json
import pathlib

DATA_VIEW = "dos-logs"
# Saved-object versions of Kibana 9.5 (from its _bulk_create/_export). Without
# them, an import runs every migration since 7.x and fails on these objects.
CORE_VERSION = "8.8.0"
TYPE_VERSIONS = {"index-pattern": "8.0.0", "lens": "10.1.0", "search": "10.13.0", "dashboard": "10.3.0"}
OUT = pathlib.Path(__file__).with_name("dashboard.ndjson")


def col_date():
    return {"label": "@timestamp", "dataType": "date", "operationType": "date_histogram",
            "sourceField": "@timestamp", "isBucketed": True, "scale": "interval",
            "params": {"interval": "auto"}}


def col_count(label="Count"):
    return {"label": label, "customLabel": True, "dataType": "number", "operationType": "count",
            "isBucketed": False, "scale": "ratio", "sourceField": "___records___"}


def col_terms(field, label, size=10, order_col="count"):
    return {"label": label, "customLabel": True, "dataType": "string", "operationType": "terms",
            "sourceField": field, "isBucketed": True, "scale": "ordinal",
            "params": {"size": size, "orderBy": {"type": "column", "columnId": order_col},
                       "orderDirection": "desc", "otherBucket": True, "missingBucket": False}}


def col_metric(op, field, label, **params):
    c = {"label": label, "customLabel": True, "dataType": "number", "operationType": op,
         "sourceField": field, "isBucketed": False, "scale": "ratio"}
    if params:
        c["params"] = params
    return c


def lens(id_, title, vis_type, columns, order, visualization, query=""):
    return {
        "type": "lens", "id": id_,
        "attributes": {
            "title": title,
            "visualizationType": vis_type,
            "state": {
                "datasourceStates": {"formBased": {"layers": {"layer1": {
                    "columns": columns, "columnOrder": order, "incompleteColumns": {}}}}},
                "visualization": visualization,
                "query": {"query": query, "language": "kuery"},
                "filters": [],
            },
        },
        "references": [{"type": "index-pattern", "id": DATA_VIEW,
                        "name": "indexpattern-datasource-layer-layer1"}],
    }


def metric(id_, title, query, column=None):
    col = column or col_count(title)
    return lens(id_, title, "lnsMetric", {"m": col}, ["m"],
                {"layerId": "layer1", "layerType": "data", "metricAccessor": "m"}, query)


def bars_over_time(id_, title, split_field, split_label, query="", size=10):
    return lens(id_, title, "lnsXY",
                {"t": col_date(), "s": col_terms(split_field, split_label, size), "count": col_count()},
                ["s", "t", "count"],
                {"legend": {"isVisible": True, "position": "right"},
                 "preferredSeriesType": "bar_stacked",
                 "valueLabels": "hide",
                 "layers": [{"layerId": "layer1", "layerType": "data", "seriesType": "bar_stacked",
                             "xAccessor": "t", "accessors": ["count"], "splitAccessor": "s"}]},
                query)


objects = [
    {
        "type": "index-pattern", "id": DATA_VIEW,
        "attributes": {"title": "dos-logs-*", "name": "Distributed Object Store logs",
                       "timeFieldName": "@timestamp"},
        "references": [],
    },
    metric("dos-kpi-requests", "API requests", 'app.msg : "request"'),
    metric("dos-kpi-5xx", "Server errors (5xx)", 'status_class : "5xx"'),
    metric("dos-kpi-errors", "ERROR log lines", 'app.level : "ERROR"'),
    metric("dos-kpi-latency", "Avg request time (ms)", 'app.msg : "request"',
           col_metric("average", "app.duration_ms", "Avg request time (ms)")),
    bars_over_time("dos-logs-by-component", "Log lines by component", "component", "Component"),
    bars_over_time("dos-requests-by-status", "API requests by status", "status_class", "Status",
                   query='app.msg : "request"'),
    bars_over_time("dos-cluster-events", "Cluster events (registrations, failures, recovery)",
                   "app.msg", "Event", query='not app.msg : "request" and component : "controller"', size=8),
    lens("dos-levels", "Log levels", "lnsPie",
         {"g": col_terms("app.level", "Level", 5), "count": col_count()}, ["g", "count"],
         {"shape": "donut",
          "layers": [{"layerId": "layer1", "layerType": "data", "primaryGroups": ["g"],
                      "metrics": ["count"], "numberDisplay": "percent",
                      "categoryDisplay": "default", "legendDisplay": "default"}]}),
    lens("dos-routes", "Requests by route", "lnsDatatable",
         {"r": col_terms("app.route", "Route", 15, "count"),
          "mth": col_terms("app.method", "Method", 5, "count"),
          "count": col_count("Requests"),
          "avg": col_metric("average", "app.duration_ms", "Avg ms"),
          "p95": col_metric("percentile", "app.duration_ms", "p95 ms", percentile=95),
          "bytes": col_metric("sum", "app.bytes", "Bytes sent")},
         ["r", "mth", "count", "avg", "p95", "bytes"],
         {"layerId": "layer1", "layerType": "data",
          "columns": [{"columnId": c} for c in ["r", "mth", "count", "avg", "p95", "bytes"]]},
         'app.msg : "request"'),
    {
        "type": "search", "id": "dos-warnings-errors",
        # Kibana 9.5 Discover sessions keep their settings per tab.
        "attributes": {
            "title": "Warnings and errors",
            "tabs": [{
                "id": "warnings-errors",
                "label": "Warnings and errors",
                "attributes": {
                    "columns": ["component", "kubernetes.pod.name", "app.level", "app.msg", "app.error"],
                    "sort": [["@timestamp", "desc"]],
                    "kibanaSavedObjectMeta": {"searchSourceJSON": json.dumps({
                        "query": {"query": 'app.level : ("WARN" or "ERROR")', "language": "kuery"},
                        "filter": [],
                        "indexRefName": "kibanaSavedObjectMeta.searchSourceJSON.index"})},
                },
            }],
        },
        "references": [{"type": "index-pattern", "id": DATA_VIEW,
                        "name": "kibanaSavedObjectMeta.searchSourceJSON.index"}],
    },
]

# Dashboard layout: 48 columns wide.
layout = [
    ("dos-kpi-requests", "lens", 0, 0, 12, 7),
    ("dos-kpi-5xx", "lens", 12, 0, 12, 7),
    ("dos-kpi-errors", "lens", 24, 0, 12, 7),
    ("dos-kpi-latency", "lens", 36, 0, 12, 7),
    ("dos-logs-by-component", "lens", 0, 7, 24, 14),
    ("dos-requests-by-status", "lens", 24, 7, 24, 14),
    ("dos-cluster-events", "lens", 0, 21, 32, 15),
    ("dos-levels", "lens", 32, 21, 16, 15),
    ("dos-routes", "lens", 0, 36, 48, 14),
    ("dos-warnings-errors", "search", 0, 50, 48, 16),
]
panels, refs = [], []
for i, (oid, otype, x, y, w, h) in enumerate(layout, 1):
    pid = f"p{i}"
    # The number tiles show their own label; hide the panel title above it.
    config = {"hidePanelTitles": True} if oid.startswith("dos-kpi-") else {}
    panels.append({"type": otype, "panelIndex": pid, "gridData": {"x": x, "y": y, "w": w, "h": h, "i": pid},
                   "embeddableConfig": config, "panelRefName": f"panel_{pid}"})
    refs.append({"type": otype, "id": oid, "name": f"{pid}:panel_{pid}"})

objects.append({
    "type": "dashboard", "id": "dos-dashboard",
    "attributes": {
        "title": "Distributed Object Store",
        "description": "Requests, errors, cluster events and latency from the controller, workers and GUI.",
        "timeRestore": True, "timeFrom": "now-1h", "timeTo": "now",
        "refreshInterval": {"pause": False, "value": 30000},
        "panelsJSON": json.dumps(panels),
        "optionsJSON": json.dumps({"useMargins": True, "hidePanelTitles": False, "syncColors": True}),
        "kibanaSavedObjectMeta": {"searchSourceJSON": json.dumps(
            {"query": {"query": "", "language": "kuery"}, "filter": []})},
    },
    "references": refs,
})

for o in objects:
    o["coreMigrationVersion"] = CORE_VERSION
    o["typeMigrationVersion"] = TYPE_VERSIONS[o["type"]]

OUT.write_text("".join(json.dumps(o) + "\n" for o in objects))
print(f"wrote {len(objects)} objects to {OUT}")
