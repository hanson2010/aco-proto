"""Measuring point tables, both protocols, and what reads them with its buffer."""
import json
import os
import socket
import sqlite3
import struct
import subprocess
import sys
import threading
import time
from unittest import mock

from aco.collection import bacnet, modbus
from aco.collection.answers import BadAnswer, NoValue
from aco.collection.network import Network
from aco.collection.point import KEPT_S, Collector, Reader, reading
from aco.collection.store import Buffer
from aco.pkg.errors import Refused
from aco.simulation.equipment import Controller

from .support import ROOT, Airport, Case, write_json

BELT, BELT_4 = "mec:conveyor:cv-t3-003", "mec:conveyor:cv-t3-004"
CONTROLLER = "mec:controller:baggage-1"


def free_port(kind=socket.SOCK_STREAM):
    with socket.socket(socket.AF_INET, kind) as found:
        found.bind(("127.0.0.1", 0))
        return found.getsockname()[1]


class Tables(Airport):
    def setUp(self):
        super().setUp()
        self.open()

    def table(self, change=None, point=None, name="baggage-1"):
        """Changes the table and its third point. The refusal, as pairs of key and what it names."""
        def both(content):
            content.update(change or {})
            content["points"][2].update(point or {})
        self.change_file(f"points/{name}", both)
        return [(key, values.get("item") or values.get("id") or values.get("address"), values["file"])
                for key, values in self.problems(self.collection.load, "Li")]

    def test_sample(self):
        tables = self.collection.load("Li")
        self.assertEqual({table["controller"].split(":")[2]: len(table["points"]) for table in tables
                          if ":controller:" in table["controller"]},
                         {"baggage-1": 41, "baggage-2": 81, "escalators": 24, "power": 14, "cooling": 39,
                          "airfield-lighting": 15, "boarding-bridges": 12, "fire-alarm": 6})
        self.assertEqual(self.collection.tables(), tables)

    def test_every_wrong_field_names_file_and_point(self):
        self.collection.load("Li")
        before, file = self.collection.tables(), "baggage-1.json"
        original = (self.catalogue / "points/baggage-1.json").read_bytes()
        for change, point, expected in (
                (None, {"resource": "mec:conveyor:none"}, ("refused.bad_point", "resource")),
                (None, {"metric": "none"}, ("refused.bad_point", "metric")),
                (None, {"unit": "mA"}, ("refused.bad_point", "unit")),
                (None, {"scale": 0}, ("refused.bad_point", "scale")),
                (None, {"valid": [60, 0]}, ("refused.bad_point", "valid")),
                (None, {"interval_s": 30}, ("refused.bad_point", "interval_s")),
                (None, {"address": "input"}, ("refused.bad_point", "address")),
                (None, {"form": "text"}, ("refused.bad_point", "address")),
                (None, {"write": True}, ("refused.bad_point", "write")),
                (None, {"address": "input:1"}, ("refused.point_twice", "input:1")),
                (None, {"form": "uint32"}, ("refused.point_twice", "input:3")),
                (None, {"metric": "speed", "unit": "m/s"}, ("refused.point_twice", f"{'mec:conveyor:cv-t3-001'} speed")),
                ({"controller": "mec:controller:none"}, None, ("refused.unknown_target", "mec:controller:none")),
                ({"controller": None}, None, ("refused.unknown_target", "None")),
                ({"protocol": "Profinet"}, None, ("refused.bad_type_file", "protocol")),
                ({"protocol": "BACnet/IP"}, None, ("refused.bad_type_file", "protocol")),
                ({"address": "127.0.0.1"}, None, ("refused.bad_type_file", "address")),
                ({"address": "192.168.1.5:502"}, None, ("refused.not_simulated", "192.168.1.5:502")),
                ({"unit_id": 300}, None, ("refused.bad_type_file", "unit_id")),
                ({"points": []}, None, None)):
            (self.catalogue / "points/baggage-1.json").write_bytes(original)
            if expected is None:
                self.change_file("points/baggage-1", lambda content: content.update(points=[]))
                self.assertEqual(self.problems(self.collection.load, "Li")[0][0], "refused.bad_type_file")
            else:
                self.assertEqual(self.table(change, point)[0], (*expected, file), (change, point))
            self.assertEqual(self.collection.tables(), before)

    def test_names_the_point(self):
        self.change_file("points/baggage-1", lambda content: content["points"][2].update(unit="mA"))
        (_, values), = self.problems(self.collection.load, "Li")
        self.assertEqual((values["number"], values["point"]), (3, "mec:conveyor:cv-t3-001 motor_current"))

    def test_same_address_of_another_controller(self):
        self.change_file("points/boarding-bridges", lambda content: content.update(address="127.0.0.1:15021"))
        self.assertEqual({key for key, _ in self.problems(self.collection.load, "Li")}, {"refused.point_twice"})
        self.change_file("points/boarding-bridges", lambda content: content.update(unit_id=2))
        self.assertEqual(len(self.collection.load("Li")), 54)

    def test_other_files(self):
        (self.catalogue / "points/broken.json").write_text("{", encoding="utf-8")
        self.assertEqual(self.problems(self.collection.load, "Li")[0][0], "refused.bad_json")
        write_json(self.catalogue / "points/broken.json", [])
        self.assertEqual(self.problems(self.collection.load, "Li")[0][0], "refused.bad_type_file")
        self.assertEqual(self.problems(self.collection.load, "Li", self.folder / "none")[0][0], "refused.no_files")

    def test_rights(self):
        self.assertEqual(self.problems(self.collection.load, "Chen")[0][0], "refused.role")
        self.assertEqual(self.collection.tables(), [])

    def test_commands(self):
        self.assertIn("No measuring points", self.run_aco("points")[1])
        self.assertIn("127.0.0.1:15021, measuring points: 41", self.run_aco("load-points", "--by", "Li")[1])
        self.change_file("points/baggage-1", lambda content: content["points"][0].pop("valid"))
        code, _, error = self.run_aco("load-points", "--by", "Li")
        self.assertEqual(code, 1)
        self.assertIn("baggage-1.json, point 1 (mec:conveyor:cv-t3-001 load): valid", error)
        self.assertIn("measuring points: 41", self.run_aco("points")[1])


