"""Builds the W3C WoT Thing Description (TD 1.1) served at GET /."""
from lighting import MODES

B, I, S, N = {"type": "boolean"}, {"type": "integer"}, {"type": "string"}, {"type": "number"}
NB = {"oneOf": [B, {"type": "null"}]}
OBJ = {"type": "object"}
SCHEMAS = {
    "occupancy": {"count": I, "updatedAt": S},
    "confidence": {"state": {"type": "string", "enum": ["TRUSTED", "UNCERTAIN"]}, "reason": S, "updatedAt": S},
    "isFree": {"free": NB},
    "lightsOn": {"on": B},
    "overCapacity": {"over": NB, "capacity": I},
    "mode": {"mode": {"type": "string", "enum": list(MODES)}},
    "energySaved": {"todayKWh": N, "totalKWh": N, "netTodayKWh": N, "netTotalKWh": N, "assumptions": OBJ},
    "capacity": {"capacity": {"type": "integer", "minimum": 1, "maximum": 500}},
    "offDelay": {"seconds": {"type": "integer", "minimum": 10, "maximum": 86400}},
}
WRITABLE = ("capacity", "offDelay")
SENSOR_SCHEMAS = {
    "ultrasonic1": {"distanceCm": N, "baselineCm": N, "obstructed": B, "fault": B},
    "ultrasonic2": {"distanceCm": N, "baselineCm": N, "obstructed": B, "fault": B},
    "irLeft": {"obstacle": B}, "irRight": {"obstacle": B}, "pir": {"motion": B},
}


def build_td(base: str) -> dict:
    """base: e.g. 'https://192.168.1.50:8443/' (must end with '/')."""
    ct, bearer = "application/json", ["bearer_sc"]

    def form(path, op, secured=False):
        f = {"href": base + path, "op": op, "contentType": ct}
        return {**f, "security": bearer} if secured else f

    props = {}
    for name, fields in SCHEMAS.items():
        forms = [form(f"properties/{name}", "readproperty")]
        if name in WRITABLE:
            forms.append(form(f"properties/{name}", "writeproperty", True))
        props[name] = {"type": "object", "readOnly": name not in WRITABLE, "properties": fields, "forms": forms}
    for name, fields in SENSOR_SCHEMAS.items():
        props[name] = {"type": "object", "readOnly": True, "properties": fields,
                       "forms": [form(f"sensors/{name}", "readproperty")]}
    for name, path in (("energyDaily", "daily"), ("energyWeekly", "weekly"), ("energyCumulative", "cumulative")):
        props[name] = {"type": "object", "readOnly": True, "forms": [form(f"energy/{path}", "readproperty")]}
    props["energyConfig"] = {"type": "object", "properties": {"lampPowerW": N, "systemOverheadW": N},
                             "forms": [form("energy/config", "readproperty"), form("energy/config", "writeproperty", True)]}
    for name, path in (("occupancyHistory", "occupancy"), ("eventHistory", "events")):
        props[name] = {"type": "object", "readOnly": True, "uriVariables": {"from": S, "to": S},
                       "forms": [form("history/" + path + "{?from,to}", "readproperty")]}
    rid = {"type": "string", "minLength": 1, "maxLength": 64}
    ws = base.replace("https", "wss", 1)
    return {
        "@context": "https://www.w3.org/2022/wot/td/v1.1",
        "id": "urn:dev:smart-classroom:1", "title": "Smart Classroom",
        "securityDefinitions": {"nosec_sc": {"scheme": "nosec"}, "bearer_sc": {"scheme": "bearer", "in": "header"}},
        "security": ["nosec_sc"],
        "properties": props,
        "actions": {
            "setMode": {"input": {"type": "object", "required": ["mode", "requestId"],
                                  "properties": {"mode": {"type": "string", "enum": list(MODES)}, "requestId": rid}},
                        "forms": [form("actions/setMode", "invokeaction", True)]},
            "reconcileCount": {"input": {"type": "object", "required": ["count", "reason", "requestId"],
                                         "properties": {"count": {"type": "integer", "minimum": 0}, "reason": S, "requestId": rid}},
                               "forms": [form("actions/reconcileCount", "invokeaction", True)]},
            "login": {"forms": [form("auth/login", "invokeaction", True)]},
        },
        "events": {name: {"data": OBJ, "forms": [{"href": ws + "events/" + name, "op": "subscribeevent", "contentType": ct}]}
                   for name in ("stateChanged", "uncertainty", "capacityAlert")},
    }
