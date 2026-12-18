"""The protocols besides Modbus TCP and BACnet/IP, their simulated devices, and the scenarios that use them."""
import http.client
import json
import socket
import struct
import time

from aco.collection import ipmi, mqtt, opcua, otlp, prometheus, snmp, sql, web
from aco.collection.answers import BadAnswer, Denied, NoValue, Stated
from aco.collection.network import Inbox, Network
from aco.collection.point import CollectionPoint, Reader, exchange, reading
from aco.collection.rest import REDFISH, REST
from aco.collection.tables import PROTOCOLS
from aco.simulation.equipment import Controller

from .support import CATALOGUE, Airport, Case, slow

ADDRESSES = {  # two points that have a value, for each protocol
    "OPC UA": ("ns=2;s=belt.speed", "i=70000"), "SNMP": ("1.3.6.1.2.1.2.2.1.14.1", "1.3.6.1.4.1.32473.1.300.0"), "IPMI": ("sensor:1", "sensor:48"),
    "Redfish": ("/redfish/v1/Chassis/1/Thermal#/Temperatures/0/ReadingCelsius", "/redfish/v1/Chassis/1/Thermal#/Fans/0/Reading"),
    "Prometheus": ('up_ratio{job="a",side="b"}', "requests_total"), "OTLP": ("one/http.requests", "two/cpu.used"),
    "JDBC/PostgreSQL": ("load.used", "load.refused"), "REST": ("/api/a#/x/0/y", "/api/b#/z"),
    "MQTT": ("a/one#/value", "a/two#/value")}


def table(protocol, port=1, **changes):
    points = [{"resource": "it:host:x", "metric": f"m{place}", "address": address, "unit": "", "scale": 1, "valid": [0, 1e9],
               "interval_s": 15} for place, address in enumerate(ADDRESSES[protocol])]
    access = {"SNMP": "secret", "REST": "token", "Prometheus": None, "OTLP": None}.get(protocol, "reader:secret")
    return {"controller": "it:host:x", "collected_by": "it:host:x", "protocol": protocol, "address": f"127.0.0.1:{port}",
            "unit_id": 1, "points": points, **({"access": access} if access else {}), **changes}


def both_ways(found, value=lambda resource, metric: 40 if metric == "m0" else 120, **options):
    controller = Controller(found, value, **options)
    return controller, Reader(found, controller.answer, lambda *what: None)