class Values(Case):
    def test_scale_and_valid_range(self):
        point = {"resource": BELT, "metric": "motor_current", "unit": "A", "scale": 0.1, "valid": [0, 60]}
        self.assertEqual((reading(point, 152, 0)["value"], reading(point, 152, 0)["quality"]), (15.2, "good"))
        point |= {"metric": "temperature", "unit": "°C", "valid": [-40, 150]}
        self.assertEqual((reading(point, 32767, 0)["value"], reading(point, 32767, 0)["quality"]), (3276.7, "bad"))


class ModbusFrames(Case):
    """The examples of the Modbus Application Protocol Specification V1.1b3, with the header of Modbus TCP."""

    def points(self, kind, first, count, form):
        return [{"address": f"{kind}:{first + place}", "form": form} for place in range(count)]

    def values(self, points, answer, number=1, unit=17):
        (request, group), = modbus.questions(points)
        sent = modbus.frame(number, unit, request)
        self.assertTrue(modbus.only_reads(sent))
        body = bytes.fromhex(answer)
        return request.hex(), modbus.values(struct.pack(">HHHB", number, 0, len(body) + 1, unit) + body, sent, group)

    def test_read_holding_registers(self):
        self.assertEqual(self.values(self.points("holding", 107, 3, "uint16"), "0306022b00000064"),
                         ("03006b0003", [555, 0, 100]))

    def test_read_coils(self):
        request, found = self.values(self.points("coil", 19, 19, "bit"), "0103cd6b05")
        self.assertEqual(request, "0100130013")
        self.assertEqual(found, [1, 0, 1, 1, 0, 0, 1, 1, 1, 1, 0, 1, 0, 1, 1, 0, 1, 0, 1])

    def test_read_input_register(self):
        self.assertEqual(self.values(self.points("input", 8, 1, "uint16"), "0402000a"), ("0400080001", [10]))

    def test_forms(self):
        for form, data, expected in (("int16", "fffe", -2), ("uint32", "00010000", 65536), ("int32", "ffffffff", -1),
                                     ("float32", "41733333", struct.unpack(">f", bytes.fromhex("41733333"))[0])):
            self.assertEqual(self.values(self.points("input", 0, 1, form), f"04{len(data) // 2:02x}{data}")[1], [expected])

    def test_errors_and_broken_answers(self):
        points = self.points("holding", 107, 3, "uint16")
        self.assertRaises(NoValue, self.values, points, "8302")
        for answer in ("0304022b0000", "0306022b0000", "0406022b00000064", "03"):
            self.assertRaises(BadAnswer, self.values, points, answer)
        self.assertRaises(BadAnswer, modbus.rest, bytes.fromhex("000100010006"))
        self.assertRaises(BadAnswer, modbus.rest, bytes.fromhex("00010000ffff"))

    def test_questions_are_joined(self):
        points = [*self.points("input", 0, 130, "uint16"), *self.points("input", 200, 1, "float32"),
                  *self.points("holding", 0, 2, "uint16")]
        asked = [struct.unpack(">BHH", request) for request, _ in modbus.questions(points)]
        self.assertEqual(asked, [(3, 0, 2), (4, 0, 125), (4, 125, 5), (4, 200, 2)])


