"""Checks measuring point tables. One file describes the points of one controller."""
import ipaddress
from pathlib import Path

from ..pkg.errors import Refused, problem
from ..pkg.files import is_number, read_json
from . import bacnet, ipmi, modbus, mqtt, opcua, otlp, prometheus, snmp, sql, web
from .rest import REDFISH, REST

PROTOCOLS = {protocol.NAME: protocol for protocol in (
    modbus, opcua, bacnet, snmp, ipmi, REDFISH, prometheus, otlp, sql, REST, mqtt)}
FIELDS = {"resource", "metric", "address", "form", "unit", "scale", "valid", "interval_s", "counter"}


def network_address(text):
    """(host, port), or None."""
    host, _, port = str(text).rpartition(":")
    try:
        host = str(ipaddress.IPv4Address(host))
    except ValueError:
        return None
    return (host, int(port)) if port.isascii() and port.isdigit() and 0 < int(port) < 65536 else None


def read_tables(folder, signals, certificates):
    """All tables of a folder, or a refusal that names everything that is wrong."""
    problems, found, used = [], [], {}
    paths = sorted(Path(folder).glob("*.json"))
    if not paths:
        raise Refused(problem("refused.no_files", folder=str(folder)))
    for path in paths:
        content = read_json(path, problems)
        if content is not None:
            problems += _wrong(path.name, content, signals, used, certificates)
            found.append({"file": path.name, "unit_id": 1, **content} if isinstance(content, dict) else None)
    if problems:
        raise Refused(*problems)
    return [{**table, "points": [{"scale": 1, **point} for point in table["points"]]} for table in found]


def _wrong(file, table, signals, used, certificates):
    if not isinstance(table, dict):
        return [problem("refused.bad_type_file", file=file, item="table")]
    address, protocol = network_address(table.get("address")), PROTOCOLS.get(str(table.get("protocol")))
    unit, points = table.get("unit_id", 1), table.get("points")
    found = [problem("refused.bad_type_file", file=file, item=item) for item, right in {
        "protocol": protocol, "address": address, "points": isinstance(points, list) and points,
        "unit_id": isinstance(unit, int) and not isinstance(unit, bool) and 0 <= unit <= 255,
        "access": _is_login(table.get("access", "-")), "database": _is_login(table.get("database", "-")),
        "path": web.PATH.fullmatch(str(table.get("path", "/"))),
        "certificate": "certificate" not in table or protocol and protocol.KIND == "http"
        and _is_file(certificates, table["certificate"])}.items() if not right]
    for name in ("controller", "collected_by"):
        identifier = table.get(name)
        if not isinstance(identifier, str) or identifier not in signals.resources:
            found.append(problem("refused.unknown_target", file=file, id=str(identifier)))
    if address and not ipaddress.IPv4Address(address[0]).is_loopback:
        found.append(problem("refused.not_simulated", file=file, address=table["address"]))
    if found:
        return found
    stated = signals.resources[table["controller"]]["fields"].get("protocol")
    if stated not in (None, protocol.NAME):
        return [problem("refused.bad_type_file", file=file, item="protocol")]
    for number, point in enumerate(points, 1):
        found += [problem("refused.bad_point", file=file, number=number, item=item, point=_name(point))
                  for item in _wrong_fields(point, protocol, signals)]
        if found:
            continue
        for place in ((address, unit, cell) for cell in protocol.cells(point)):
            if place in used:
                found.append(problem("refused.point_twice", file=file, number=number, point=_name(point),
                                     item=point["address"], other=used[place]))
                break
            used[place] = _name(point)
        place = point["resource"], point["metric"]
        if place in used:
            found.append(problem("refused.point_twice", file=file, number=number, point=_name(point),
                                 item=" ".join(place), other=used[place]))
        used[place] = f"{file}, {point['address']}"
    return found


def _is_login(text):
    return isinstance(text, str) and text.isascii() and text.isprintable() and bool(text)


def _is_file(folder, name):
    return isinstance(name, str) and Path(name).name == name and (folder / name).is_file()


def _name(point):
    return " ".join(str(point.get(name)) for name in ("resource", "metric")) if isinstance(point, dict) else "–"


def _wrong_fields(point, protocol, signals):
    if not isinstance(point, dict):
        return ["point"]
    resource = point.get("resource")
    if not isinstance(resource, str) or resource not in signals.known:
        return ["resource"]
    metric = signals.known[resource].get(str(point.get("metric")))
    if metric is None or metric.calculated:
        return ["metric"]
    valid = point.get("valid")
    return sorted(set(point) - FIELDS) + [item for item, right in {
        "address": protocol.cells(point), "unit": point.get("unit") == metric.unit,
        "counter": isinstance(point.get("counter", False), bool),
        "scale": is_number(point.get("scale", 1)) and point.get("scale", 1) != 0,
        "valid": isinstance(valid, list) and len(valid) == 2 and all(map(is_number, valid)) and valid[0] < valid[1],
        "interval_s": point.get("interval_s") == metric.interval}.items() if not right]