class Examples(Case):
    """Messages that follow the published standards, written by hand."""

    def test_snmp(self):
        sent = snmp.frame(1, b"public", snmp.questions([{"address": "1.3.6.1.2.1.1.3.0"}])[0][0])
        self.assertEqual(sent.hex(), "302602010104067075626c6963a019020101020100020100300e300c06082b060102010103000500")
        answer = bytes.fromhex("302802010104067075626c6963a21b02010102010002010030103" "00e06082b0601020101030043020100")
        self.assertEqual(snmp.values(answer, sent, [{}]), [256])
        missing = answer[:-4] + b"\x80\x00"
        missing = bytes([0x30, 0x26]) + missing[2:13] + b"\xa2\x19" + missing[15:24] + b"\x30\x0e\x30\x0c" + missing[28:]
        self.assertEqual(snmp.values(missing, sent, [{}]), [None])

    def test_mqtt(self):
        self.assertEqual(mqtt.frame(9, True, mqtt.questions([{"address": "a/b#/x"}])[0][0]).hex(), "8208000a0003612f6200c000")
        sent, point = mqtt.frame(9, True, b"\x00\x03a/b\x00"), {"address": "a/b#/x"}
        message = b"\x31\x0c\x00\x03a/b" + b'{"x":5}'
        self.assertEqual(mqtt.values(b"\x90\x03\x00\x0a\x00" + message + b"\xd0\x00", sent, [point]), [5])
        self.assertRaises(BadAnswer, mqtt.values, b"\x90\x03\x00\x0a\x00" + message, sent, [point])  # the end is missing
        # A broker can send the messages after its answer to the ping.
        early = b"\x90\x03\x00\x0a\x00\xd0\x00"
        self.assertEqual([(mqtt.enough(data, sent), mqtt.complete(data, sent)) for data in (early[:5], early, early + message)],
                         [(False, False), (True, False), (True, True)])

    def test_prometheus(self):
        text = ('# HELP a "x"\n# TYPE a gauge\na{b="c,d\\"}",e="f"} 1.5 1700000000000\na{b="g"} 2\nc 3 # {id="1"} 4\n'
                "d NaN\nh_bucket{le=\"+Inf\"} 7\n# EOF\n").encode()
        answer = b"HTTP/1.1 200 OK\r\nTransfer-Encoding: chunked\r\n\r\n" + f"{len(text):x}".encode() + b"\r\n" + text + b"\r\n0\r\n\r\n"
        addresses = ('a{b="c,d\\"}"}', 'a{b="g"}', "a", "c", 'h_bucket{le="+Inf"}', "none")
        self.assertEqual(prometheus.values(answer, b"", [{"address": item} for item in addresses]), [1.5, 2, None, 3, 7, None])
        for bad in (b"HTTP/1.1 200 OK\r\nContent-Length: 4\r\n\r\na{ 1", b"HTTP/1.1 200 OK\r\nContent-Length: 9\r\n\r\na 1"):
            self.assertRaises(BadAnswer, prometheus.values, bad, b"", [{"address": "a"}])

    def test_http_states(self):
        for status, error in ((401, Denied), (403, Denied), (404, NoValue), (302, BadAnswer), (500, BadAnswer)):
            with self.assertRaises(error) as caught:
                web.body(f"HTTP/1.1 {status} X\r\nLocation: http://192.0.2.1/\r\nContent-Length: 0\r\n\r\n".encode())
            self.assertIs(type(caught.exception), error)

    def test_otlp(self):
        def message(**data):
            return {"resourceMetrics": [{"resource": {"attributes": [{"key": "service.name", "value": {"stringValue": "s"}}]},
                                         "scopeMetrics": [{"metrics": [{"name": "m", **data}]}]}]}
        point = [{"address": "s/m"}]
        old, new = ({"timeUnixNano": str(at), "asInt": str(value)} for at, value in ((1, 5), (2, 6)))
        for data, expected in (({"gauge": {"dataPoints": [new, old]}}, 6), (
                {"sum": {"dataPoints": [old], "aggregationTemporality": 2}}, 5), (
                {"sum": {"dataPoints": [old], "aggregationTemporality": 1}}, None)):  # only the growth, not the total
            self.assertTrue(otlp.fits(message(**data)))
            self.assertEqual(otlp.values(json.dumps([message(**data)]).encode(), b"", point), [expected])
        for wrong in ([], {}, {"resourceMetrics": [1]}, message(gauge={"dataPoints": [{"asInt": "x", "timeUnixNano": "1"}]})):
            self.assertFalse(otlp.fits(wrong))

    def test_opcua(self):
        point = {"address": "ns=1;s=a"}
        sent = opcua.frame(0, {"number": 4, "session": b"\x00\x00", "channel": bytes.fromhex("0700000001000000")},
                           opcua.questions([point])[0][0])
        self.assertEqual(sent[:28].hex(), f"4d534746{len(sent):02x}000000" "0700000001000000" "0500000005000000" "01007702")  # 631
        self.assertTrue(sent.endswith(bytes.fromhex("01000000" "030100" "0100000061" "0d000000" "ffffffff" "0000" "ffffffff")))

        def answer(values, service="7a02", status="00000000"):
            body = "0700000001000000" "0500000005000000" "0100" + service + "0000000000000000" "05000000" + status + \
                "00" "00000000" "000000" + values
            return b"MSGF" + struct.pack("<I", 8 + len(body) // 2) + bytes.fromhex(body)
        for value, expected in (("010b0000000000000440", 2.5), ("01040000" "", 0), ("0304fbff00008c80", -5), ("0200003480", None),
                                ("0d010100000000000000000000000000000000", 1)):
            self.assertEqual(opcua.values(answer("01000000" + value + "00000000"), sent, [point]), [expected], value)
        (bad,), (doubtful,) = (opcua.values(answer("01000000" "030b0000000000000440" + status + "00000000"), sent, [point])
                               for status in ("00008c80", "00009340"))
        self.assertEqual((bad, bad.quality, doubtful.quality), (2.5, "bad", "uncertain"))
        self.assertRaises(NoValue, opcua.values, answer("01000000" "010c0100000061" "00000000"), sent, [point])  # a text
        for status, error in (("00001f80", Denied), ("00002580", BadAnswer)):
            with self.assertRaises(error) as caught:
                opcua.values(answer("", "8d01", status), sent, [point])
            self.assertIs(type(caught.exception), error)
        whole = answer("01000000" "010b0000000000000440" "00000000")
        # The same in two parts.
        parts = b"MSGC" + struct.pack("<I", 60) + whole[8:60] + b"MSGF" + struct.pack("<I", len(whole) - 36) + whole[8:24] + whole[60:]
        self.assertEqual([opcua.complete(data, sent) for data in (parts[:60], parts[:-1], parts)], [False, False, True])
        self.assertEqual(opcua.values(parts, sent, [point]), [2.5])
        for broken in (whole[:-5], b"", whole[:20] + b"\x06" + whole[21:], b"MSGA" + whole[4:]):
            self.assertRaises(BadAnswer, opcua.values, broken, sent, [point])

    def test_ipmi_checksums(self):
        message = ipmi._message(1, ipmi.READ, b"\x01")
        self.assertEqual((sum(message[:3]) & 255, sum(message[3:]) & 255, message[:3].hex()), (0, 0, "2010d0"))
        self.assertRaises(BadAnswer, ipmi._content, ipmi._packet(0, 0, None, message[:-1] + b"\x00"))


class Addresses(Case):
    def test_wrong_ones_are_found(self):
        for protocol, right, wrong in (
                (opcua, "ns=2;s=a b.c", ("a", "ns=2", "ns=70000;s=a", "i=4294967296", "ns=2;g=1", "s=")),
                (snmp, "1.3.6.1.2.1.1.3.0", ("1.3", "2.1.1.1.1", "1.3.6.1.x.0", "1.3.6.1.99999999999.0", "1.3.6.01.2")),
                (ipmi, "sensor:17", ("sensor:255", "sensor", "fan:1", "sensor:-1")),
                (REDFISH, "/redfish/v1/Chassis/1/Power#/a/0", ("/api#/a", "/redfish/v1/x", "/redfish/v1/x#a", "/redfish/v1/x y#/a")),
                (REST, "/api?x=1#/a", ("api#/a", "http://192.0.2.1/#/a", "/a\r\nX: y#/a")),
                (prometheus, 'a:b{c="d"}', ("1a", 'a{c=d}', "a 1", 'a{c="d"', "")),
                (otlp, "service/metric.name", ("service", "/metric", "service/")),
                (sql, "view.column", ("view", "view.column.x", 'view."a"', "view.a; DROP", "View.a", "v.*")),
                (mqtt, "a/b#/x", ("a/#", "a/+/b#/x", "a/b", "#/x"))):
            self.assertTrue(protocol.cells({"address": right}), right)
            self.assertIsNone(protocol.cells({"address": right, "form": "uint16"}))
            for address in wrong:
                self.assertIsNone(protocol.cells({"address": address}), (protocol.NAME, address))

    def test_order_of_labels_makes_no_difference(self):
        self.assertEqual(*(prometheus.cells({"address": address}) for address in ('a{b="1",c="2"}', 'a{c="2",b="1"}')))


class BothSides(Case):
    """Collection and simulated device, connected inside the program."""

    def test_values(self):
        for protocol in ADDRESSES:
            with self.subTest(protocol):
                controller, reader = both_ways(table(protocol))
                for _ in range(3):
                    self.assertEqual([raw for _, raw in reader.read(reader.table["points"])[0]], [40, 120])
                self.assertEqual((reader.state, controller.writes), ("answered", 0))

    def test_one_point_without_value_does_not_hide_the_other(self):
        for protocol in ADDRESSES:
            with self.subTest(protocol):
                _, reader = both_ways(table(protocol), lambda resource, metric: 7 if metric == "m1" else None)
                values, answered = reader.read(reader.table["points"])
                self.assertEqual(([(point["metric"], raw) for point, raw in values], answered), ([("m1", 7)], True))

    def test_troubles_and_recovery(self):
        for protocol in ADDRESSES:
            for how, state in (("silent", "silent"), ("cut", "broken"), ("denied", "denied")):
                with self.subTest(protocol, how=how):
                    now = {"trouble": None}
                    controller, _ = both_ways(table(protocol), trouble=lambda now=now: now["trouble"])

                    def send(frame, controller=controller):
                        answer = controller.answer(frame)
                        if answer is None:
                            raise TimeoutError()
                        return answer
                    reader = Reader(controller.table, send, None)
                    points = reader.table["points"]
                    self.assertEqual(len(reader.read(points)[0]), 2)
                    now["trouble"] = how
                    first, second = (reader.read(points) for _ in range(2))  # the second begins with a new login
                    if how == "denied" and "access" not in controller.table:
                        continue  # nobody logs in
                    self.assertEqual((first, second), (([], False), ([], False)))
                    # An agent does not answer a wrong community, so nobody can tell it from a silent one.
                    self.assertEqual(reader.state, "silent" if protocol == "SNMP" and how == "denied" else state)
                    now["trouble"] = None
                    self.assertEqual((len(reader.read(points)[0]), reader.state), (2, "answered"))

    def test_wrong_login(self):
        for protocol in ADDRESSES:
            found = table(protocol)
            if "access" not in found:
                continue
            for wrong in ("wrong", "reader:wrong", "other:secret"):
                with self.subTest(protocol, wrong=wrong):
                    controller = Controller(found, lambda *point: 1)

                    def send(frame, controller=controller):
                        answer = controller.answer(frame)
                        if answer is None:
                            raise TimeoutError()
                        return answer
                    self.assertEqual(Reader({**found, "access": wrong}, send, None).read(found["points"]), ([], False))


class OnlyReading(Case):
    """What could change something is refused before it is sent, and by the device."""
    MODIFY = {
        "OPC UA": [opcua._message(b"MSG", bytes(16) + b"\x01\x00" + struct.pack("<H", service) + bytes(30))
                   for service in (673, 712, 488, 700)]  # write, call, add nodes, change the history
        + [opcua._message(b"HEL", bytes(24)) * 2, opcua._message(b"CLO", bytes(20))],
        "SNMP": [bytes.fromhex("302902010104067365637265" "74a31c020101020100020100301130" "0f060a2b060102010202010e01020105")],
        "IPMI": [ipmi._packet(0, 0, None, ipmi._message(1, (0, 2), b"\x00"))],  # switches the server off
        "Redfish": [b"POST /redfish/v1/Systems/1/Actions/ComputerSystem.Reset HTTP/1.1\r\nHost: a\r\n\r\n",
                    b"GET / HTTP/1.1\r\nHost: a\r\n\r\nDELETE / HTTP/1.1\r\nHost: a\r\n\r\n"],
        "REST": [b"PUT /api HTTP/1.1\r\nHost: a\r\n\r\n", b"GET / HTTP/1.1\r\nHost: a\r\n\r\nx"],
        "Prometheus": [b"POST /-/quit HTTP/1.1\r\nHost: a\r\n\r\n"],
        "JDBC/PostgreSQL": [sql._message(b"Q", text + b"\0") for text in (
            b"DROP TABLE a", b'SELECT "a" FROM "b"; DROP TABLE c', b'SELECT pg_terminate_backend(1) FROM "b"', b'SELECT "a" FROM "b" ')]
        + [struct.pack(">I", 17) + sql.VERSION + b"user\0a\0\0\0"],  # a session that could write
        "MQTT": [b"\x30\x05\x00\x01ax1", b"\x10\x10\x00\x04MQTT\x04\x06\x00\x3c\x00\x00\x00\x00", b"\x82\x06\x00\x01\x00\x01a\x00\x30\x03\x00\x01a"],
        "OTLP": [b"x"]}

    def test_refused_and_recorded(self):
        self.assertEqual(set(self.MODIFY), set(PROTOCOLS) - {"Modbus TCP", "BACnet/IP"})
        for protocol, frames in self.MODIFY.items():
            controller, recorded = Controller(table(protocol), lambda *point: 1), []
            reader = Reader(controller.table, controller.answer, lambda *what: recorded.append(what))
            for frame in frames + ([b"", b"\x00"] if protocol != "OTLP" else []):
                with self.subTest(protocol, frame=frame):
                    self.assertEqual(self.problems(reader.exchange, frame)[0][0], "refused.only_reading")
            self.assertEqual((controller.asked, len(recorded) >= len(frames)), (0, True))

    def test_the_devices_refuse_writes_themselves(self):
        for protocol, frame in (("SNMP", self.MODIFY["SNMP"][0]), ("REST", self.MODIFY["REST"][0]),
                                ("JDBC/PostgreSQL", self.MODIFY["JDBC/PostgreSQL"][0]), ("MQTT", self.MODIFY["MQTT"][0])):
            with self.subTest(protocol):
                controller, reader = both_ways(table(protocol))
                reader.read(reader.table["points"])
                controller.answer(frame)
                self.assertEqual(controller.writes, 1)


class OpcUa(Case):
    """What only OPC UA has: values that the controller itself calls bad, and a session that ends."""

    def test_quality(self):
        said = {"m0": "bad", "m1": "uncertain"}
        _, reader = both_ways(table("OPC UA"), quality=lambda resource, metric: said[metric])
        found = [reading(point, raw, 0) for point, raw in reader.read(reader.table["points"])[0]]
        self.assertEqual([(item["value"], item["quality"]) for item in found], [(40, "bad"), (120, "uncertain")])
        point = {**reader.table["points"][0], "valid": [0, 1]}
        self.assertEqual(reading(point, Stated(40, "uncertain"), 0)["quality"], "bad")  # the valid range still counts

    def test_counters_that_are_called_bad_give_no_rate(self):
        point, received = {**table("OPC UA")["points"][0], "counter": True}, []
        found, now = table("OPC UA", points=[point]), {"at": 0}
        controller = Controller(found, None, lambda *point: now["at"] * 2, quality=lambda *point: "bad" if now["at"] == 15 else "good")
        collector = CollectionPoint([Reader(found, controller.answer, None)], {"it:host:x": {}},
                                    lambda run, events: received.extend(events), None, 1, 0)
        for now["at"] in (0, 15, 30):
            collector.step(now["at"])
        self.assertEqual([(event["at"][-6:-1], event["value"]) for event in received], [("00:30", 2)])

    def test_a_new_login_before_the_session_ends(self):
        controller, reader = both_ways(table("OPC UA"))
        points = reader.table["points"]
        reader.read(points)
        before, asked = reader.place, controller.asked
        reader.read(points)
        self.assertIs(reader.place, before)
        self.assertEqual(controller.asked, asked + 1)
        for change in ({"until": 0}, {"used": time.monotonic() - 1000}):
            reader.place.update(change)
            before = reader.place
            self.assertEqual((len(reader.read(points)[0]), reader.state), (2, "answered"))
            self.assertIsNot(reader.place, before)

    def test_the_controller_refuses_writes_itself(self):
        controller, reader = both_ways(table("OPC UA"))
        reader.read(reader.table["points"])
        self.assertIn(struct.pack("<I", 0x801F0000), controller.answer(opcua.frame(0, reader.place, b"", 673)))
        self.assertEqual(controller.writes, 1)

    def test_no_password_for_a_server_that_wants_it_encrypted(self):
        controller, _ = both_ways(table("OPC UA"))
        sent = []

        def send(frame):
            sent.append(frame)
            login = b"login" + struct.pack("<I", 1) + b"\xff" * 12
            strict = b"login" + struct.pack("<I", 1) + b"\xff" * 8 + struct.pack("<i", 3) + b"RSA"
            answer = controller.answer(frame).replace(login, strict)
            return answer[:4] + struct.pack("<I", len(answer)) + answer[8:]
        reader = Reader(controller.table, send, None)
        self.assertEqual((reader.read(reader.table["points"]), reader.state), (([], False), "denied"))
        self.assertFalse(any(b"secret" in frame for frame in sent))


class Counters(Case):
    """A counter becomes the growth for each second."""

    def read(self, *counted):
        point = {**table("SNMP")["points"][0], "counter": True, "scale": 60}
        found, values = table("SNMP", points=[point]), iter(counted)
        controller = Controller(found, None, lambda resource, metric: 60 * next(values))
        received = []
        collector = CollectionPoint([Reader(found, controller.answer, None)], {"it:host:x": {}},
                                    lambda run, events: received.extend(events), None, 1, 0)
        return collector, received

    def test_last_exchange_without_login(self):
        """The community is replaced by as many stars; a counter shows only its raw value."""
        collector, _ = self.read(100)
        collector.readers[0].table["file"], shown = "x.json", []
        collector.show = shown.extend
        collector.step(0)
        (found,) = shown
        question = bytes.fromhex(found["question"]["hex"])
        self.assertNotIn(b"secret", question)
        self.assertIn(b"\x04\x06******", question)
        self.assertEqual((found["file"], found["run"], found["readings"][0]["raw"], found["readings"][0]["value"]), ("x.json", 1, 100, None))

    def test_growth(self):
        collector, received = self.read(100, 130, 130, 5, 35)
        for at in range(0, 75, 15):
            collector.step(at)
        # The first look has nothing to compare with, and at the fourth one the counter has begun again.
        self.assertEqual([(event["at"][-6:-1], event["value"]) for event in received], [("00:15", 120), ("00:30", 0), ("01:00", 120)])

    def test_after_a_gap_the_average(self):
        collector, received = self.read(0, 60)
        collector.step(0)
        collector.step(60)
        self.assertEqual(received[0]["value"], 60)

    def test_a_look_before_the_start(self):
        collector, received = self.read(0, 15)
        self.assertEqual(collector.looks_before(0), [-15])
        collector.look(-15)
        self.assertEqual(received, [])
        collector.step(0)
        self.assertEqual(received[0]["value"], 60)


class Receiver(Case):
    """What applications send by themselves."""

    def setUp(self):
        super().setUp()
        with socket.create_server(("127.0.0.1", 0)) as found:
            self.address = found.getsockname()
        self.inbox = Inbox(self.address)
        self.addCleanup(self.inbox.close)

    def post(self, body, path="/v1/metrics", kind="application/json"):
        connection = http.client.HTTPConnection(*self.address, timeout=5)
        try:
            connection.request("POST", path, body, {"Content-Type": kind})
            return connection.getresponse().status
        finally:
            connection.close()

    def test_only_fitting_messages_are_kept(self):
        controller = Controller(table("OTLP"), lambda *point: 3)
        for expected, *what in ((404, b"{}", "/v1/traces"), (415, b"{}", "/v1/metrics", "application/x-protobuf"), (400, b"{"),
                                (400, b"[]"), (200, controller.device.export())):
            self.assertEqual(self.post(*what), expected)
        reader = Reader(controller.table, self.inbox, None)
        self.assertEqual([raw for _, raw in reader.read(controller.table["points"])[0]], [3, 3])
        self.assertEqual((reader.read(controller.table["points"]), reader.state), (([], False), "silent"))  # nothing new


class Tables(Airport):
    def test_wrong_fields(self):
        self.open()
        self.collection.load("Li")
        for name, change, item in (
                ("messages-airport", {"certificate": "../simulated.pem"}, "certificate"),
                ("messages-airport", {"certificate": "none.pem"}, "certificate"),
                ("switch-core-a", {"certificate": "simulated.pem"}, "certificate"),
                ("switch-core-a", {"access": "a\nb"}, "access"), ("host-a-01", {"path": "metrics"}, "path"),
                ("database-airport", {"database": ""}, "database")):
            original = (self.catalogue / f"points/{name}.json").read_bytes()
            self.change_file(f"points/{name}", lambda content, change=change: content.update(change))
            (key, values), = self.problems(self.collection.load, "Li")
            self.assertEqual((key, values["item"]), ("refused.bad_type_file", item))
            (self.catalogue / f"points/{name}.json").write_bytes(original)

    def test_sensors_of_a_scenario_are_checked(self):
        self.open()
        right = {"resource": "mec:conveyor:cv-t3-010", "metric": "vibration", "at_minute": 1, "value": 1, "quality": "bad"}
        for wrong in ({"metric": "none"}, {"resource": "none"}, {"quality": "odd"}, {"value": None}, {"minutes": 0}):
            (key, values), = self.problems(self.simulation.run, self.scenario("protocols-sensor", sensors=[{**right, **wrong}]))
            self.assertEqual((key, values["item"]), ("refused.bad_type_file", "sensors"))

    def test_logins_are_not_shown(self):
        output = self.run_aco("load-points", "--json")[1]
        self.assertIn("switch-core-a.json", output)
        self.assertNotIn('"access"', output)

    def test_interfaces_of_a_scenario_are_checked(self):
        self.open()
        right = {"controller": "it:switch:core-a", "at_minute": 1, "how": "cut"}
        for wrong, key in (({"how": "slow"}, "refused.bad_type_file"), ({"minutes": 0}, "refused.bad_type_file"),
                           ({"controller": "it:switch:none"}, "refused.unknown_target")):
            name = self.scenario("protocols-quiet", interfaces=[{**right, **wrong}])
            self.assertEqual(self.problems(self.simulation.run, name)[0][0], key)


class OverTheNetwork(Airport):
    """Every protocol between two separate sides, on free ports."""

    def test_all_protocols(self):
        held = []
        for path in sorted((self.catalogue / "points").glob("*.json")):
            kind = socket.SOCK_DGRAM if json.loads(path.read_text(encoding="utf-8"))["protocol"] in (
                "BACnet/IP", "SNMP", "IPMI") else socket.SOCK_STREAM
            held.append(socket.socket(socket.AF_INET, kind))
            held[-1].bind(("127.0.0.1", 0))
            port = held[-1].getsockname()[1]
            self.change_file(f"points/{path.stem}", lambda content, port=port: content.update(address=f"127.0.0.1:{port}"))
        for found in held:
            found.close()
        self.open()
        self.collection.load("Li")
        network = self.simulation.equipment("protocols-quiet", "Li")
        self.addCleanup(network.close)
        running = {server.controller.table["file"] for server in network.servers}
        self.collection.store.replace([item for item in self.collection.tables() if item["file"] in running], "Li", "")
        self.assertEqual({item["protocol"] for item in self.collection.tables()}, set(PROTOCOLS))
        now = int(time.time())
        point = self.collection.begin("Li", now)
        self.addCleanup(lambda: [reader.send.close() for reader in point.readers])
        inbox = next(reader.send for reader in point.readers if isinstance(reader.send, Inbox))
        end = time.monotonic() + 15
        while not inbox.received and time.monotonic() < end:
            time.sleep(0.1)
        point.step(now)
        self.assertEqual({reader.table["file"]: reader.state for reader in point.readers}, dict.fromkeys(running, "answered"))
        expected = sum(not item.get("counter") for server in network.servers for item in server.controller.table["points"])
        read = self.signals.store.rows("SELECT count(*) FROM signals_reading WHERE run = ?", point.run)[0][0]
        self.assertEqual(read, expected + 3)  # and the answer time of three controllers; counters need a second look
        self.assertEqual(sum(server.controller.writes for server in network.servers), 0)

    def test_other_certificates_are_not_trusted(self):
        import ssl
        self.open()
        found = table("REST", certificate="simulated.pem")
        way = Network(found, PROTOCOLS["REST"], self.collection.certificates)
        self.assertEqual((way.trusted.verify_mode, way.trusted.check_hostname), (ssl.CERT_REQUIRED, True))
        self.assertEqual(len(way.trusted.get_ca_certs()), 1)


class Scenarios(Airport):
    def setUp(self):
        super().setUp()
        self.open()
        self.collection.load("Li")

    def check(self, name, seeds=(1, 2, 3)):
        for seed in seeds:
            result = self.simulation.run(name, seed)
            self.assertTrue(result["score"]["right"], (name, seed, result["score"]))
            self.assertEqual(self.signals.quarantine(result["run"]), [])
        return result["run"]

    def values(self, run, resource, metric):
        started = self.signals.run(run)["started"]
        return {item.at - started: item.value for item in
                self.signals.readings(run, resource, metric, started, started + 86400, arrived=2**62)}

    @slow
    def test_quiet(self):
        run = self.check("protocols-quiet")
        kept = self.collection.exchanges(run)
        protocols = {table["protocol"] for table in self.collection.tables() if table["file"] in kept}
        self.assertEqual(len(protocols), 11)
        self.assertTrue(all(item["run"] == run and item["readings"] for item in kept.values()))
        self.assertNotIn(b"simulated", b"".join(bytes.fromhex(item["question"]["hex"]) for item in kept.values()))  # logins
        for resource, metrics in self.signals.expected(run).items():
            for name, metric in metrics.items():
                self.assertEqual(len(self.values(run, resource, name)), 25 * 60 // metric.interval + 1, (resource, name))

    def test_the_same_values_as_without_protocols(self):
        self.change_file("scenarios/protocols-database", lambda content: content.update(through_points=False))
        direct = self.simulation.run("protocols-database")["run"]
        self.change_file("scenarios/protocols-database", lambda content: content.update(through_points=True))
        read = self.simulation.run("protocols-database")["run"]
        for resource, metric, tolerance in (
                ("it:database:fids-01", "connections_used", 0.01), ("it:database:fids-01", "queries", 0.1),
                ("it:gateway:flight-info", "response_time", 0.01), ("it:application:fids-core", "error_share", 0.01),
                ("it:switch:core-a", "traffic", 0.01), ("it:message-service:airport", "messages", 4.01)):
            one, other = (self.values(run, resource, metric) for run in (direct, read))
            self.assertEqual(one.keys(), other.keys())
            self.assertLess(max(abs(one[at] - other[at]) for at in one), tolerance, (resource, metric))

    def test_database(self):
        self.check("protocols-database")

    def test_pier(self):
        self.check("protocols-pier")

    def test_server_fan(self):
        self.check("protocols-server-fan")

    def test_login(self):
        self.check("protocols-login")

    @slow
    def test_sensor(self):
        run = self.check("protocols-sensor")
        belt = "mec:conveyor:cv-t3-010"
        started = self.signals.run(run)["started"]
        found = self.signals.readings(run, belt, "vibration", started, started + 3600, arrived=2**62)
        self.assertEqual([(item.value == 40, item.quality) for item in found], [(False, 0)] * 3 + [(True, 2)] * 10)
        shown = self.incidents.show(self.incidents.list(run)[0]["number"])
        self.assertEqual([(item["resource"], item["metric"], item["kind"]) for item in shown["alerts"]], [(belt, "vibration", "missing")])
        # A controller that does not know that its sensor is broken makes the conveyor look broken.
        self.change_file("scenarios/protocols-sensor", lambda content: content["sensors"][0].update(quality="good"))
        run = self.simulation.run("protocols-sensor")["run"]
        self.assertNotIn("missing", {item["kind"] for item in self.incidents.show(self.incidents.list(run)[0]["number"])["alerts"]})

    def test_outage(self):
        run = self.check("protocols-outage")
        values = self.values(run, "it:switch:core-a", "traffic")
        self.assertEqual(len(values), 101)  # everything was added later
        self.assertGreater(min(values.values()), 500)

    @slow
    def test_faulty(self):
        run = self.check("protocols-faulty")
        values = self.values(run, "it:switch:core-a", "traffic")
        self.assertNotIn(6 * 60, values)  # its counter began again
        self.assertTrue(500 < min(values.values()) and max(values.values()) < 1500)

    def test_a_run_that_stops_and_goes_on(self):
        self.change_file("scenarios/protocols-database", lambda content: content.update(minutes=8, faults=[], changes=[], expected={
            "incidents": 0, "cause": None, "kind": None, "trigger": None}))
        whole = self.simulation.run("protocols-database")["run"]
        stop = self.signals.run(whole)["started"] + 240

        class Stop(Exception):
            pass

        def look(now):
            if now == stop + 5:
                raise Stop()
        self.simulation.look = look
        self.assertRaises(Stop, self.simulation.run, "protocols-database")
        self.simulation.look, run = lambda now: None, whole + 1
        self.simulation._set(run, state="waiting")
        self.incidents.save(run)
        self.simulation.go_on(run)
        for resource, metric in (("it:switch:core-a", "traffic"), ("it:gateway:flight-info", "requests")):
            self.assertEqual(self.values(run, resource, metric), self.values(whole, resource, metric))


class Catalogue(Case):
    def test_every_protocol_has_a_sample(self):
        used = {json.loads(path.read_text(encoding="utf-8"))["protocol"] for path in (CATALOGUE / "points").glob("*.json")}
        self.assertEqual(used, set(PROTOCOLS))