class BacnetFrames(Case):
    """The example for ReadProperty in annex F of ANSI/ASHRAE 135."""
    POINT = {"address": "analog-input:5"}
    ANSWER = "30010c0c0000000519553e444290999a3f"

    def frame(self, body, control="00"):
        data = bytes.fromhex("01" + control + body)
        return struct.pack(">BBH", 0x81, 0x0A, len(data) + 4) + data

    def values(self, body, control="00"):
        (request, points), = bacnet.questions([self.POINT])
        sent, answer = bacnet.frame(1, 1, request), self.frame(body, control)
        self.assertTrue(bacnet.only_reads(sent))
        self.assertEqual(sent[9:].hex(), "0c0c000000051955")
        return bacnet.values(answer, sent, points) if bacnet.belongs(answer, sent) else None

    def test_real_value(self):
        self.assertAlmostEqual(self.values(self.ANSWER)[0], 72.3, 5)
        self.assertAlmostEqual(self.values("000201" + "09" + self.ANSWER, "08")[0], 72.3, 5)  # through a router

    def test_other_forms(self):
        for value, expected in (("9101", 1), ("2164", 100), ("220100", 256), ("31ff", -1), ("11", 1), ("10", 0),
                                ("55084052133333333333", 72.3)):
            self.assertEqual(self.values("30010c0c0000000519553e" + value + "3f"), [expected], value)

    def test_errors_and_broken_answers(self):
        for body in ("50010c9101911f", "600109", "700104", "30010c0c0000000519553e003f"):
            self.assertRaises(NoValue, self.values, body)
        for body in ("30010c0c0000000619553e444290999a3f", "30010c0c0000000519553e4442903f", "30010c", self.ANSWER[:-2],
                     "38010c0c0000000519553e444290999a3f"):
            self.assertRaises(BadAnswer, self.values, body)
        self.assertIsNone(self.values(self.ANSWER.replace("3001", "3002", 1)))  # the answer to another question
        self.assertRaises(BadAnswer, bacnet.belongs, b"\x81\x0a", b"")


def table(protocol="Modbus TCP", port=1, points=None, **changes):
    points = points or [
        {"resource": BELT, "metric": "motor_current", "address": "input:0", "form": "uint16", "unit": "A", "scale": 0.1,
         "valid": [0, 60], "interval_s": 60},
        {"resource": BELT, "metric": "speed", "address": "input:1", "form": "uint16", "unit": "m/s", "scale": 0.01,
         "valid": [0, 5], "interval_s": 60}]
    return {"controller": CONTROLLER, "protocol": protocol, "address": f"127.0.0.1:{port}",
            "unit_id": 1, "points": points, **changes}


BACNET_POINTS = [{"resource": BELT, "metric": "motor_current", "address": "analog-input:1", "unit": "A", "scale": 1,
                  "valid": [0, 60], "interval_s": 60},
                 {"resource": BELT, "metric": "running", "address": "binary-value:1", "unit": "", "scale": 1,
                  "valid": [0, 1], "interval_s": 60}]


class OnlyReading(Case):
    """There is one way to a controller, and it lets nothing through that writes."""

    def test_writes_are_refused_and_recorded(self):
        modbus_frames = [modbus.frame(1, 1, bytes([function]) + b"\x00\x00\x00\x01") for function in range(256)
                         if function not in (1, 2, 3, 4)]
        write = bytes.fromhex("0f0c0000000519553e4442903f")
        bacnet_frames = [bacnet.frame(1, 1, write), bacnet.frame(1, 1, b"\x0f" + bacnet._object(BACNET_POINTS[0])),
                         b"\x81\x0a\x00\x11\x01\x04\x10" + bytes(10), b""]
        for found, frames in ((table(), modbus_frames), (table("BACnet/IP", points=BACNET_POINTS), bacnet_frames)):
            controller, recorded = Controller(found, lambda *point: 1), []
            reader = Reader(found, controller.answer, lambda *what: recorded.append(what))
            for frame in frames:
                self.assertEqual(self.problems(reader.exchange, frame)[0][0], "refused.only_reading")
            self.assertEqual(recorded, [(CONTROLLER, frame.hex()) for frame in frames])
            self.assertEqual((controller.asked, controller.writes), (0, 0))
            self.assertEqual(len(reader.read(found["points"])[0]), 2)

    def test_the_equipment_refuses_writes_itself(self):
        controller = Controller(table(), lambda *point: 15.2)
        answer = controller.answer(modbus.frame(1, 1, b"\x06\x00\x00\x00\x01"))
        self.assertEqual((answer[7:].hex(), controller.writes), ("8601", 1))
        controller = Controller(table("BACnet/IP", points=BACNET_POINTS), lambda *point: 15.2)
        controller.answer(bacnet.frame(1, 1, bytes.fromhex("0f0c0000000119553e444290999a3f")))
        self.assertEqual(controller.writes, 1)
        self.assertIsNone(controller.answer(b"\x81\x0a\x00"))


class Reading(Case):
    def read(self, found, value):
        controller = Controller(found, value)
        return Reader(found, controller.answer, None).read(found["points"])

    def test_both_protocols_give_the_same_form(self):
        for found in (table(), table("BACnet/IP", points=BACNET_POINTS)):
            values, answered = self.read(found, lambda resource, metric: 15.2 if metric == "motor_current" else 1)
            self.assertTrue(answered)
            first, second = (reading(point, raw, 0) for point, raw in values)
            self.assertAlmostEqual(first.pop("value"), 15.2, 5)
            self.assertEqual(first, {"resource": BELT, "metric": "motor_current", "at": 0, "unit": "A", "quality": "good"})
            self.assertEqual(second["value"], 1)

    def test_one_point_without_value_does_not_hide_the_others(self):
        values, answered = self.read(table(), lambda resource, metric: 2 if metric == "speed" else None)
        self.assertEqual(([(point["metric"], raw) for point, raw in values], answered), ([("speed", 200)], True))

    def test_no_answer(self):
        def send(frame):
            raise TimeoutError()
        self.assertEqual(Reader(table(), send, None).read(table()["points"]), ([], False))
        self.assertEqual(Reader(table(), lambda frame: b"\x00" * 12, None).read(table()["points"]), ([], False))


class Buffered(Case):
    """What reads the controllers, with one reading per minute and an ACO that can be out of reach."""

    def setUp(self):
        super().setUp()
        self.reachable, self.received, self.file = True, [], self.folder / "buffer.db"
        self.collector = self.start()

    def start(self):
        controller = Controller(table(points=table()["points"][:1]), lambda *point: 15.2)
        self.opened = []

        def buffer():
            if not self.opened:
                self.opened.append(Buffer(self.file))
                self.addCleanup(self.opened[0].close)
            return self.opened[0]
        return Collector([Reader(controller.table, controller.answer, None)], {CONTROLLER: {}}, self.take, buffer, 1, 0)

    def take(self, run, events):
        if self.reachable is True or self.reachable and len(self.received) < self.reachable:
            self.received += [event["at"] for event in events]
            return None
        if self.reachable is None:
            raise sqlite3.OperationalError("database is locked")
        return False

    def test_nothing_is_stored_while_connected(self):
        for at in range(0, 600, 60):
            self.collector.step(at)
        self.assertEqual(len(self.received), 10)
        self.assertFalse(self.file.exists())

    def test_delivered_once_with_the_original_times_after_a_restart(self):
        self.collector.step(0)
        for self.reachable, at in ((False, 60), (None, 120), (False, 180)):
            self.collector.step(at)
        self.opened[0].close()
        self.reachable, self.collector = True, self.start()
        self.collector.waits = True
        self.collector.step(240)
        self.collector.step(300)
        self.assertEqual(self.received, [f"1970-01-01T00:0{minute}:00Z" for minute in (0, 4, 1, 2, 3, 5)])
        self.assertEqual(self.opened[0].runs(), [])

    def test_oldest_are_dropped_after_72_hours(self):
        self.reachable = False
        for at in range(0, KEPT_S + 3600 + 1, 60):
            self.collector.step(at)
        kept = [row["at"] for row in self.opened[0].oldest(1, 10**6)]
        self.assertEqual((kept[0], kept[-1], len(kept)), (3600, KEPT_S + 3600, 72 * 60 + 1))

    def test_connection_lost_again_while_delivering(self):
        self.reachable = False
        for at in range(0, 1200, 60):
            self.collector.step(at)
        with mock.patch("aco.collection.point.TOGETHER", 5):
            self.reachable = 11  # the present reading and two parts
            self.collector.step(1200)
            self.assertEqual((len(self.received), self.collector.waits), (11, True))
            self.reachable = True
            self.collector.step(1260)
        self.assertEqual((len(self.received), len(set(self.received)), self.collector.waits), (22, 22, False))


class OverTheNetwork(Airport):
    """The real way: simulated equipment and reader are connected over the network of this computer."""

    def setUp(self):
        super().setUp()
        self.ports = free_port(), free_port()
        for side, port in enumerate(self.ports, 1):
            self.change_file(f"points/baggage-{side}", lambda content, port=port: content.update(address=f"127.0.0.1:{port}"))
        self.open()
        self.collection.load("Li")

    def test_equipment_and_collection(self):
        network = self.simulation.equipment("conveyor-week", "Li")
        self.addCleanup(network.close)
        now = int(time.time())
        point = self.collection.begin("Li", now)
        self.addCleanup(lambda: [reader.send.close() for reader in point.readers])
        self.assertEqual(point.step(now), 124)  # 122 points of this scenario, and the answer time of both controllers
        found = self.signals.evidence(point.run, BELT, now - 60, now)
        self.assertEqual([item["metric"] for item in found["metrics"]],
                         ["load", "speed", "motor_current", "vibration", "temperature", "belt_tension",
                          "barrier_misses", "barrier_covered", "fault_code", "waiting_bags"])
        self.assertEqual(sum(server.controller.writes for server in network.servers), 0)
        self.assertEqual(self.problems(self.simulation.equipment, "conveyor-week", "Li")[0][0], "refused.port_used")

    def test_one_controller_does_not_answer(self):
        with mock.patch("aco.collection.network.WAIT", 0.3), self.refusing(self.ports[0]):
            now = int(time.time())
            point = self.collection.begin("Li", now)
            self.addCleanup(lambda: [reader.send.close() for reader in point.readers])
            began = time.monotonic()
            self.assertEqual(point.step(now), 0)
            self.assertLess(time.monotonic() - began, 3)

    def refusing(self, port):
        """Accepts connections and never answers."""
        server = socket.create_server(("127.0.0.1", port))
        self.addCleanup(server.close)
        return server

    def test_late_answer_to_an_earlier_question(self):
        found, server = table(port=self.ports[0]), self.refusing(self.ports[0])
        controller = Controller(found, lambda *point: 15.2)

        def answer():
            with server.accept()[0] as connection:
                frame = connection.recv(100)
                late = controller.answer(modbus.frame(999, 1, frame[7:]))
                data = late + controller.answer(frame)
                for place in range(0, len(data), 5):  # in small parts
                    connection.sendall(data[place:place + 5])
                connection.recv(1)
        thread = threading.Thread(target=answer)
        thread.start()
        network = Network(found, modbus)
        reader = Reader(found, network, None)
        self.assertEqual([raw for _, raw in reader.read(found["points"])[0]], [152, 1520])
        network.close()
        thread.join()

    def test_bacnet(self):
        found = table("BACnet/IP", free_port(socket.SOCK_DGRAM), BACNET_POINTS)
        controller = Controller(found, lambda resource, metric: 15.5 if metric == "motor_current" else 1)
        from aco.simulation.equipment import Network as Equipment
        equipment = Equipment([(controller, self.collection.address(found))])
        self.addCleanup(equipment.close)
        network = Network(found, bacnet)
        self.addCleanup(network.close)
        self.assertEqual([raw for _, raw in Reader(found, network, None).read(found["points"])[0]], [15.5, 1])

    def test_equipment_goes_on_without_aco(self):
        """Two programs. The one that collects is killed; the equipment does not notice."""
        place = ("--db", str(self.database), "--catalogue", str(self.catalogue), "--by", "Li")
        environment = {**os.environ, "PYTHONUNBUFFERED": "1"}
        self.close_all()

        def start(*arguments):
            process = subprocess.Popen([sys.executable, "-B", "-m", "aco", *arguments, *place], cwd=ROOT, text=True,
                                       encoding="utf-8", stdout=subprocess.PIPE, env=environment)
            self.addCleanup(process.wait)
            self.addCleanup(process.kill)
            self.addCleanup(process.stdout.close)
            return process

        equipment = start("equipment", "--minutes", "5")
        while "Ctrl+C" not in equipment.stdout.readline():
            self.assertIsNone(equipment.poll())
        collect = start("collect")
        self.assertIn("run 1", collect.stdout.readline())
        self.wait_for_readings(1)
        collect.kill()
        collect.wait()
        found = table(port=self.ports[0], points=json.loads(
            (self.catalogue / "points/baggage-1.json").read_text(encoding="utf-8"))["points"])
        network = Network(found, modbus)
        self.addCleanup(network.close)
        speeds = [raw for point, raw in Reader(found, network, None).read(found["points"])[0] if point["metric"] == "speed"]
        self.assertEqual(len(speeds), 4)
        self.assertTrue(all(speed > 190 for speed in speeds))
        self.assertIsNone(equipment.poll())
        start("collect")
        self.wait_for_readings(2)

    def wait_for_readings(self, run):
        end = time.monotonic() + 20
        while time.monotonic() < end:
            with sqlite3.connect(self.database) as db:
                count = db.execute("SELECT count(*) FROM signals_reading WHERE run = ?", (run,)).fetchone()[0]
            db.close()
            if count >= 62:
                return
            time.sleep(0.2)
        self.fail("no readings")

    def test_commands(self):
        self.assertIn("write attempts refused: 0", self.run_aco("equipment", "--minutes", "0", "--by", "Li")[1])
        self.assertIn("0 readings in run 1", self.run_aco("collect", "--minutes", "0", "--by", "Li")[1])  # nothing answers
        self.assertEqual(json.loads(self.run_aco("collect", "--minutes", "0", "--json", "--by", "Li")[1])["readings"], 0)
        self.collection.store.replace([], "Li", "")
        for command in ("collect", "equipment"):
            self.assertIn("load-points", self.run_aco(command, "--minutes", "0", "--by", "Li")[2])
        self.assertEqual(self.run_aco("collect", "--by", "Chen")[0], 1)

    def test_refused_request_is_shown(self):
        point = self.collection.point(1, 0, self.collection.tables())
        self.addCleanup(lambda: [reader.send.close() for reader in point.readers])
        with self.assertRaises(Refused):
            next(reader for reader in point.readers if reader.table["controller"] == CONTROLLER).exchange(
                modbus.frame(1, 1, b"\x06\x00\x00\x00\x01"))
        self.assertIn(f"request to {CONTROLLER} refused", self.run_aco("points")[1])
