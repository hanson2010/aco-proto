"""Writes the sample airport to catalogue/airport, its owning systems to catalogue/systems.json, its plans to catalogue/plans.json and a second source to catalogue/second-source.

The airport is fictional. The output is always the same, so run this again after a change here:
    python tools/make_sample.py
"""
import json
import shutil
from collections import defaultdict
from fnmatch import fnmatchcase
from pathlib import Path

CATALOGUE = Path(__file__).resolve().parents[1] / "catalogue"
IT_TEAM = {"en": "IT operations", "zh-CN": "信息运维组"}
BAGGAGE_TEAM = {"en": "Baggage maintenance", "zh-CN": "行李系统维护组"}
BUILDING_TEAM = {"en": "Building services", "zh-CN": "楼宇设备组"}
POWER_TEAM = {"en": "Power supply", "zh-CN": "供电保障组"}
AIRFIELD_TEAM = {"en": "Airfield maintenance", "zh-CN": "飞行区维护组"}
SECURITY_TEAM = {"en": "Airport security", "zh-CN": "机场安保组"}

# The systems that own the devices, in the order of the pages, each with the resources that belong to it. The first pattern that fits counts.
SYSTEMS = {
    "flight-information": ("Flight information", "航班信息系统", (
        "it:*:fids-*", "it:gateway:flight-info", "it:vm:*fids-*", "it:vm:gw-flight-info-*", "it:display:east-*", "it:display:west-*", "it:display:halls-*")),
    "airport-operations": ("Airport operations data", "机场运行数据系统", (
        "it:database:airport", "it:message-service:airport", "it:application:gate-planning", "it:vm:db-airport-*", "it:vm:msg-airport-*",
        "it:vm:app-gate-planning-*")),
    "operations-center": ("Operations center", "运控中心系统", ("it:overview:apoc", "it:vm:view-apoc-*", "it:display:apoc-*")),
    "public-address": ("Public address", "广播系统", ("it:application:announcements", "it:vm:app-announcements-*")),
    "network": ("Network", "网络系统", ("it:switch:*", "it:firewall:*", "it:network-link:*")),
    "passenger-wifi": ("Passenger Wi-Fi", "旅客无线网络系统", ("it:access-point:*", "it:*:wifi*", "it:vm:*-wifi-*")),
    "server-platform": ("Servers and storage", "服务器与存储平台", ("it:rack:*", "it:host:*", "it:storage:*", "it:application:test", "it:vm:app-test-*")),
    "maintenance-management": ("Maintenance management", "维修管理系统", ("it:*:maintenance", "it:vm:*-maintenance-*")),
    "video-surveillance": ("Video surveillance", "安防监控系统", (
        "it:video-recorder:security", "it:camera:departures-hall", "it:camera:arrivals-hall", "it:camera:baggage-reclaim", "it:camera:east-pier",
        "it:camera:west-pier")),
    "perimeter-alarm": ("Perimeter alarm", "围界报警系统", ("mec:fence-*", "it:camera:fence-*")),
    "security-screening": ("Security screening", "安检弱电系统", ("it:camera:screening-*", "it:video-recorder:screening")),
    "panoramic-surveillance": ("Panoramic surveillance", "全景监控系统", ("it:camera:panorama-*",)),
    "access-control": ("Access control", "门禁系统", ("it:application:access-control", "it:vm:app-access-control-*", "mec:door*")),
    "fire-alarm": ("Fire alarm", "火灾报警系统", ("mec:fire-panel:*", "mec:controller:fire-alarm")),
    "baggage-handling": ("Baggage handling", "行李处理系统", (
        "it:*:baggage*", "it:vm:*-baggage-*", "mec:controller:baggage-*", "mec:conveyor*", "mec:sort*", "mec:bag*")),
    "boarding-bridges": ("Boarding bridges", "登机桥系统", ("mec:boarding-bridge:*", "mec:controller:boarding-bridges")),
    "escalators-lifts": ("Escalators and lifts", "扶梯与电梯系统", ("mec:escalator:*", "mec:lift:*", "mec:controller:escalators")),
    "building-control": ("Building control", "楼宇自控系统", (
        "it:application:building-control", "it:vm:app-building-control-*", "mec:lighting-controller:*", "mec:climate-sensor:*")),
    "heating-cooling": ("Heating and cooling", "暖通空调系统", (
        "mec:controller:cooling", "mec:chiller:*", "mec:pump:*", "mec:cooling-tower:*", "mec:air-handler:*")),
    "airfield-lighting": ("Airfield lighting", "助航灯光系统", ("mec:light-*", "mec:controller:airfield-lighting")),
    "power-supply": ("Power supply", "供配电系统", (
        "mec:power-supply:*", "mec:transformer:*", "mec:circuit:*", "mec:ups:*", "mec:generator:*", "mec:controller:power")),
}

files = defaultdict(lambda: {"resources": [], "relations": []})


def text(en, zh):
    return {"en": en, "zh-CN": zh}


def owner(identifier):
    """The system of an IT component or MEC equipment. Each new one needs a pattern above."""
    return next(key for key, (_, _, patterns) in SYSTEMS.items() if any(fnmatchcase(identifier, one) for one in patterns))


def add(file, identifier, name, criticality, location=None, team=None, status="in_service", tags=(), **fields):
    item = {"id": identifier, "name": name, "criticality": criticality}
    if location:
        item["location"] = location
    if team:
        item.update(team=team, system=owner(identifier), status=status)
    if tags:
        item["tags"] = list(tags)
    if fields:
        item["fields"] = fields
    files[file]["resources"].append(item)
    return identifier


def link(file, source, kind, *targets, **trust):
    for target in targets:
        files[file]["relations"].append({"source": source, "type": kind, "target": target, **trust})


# --- locations and airport services ---------------------------------------------------------

def locations():
    f = "locations"
    terminal = add(f, "apt:terminal:t3", text("Terminal T3", "T3 航站楼"), "P0")
    for name, en, zh, limit in (("departures-hall", "Departures hall", "出发大厅", 3000),
                                ("arrivals-hall", "Arrivals hall", "到达大厅", 2000),
                                ("baggage-reclaim", "Baggage reclaim hall", "行李提取厅", 1500),
                                ("east-pier", "East pier", "东指廊", 1800),
                                ("west-pier", "West pier", "西指廊", 1800)):
        add(f, f"apt:area:{name}", text(en, zh), "P1", terminal, occupancy_limit=limit)
    add(f, "apt:area:baggage-hall", text("Baggage hall", "行李分拣大厅"), "P0", terminal)
    for side, letter, zh in (("east", "e", "东"), ("west", "w", "西")):
        for number in range(1, 7):
            add(f, f"apt:gate:{letter}{number:02}", text(f"Gate {letter.upper()}{number:02}",
                f"{letter.upper()}{number:02} 登机口"), "P1", f"apt:area:{side}-pier",
                stand=f"{'1' if side == 'east' else '2'}{number:02}")
    for name, en, zh, place in (("server-room-a", "Server room A", "A 机房", terminal),
                                ("server-room-b", "Server room B", "B 机房", terminal),
                                ("network-room-east", "East pier network room", "东指廊弱电间", "apt:area:east-pier"),
                                ("network-room-west", "West pier network room", "西指廊弱电间", "apt:area:west-pier"),
                                ("network-room-hall", "Terminal network room", "大厅弱电间", terminal),
                                ("energy-center", "Energy center", "能源中心", None),
                                ("substation", "Substation", "变电站", None),
                                ("lighting-station", "Airfield lighting station", "助航灯光站", None)):
        add(f, f"apt:room:{name}", text(en, zh), "P0", place)
    add(f, "apt:room:apoc", text("Airport Operations Center", "机场运控中心"), "P0", terminal)
    add(f, "apt:area:perimeter", text("Airport perimeter", "机场围界"), "P0")
    add(f, "apt:runway:09-27", text("Runway 09/27", "09/27 跑道"), "P0", length_m=3600)
    add(f, "apt:taxiway:a", text("Taxiway A", "A 滑行道"), "P1")

    f = "services"
    for name, en, zh, criticality in (
            ("flight-displays-east", "Flight displays, east pier", "东指廊航班显示", "P0"),
            ("flight-displays-west", "Flight displays, west pier", "西指廊航班显示", "P0"),
            ("flight-displays-halls", "Flight displays, halls", "大厅航班显示", "P0"),
            ("airport-website", "Flight information on the website", "网站航班信息", "P2"),
            ("announcements", "Passenger announcements", "旅客广播", "P1"),
            ("gate-planning", "Gate planning", "机位分配", "P1"),
            ("passenger-wifi", "Passenger wireless network", "旅客无线网络", "P3"),
            ("baggage-sorting", "Baggage sorting", "行李分拣", "P0"),
            ("baggage-delivery", "Baggage delivery to arriving passengers", "到达行李提取", "P1"),
            ("boarding-east", "Boarding, east pier", "东指廊登机", "P0"),
            ("boarding-west", "Boarding, west pier", "西指廊登机", "P0"),
            ("comfort-east", "Temperature and air, east pier", "东指廊温度与空气", "P2"),
            ("comfort-west", "Temperature and air, west pier", "西指廊温度与空气", "P2"),
            ("comfort-halls", "Temperature and air, halls", "大厅温度与空气", "P2"),
            ("passenger-movement", "Moving between floors", "楼层间通行", "P2"),
            ("runway-operation", "Runway operation at night and in fog", "夜间及低能见度跑道运行", "P0"),
            ("perimeter-protection", "Perimeter protection", "围界防护", "P0"),
            ("staff-access", "Staff access to restricted areas", "员工进出控制区", "P1"),
            ("lighting-east", "Lighting, east pier", "东指廊照明", "P2"),
            ("lighting-west", "Lighting, west pier", "西指廊照明", "P2"),
            ("lighting-halls", "Lighting, halls", "大厅照明", "P1"),
            ("airport-coordination", "Coordination of airport operations", "机场运行协调", "P0")):
        add(f, f"apt:service:{name}", text(en, zh), criticality)


# --- power ----------------------------------------------------------------------------------

def power():
    f, place = "power", "apt:room:substation"
    for number, zh in ((1, "一"), (2, "二")):
        supply = add(f, f"mec:power-supply:supply-{number}", text(f"Incoming supply {number}", f"{zh}路市电进线"),
                     "P0", place, POWER_TEAM, rated_kw=8000)
        for side in ("a", "b"):
            transformer = add(f, f"mec:transformer:tr-{number}{side}", text(
                f"Transformer {number}{side.upper()}", f"{number}{side.upper()} 变压器"), "P0", place, POWER_TEAM,
                rated_kva=2500)
            link(f, supply, "POWERS", transformer)
    for name, en, zh, transformer, criticality, amps in (
            ("it-a", "Server room A", "A 机房", "1a", "P0", 400),
            ("it-b", "Server room B", "B 机房", "2a", "P0", 400),
            ("baggage-1", "Baggage hall 1", "行李大厅一段", "1a", "P0", 630),
            ("baggage-2", "Baggage hall 2", "行李大厅二段", "2a", "P0", 630),
            ("reclaim", "Baggage reclaim", "行李提取厅", "2a", "P1", 250),
            ("chillers-1", "Chillers 1 and 2", "1、2 号冷机", "1b", "P1", 2500),
            ("chillers-2", "Chillers 3 and 4", "3、4 号冷机", "2b", "P1", 2500),
            ("air-east", "Air handling east pier", "东指廊空调", "1b", "P2", 400),
            ("air-west", "Air handling west pier", "西指廊空调", "2b", "P2", 400),
            ("pier-east", "East pier", "东指廊", "1b", "P1", 630),
            ("pier-west", "West pier", "西指廊", "2b", "P1", 630),
            ("transport", "Escalators and lifts", "扶梯与电梯", "2b", "P1", 400),
            ("airfield", "Airfield lighting station", "助航灯光站", "2a", "P0", 250),
            ("security", "Perimeter and access control", "围界与门禁", "2b", "P1", 100)):
        circuit = add(f, f"mec:circuit:{name}", text(f"Power circuit {en}", f"{zh}供电回路"), criticality, place,
                      POWER_TEAM, rated_a=amps, **({} if name.startswith("air-") else {"measures_load": True}))
        link(f, f"mec:transformer:tr-{transformer}", "POWERS", circuit)
    for name, en, zh, circuit, place, minutes in (
            ("it-a", "server room A", "A 机房", "it-a", "apt:room:server-room-a", 30),
            ("it-b", "server room B", "B 机房", "it-b", "apt:room:server-room-b", 30),
            ("airfield", "airfield lighting", "助航灯光", "airfield", "apt:room:lighting-station", 30)):
        ups = add(f, f"mec:ups:{name}", text(f"UPS {en}", f"{zh}不间断电源"), "P0", place, POWER_TEAM,
                  rated_kw=200, reserve_min=minutes)
        link(f, f"mec:circuit:{circuit}", "POWERS", ups)
    for number in (1, 2):
        add(f, f"mec:generator:gen-{number}", text(f"Emergency generator {number}", f"{number} 号应急发电机"), "P0",
            "apt:room:energy-center", POWER_TEAM, "standby", rated_kw=1600)


# --- IT -------------------------------------------------------------------------------------

def server_rooms():
    f = "servers"
    for side in ("a", "b"):
        room = f"apt:room:server-room-{side}"
        for number in range(1, 7):
            rack = add(f, f"it:rack:{side}{number:02}", text(f"Rack {side.upper()}{number:02}",
                       f"{side.upper()}{number:02} 机柜"), "P1", room, IT_TEAM, height_units=42)
            link(f, f"mec:ups:it-{side}", "POWERS", rack)
        for number in range(1, 9):
            host = add(f, f"it:host:{side}-{number:02}", f"host-{side}-{number:02}", "P1", room, IT_TEAM,
                       model="Sample Server 2", cpu_cores=64, memory_gb=512,
                       **({"management_controller": True} if number == 3 else {}))
            link(f, host, "RUNS_ON", f"it:rack:{side}{(number + 1) // 2:02}")
        storage = add(f, f"it:storage:{side}", text(f"Storage {side.upper()}", f"{side.upper()} 存储"), "P0", room,
                      IT_TEAM, model="Sample Storage 1", capacity_tb=200)
        link(f, storage, "RUNS_ON", f"it:rack:{side}05")


def network():
    f = "network"
    for side in ("a", "b"):
        room = f"apt:room:server-room-{side}"
        core = add(f, f"it:switch:core-{side}", text(f"Core switch {side.upper()}", f"{side.upper()} 核心交换机"),
                   "P0", room, IT_TEAM, model="Sample Core 1", ports=96, role="core",
                   **({"connects_aco": True} if side == "b" else {}))
        firewall = add(f, f"it:firewall:{side}", text(f"Firewall {side.upper()}", f"{side.upper()} 防火墙"), "P0",
                       room, IT_TEAM, "in_service" if side == "a" else "standby", model="Sample Firewall 1")
        link(f, core, "RUNS_ON", f"it:rack:{side}06")
        link(f, firewall, "RUNS_ON", f"it:rack:{side}06")
    for area, en, zh, room, power in (("east", "east pier", "东指廊", "network-room-east", "pier-east"),
                                      ("west", "west pier", "西指廊", "network-room-west", "pier-west"),
                                      ("halls", "halls", "大厅", "network-room-hall", "it-a")):
        place = f"apt:room:{room}"
        main = add(f, f"it:network-link:{area}-main", text(f"Main link {en}", f"{zh}主用链路"), "P1", place,
                   IT_TEAM, capacity_gbps=10)
        standby = add(f, f"it:network-link:{area}-standby", text(f"Standby link {en}", f"{zh}备用链路"), "P1",
                      place, IT_TEAM, "standby", capacity_gbps=10)
        link(f, main, "DEPENDS_ON", "it:switch:core-a")
        link(f, standby, "DEPENDS_ON", "it:switch:core-b")
        distribution = add(f, f"it:switch:dist-{area}", text(f"Distribution switch {en}", f"{zh}汇聚交换机"), "P1",
                           place, IT_TEAM, model="Sample Switch 4", ports=48, role="distribution")
        link(f, distribution, "DEPENDS_ON", main)
        link(f, standby, "STANDBY_FOR", distribution)  # it connects the access switches directly to core switch B
        link(f, f"mec:circuit:{power}", "POWERS", distribution)
        for number in range(1, 5):
            access = add(f, f"it:switch:access-{area}-{number}", text(
                f"Access switch {en} {number}", f"{zh} {number} 号接入交换机"), "P2", place, IT_TEAM,
                model="Sample Switch 2", ports=48, role="access")
            link(f, access, "DEPENDS_ON", distribution)
        for number in range(1, 9):
            point = add(f, f"it:access-point:{area}-{number:02}", text(
                f"Access point {en} {number}", f"{zh} {number} 号无线接入点"), "P3",
                f"apt:area:{area}-pier" if area != "halls" else "apt:area:departures-hall", IT_TEAM,
                model="Sample Wireless 6")
            link(f, point, "DEPENDS_ON", f"it:switch:access-{area}-{(number - 1) % 4 + 1}")
            link(f, point, "SERVES", "apt:service:passenger-wifi")


def displays():
    """The east pier has 12 displays and 8 access points: 20 devices behind one switch (scenario IT-4)."""
    f = "displays"
    for area, letter, en, zh, count in (("east", "e", "east pier", "东指廊", 12),
                                        ("west", "w", "west pier", "西指廊", 12),
                                        ("halls", None, "halls", "大厅", 16)):
        for number in range(1, count + 1):
            if letter:
                place = f"apt:gate:{letter}{(number + 1) // 2:02}"
            else:
                place = "apt:area:departures-hall" if number <= 8 else "apt:area:arrivals-hall"
            display = add(f, f"it:display:{area}-{number:02}", text(
                f"Flight display {en} {number}", f"{zh} {number} 号航显屏"), "P2", place, IT_TEAM, size_inch=55)
            link(f, display, "DEPENDS_ON", f"it:switch:access-{area}-{(number - 1) % 4 + 1}",
                 "it:application:fids-display")
            link(f, display, "SERVES", f"apt:service:flight-displays-{area}")


def applications():
    f = "applications"
    hosts = [f"it:host:{side}-{number:02}" for number in range(1, 9) for side in ("a", "b")]
    machines = 0

    def machine(name, criticality):
        nonlocal machines
        host = hosts[machines % len(hosts)]
        machines += 1
        vm = add(f, f"it:vm:{name}", f"vm-{name}", criticality, f"apt:room:server-room-{host.split(':')[2][0]}",
                 IT_TEAM, cpu_cores=8, memory_gb=32)
        link(f, vm, "RUNS_ON", host)
        return vm

    def software(kind, name, title, criticality, needs=(), serves=(), tags=(), copies=1, **fields):
        identifier = f"it:{kind}:{name}"
        short = {"database": "db-", "message-service": "msg-", "gateway": "gw-", "overview": "view-"}.get(kind, "app-")
        vms = [machine(f"{short}{name}-{number}", criticality) for number in range(1, copies + 1)]
        place = next(item["location"] for item in files[f]["resources"] if item["id"] == vms[0])
        add(f, identifier, title, criticality, place, IT_TEAM, tags=tags, **fields)
        link(f, identifier, "RUNS_ON", *vms)
        link(f, identifier, "DEPENDS_ON", *needs)
        link(f, identifier, "SERVES", *(f"apt:service:{service}" for service in serves))

    fids = ("flight-information",)
    software("database", "airport", text("Airport operations database", "机场运行数据库"), "P0",
             ["it:storage:a", "it:switch:core-a"], max_connections=300)
    software("database", "fids-01", text("Flight information database", "航班信息数据库"), "P0",
             ["it:storage:a", "it:switch:core-a"], tags=fids, max_connections=200)
    software("database", "baggage", text("Baggage database", "行李数据库"), "P1",
             ["it:storage:b", "it:switch:core-b"], max_connections=150)
    software("database", "maintenance", text("Maintenance database", "维修数据库"), "P2",
             ["it:storage:b", "it:switch:core-b"], max_connections=100)
    software("message-service", "airport", text("Airport message service", "机场消息服务"), "P0",
             ["it:database:airport", "it:switch:core-a"], tags=fids, copies=2, max_data_age_s=30)
    software("application", "fids-core", text("Flight information core", "航班信息核心服务"), "P0",
             ["it:database:fids-01", "it:message-service:airport"], tags=fids, copies=2, response_limit_ms=500)
    software("application", "fids-search", text("Flight search", "航班查询服务"), "P1", ["it:database:fids-01"],
             tags=fids, copies=2, response_limit_ms=800)
    software("application", "fids-layout", text("Display layout service", "显示版式服务"), "P1",
             ["it:database:fids-01"], tags=fids, copies=2, response_limit_ms=800)
    software("gateway", "flight-info", text("Flight information gateway", "航班信息网关"), "P0",
             ["it:application:fids-core", "it:application:fids-search", "it:application:fids-layout",
              "it:firewall:a"], ["airport-website"], fids, 2, response_limit_ms=1000)
    software("application", "fids-display", text("Display control", "航显控制服务"), "P0",
             ["it:gateway:flight-info"], tags=fids, copies=2, response_limit_ms=1000)
    software("application", "announcements", text("Announcement service", "广播服务"), "P1",
             ["it:gateway:flight-info"], ["announcements"], response_limit_ms=800)
    software("application", "gate-planning", text("Gate planning", "机位分配系统"), "P1",
             ["it:database:airport", "it:message-service:airport"], ["gate-planning"])
    software("application", "baggage-tracking", text("Baggage tracking", "行李跟踪系统"), "P1",
             ["it:database:baggage", "it:message-service:airport"], ["baggage-delivery"])
    software("application", "baggage-control", text("Baggage control system", "行李控制系统"), "P0",
             ["it:database:baggage", "it:switch:core-b"], ["baggage-sorting"])
    software("application", "building-control", text("Building control system", "楼宇控制系统"), "P1",
             ["it:switch:core-b"])
    software("application", "maintenance", text("Maintenance management", "维修管理系统"), "P2",
             ["it:database:maintenance"])
    software("application", "test", text("Test server", "测试服务器"), "P3")
    software("application", "access-control", text("Access control system", "门禁系统"), "P1", ["it:switch:core-b"],
             response_limit_ms=1500)
    software("overview", "apoc", text("Operations overview", "运行态势平台"), "P0",
             ["it:database:airport"], ["airport-coordination"], max_data_age_s=60)
    software("application", "wifi-login", text("Wi-Fi login", "无线网络登录服务"), "P3", ["it:switch:core-b"],
             response_limit_ms=1500)
    software("gateway", "wifi", text("Wi-Fi gateway", "无线网络网关"), "P3", ["it:application:wifi-login"],
             ["passenger-wifi"], response_limit_ms=2000)


# --- equipment ------------------------------------------------------------------------------

def baggage():
    """Lines A (001-004) and B (009-012) run, line S (005-008) is the standby of both."""
    f, hall = "baggage", "apt:area:baggage-hall"
    for number, circuit in ((1, "baggage-1"), (2, "baggage-2")):
        controller = add(f, f"mec:controller:baggage-{number}", text(
            f"Baggage controller {number}", f"行李控制器 {number}"), "P0", hall, BAGGAGE_TEAM,
                         protocol="Modbus TCP" if number == 1 else "OPC UA")
        sorter = add(f, f"mec:sorter:st-{number}", text(f"Sorter {number}", f"{number} 号分拣机"), "P0", hall,
                     BAGGAGE_TEAM, model="Sample Sorter 1", bags_per_hour=3600)
        link(f, controller, "DEPENDS_ON", "it:application:baggage-control")
        link(f, controller, "CONTROLS", sorter)
        link(f, f"mec:circuit:{circuit}", "POWERS", controller, sorter)
        link(f, sorter, "SERVES", "apt:service:baggage-sorting")
        for offset in range(1, 5):
            exit_number = (number - 1) * 4 + offset
            leave = add(f, f"mec:sorting-exit:{exit_number:02}", text(
                f"Sorting exit {exit_number}", f"{exit_number} 号分拣口"), "P1", hall, BAGGAGE_TEAM)
            link(f, leave, "DEPENDS_ON", sorter)
    for line in "ABS":
        add(f, f"mec:conveyor-line:{line.lower()}", text(f"Conveyor line {line}", f"{line} 输送线"),
            "P2" if line == "S" else "P1", hall, BAGGAGE_TEAM, "standby" if line == "S" else "in_service")
    link(f, "mec:conveyor-line:s", "STANDBY_FOR", "mec:conveyor-line:a", "mec:conveyor-line:b")
    for number in range(1, 13):
        line = "A" if number <= 4 else "S" if number <= 8 else "B"
        side = 1 if line == "A" else 2
        conveyor = add(f, f"mec:conveyor:cv-t3-{number:03}", text(
            f"Conveyor CV-T3-{number:03}", f"CV-T3-{number:03} 输送机"), "P2" if line == "S" else "P1", hall,
            BAGGAGE_TEAM, "standby" if line == "S" else "in_service", [f"line-{line.lower()}"],
            model="Sample Conveyor 8", length_m=24, rated_speed_mps=2.0, rated_current_a=14.5)
        link(f, f"mec:circuit:baggage-{side}", "POWERS", conveyor)
        link(f, f"mec:controller:baggage-{side}", "CONTROLS", conveyor)
        if number % 4:
            link(f, conveyor, "DEPENDS_ON", f"mec:conveyor:cv-t3-{number + 1:03}")
        else:
            link(f, conveyor, "DEPENDS_ON", f"mec:sorter:st-{side}")
        link(f, conveyor, "FEEDS", f"mec:conveyor:cv-t3-{number + 1:03}" if number % 4 else f"mec:sorter:st-{side}")
        link(f, conveyor, "PART_OF", f"mec:conveyor-line:{line.lower()}")
        if line != "S" and number % 4 == 0:
            link(f, conveyor, "SERVES", "apt:service:baggage-sorting")
    for number in range(1, 5):
        reader = add(f, f"mec:bag-reader:{number:02}", text(f"Baggage tag reader {number}", f"{number} 号行李标签读取器"),
                     "P1", hall, BAGGAGE_TEAM)
        link(f, f"mec:sorter:st-{(number + 1) // 2}", "DEPENDS_ON", reader)
    for number in range(1, 7):
        belt = add(f, f"mec:baggage-belt:{number:02}", text(f"Reclaim belt {number}", f"{number} 号行李转盘"), "P1",
                   "apt:area:baggage-reclaim", BAGGAGE_TEAM, model="Sample Carousel 3")
        link(f, "mec:circuit:reclaim", "POWERS", belt)
        link(f, belt, "SERVES", "apt:service:baggage-delivery")


def points():
    """What can be read from the controllers, one table for each."""
    found = {}
    for side, numbers in ((1, range(1, 5)), (2, range(5, 13))):
        rows = []
        for place, number in enumerate(numbers):
            for offset, (metric, form, unit, scale, valid, interval) in enumerate((
                    ("load", "uint16", "bags/min", 0.1, [0, 200], 60), ("speed", "uint16", "m/s", 0.01, [0, 5], 60),
                    ("motor_current", "uint16", "A", 0.1, [0, 60], 60),
                    ("vibration", "uint16", "mm/s", 0.01, [0, 50], 300),
                    ("temperature", "int16", "°C", 0.1, [-40, 150], 300),
                    ("belt_tension", "uint16", "kN", 0.001, [0, 20], 300),
                    ("barrier_misses", "uint16", "‰", 0.1, [0, 1000], 300),
                    ("barrier_covered", "uint16", "s", 0.1, [0, 3600], 300),
                    ("fault_code", "uint16", "count", 1, [0, 65535], 300),
                    ("waiting_bags", "uint16", "count", 0.1, [0, 500], 60))):
                rows.append({"resource": f"mec:conveyor:cv-t3-{number:03}", "metric": metric,
                             "address": f"input:{place * 10 + offset}", "form": form, "unit": unit, "scale": scale,
                             "valid": valid, "interval_s": interval})
        rows.append({"resource": f"mec:sorter:st-{side}", "metric": "sorting_success", "address": "input:200",
                     "form": "uint16", "unit": "%", "scale": 0.01, "valid": [0, 100], "interval_s": 60})
        found[f"baggage-{side}"] = {
            "controller": f"mec:controller:baggage-{side}",
            "protocol": "Modbus TCP", "address": f"127.0.0.1:{15020 + side}", "points": rows}
    for point in found["baggage-2"]["points"]:  # the newer controller names its values and states them in their units
        del point["form"], point["scale"]
        point["address"] = f"ns=2;s={point['resource'].split(':')[2]}.{point['metric']}"
    rows = found["baggage-2"].pop("points")
    found["baggage-2"] |= {"protocol": "OPC UA", "access": "aco-reader:simulated", "points": rows}
    found["escalators"] = {
        "controller": "mec:controller:escalators",
        "protocol": "BACnet/IP", "address": "127.0.0.1:15023", "points": [
            {"resource": f"mec:escalator:es-{number:02}", "metric": metric, "address": f"analog-input:{number * 10 + place}",
             "unit": unit, "valid": valid, "interval_s": interval}
            for number in range(1, 9) for place, (metric, unit, valid, interval) in enumerate((
                ("step_speed", "m/s", [0, 2], 60), ("handrail_speed", "%", [0, 200], 60), ("chain_vibration", "mm/s", [0, 50], 300)))]}
    circuits = ("approach-09", "approach-27", "runway-edge", "runway-center", "taxiway-a")
    gates = [f"{letter}{number:02}" for letter in "ew" for number in range(1, 7)]
    areas = ("halls", "east", "west", "baggage", "server-room-a", "server-room-b")
    for name, controller, protocol, port, place_of, rows in (
            ("power", "power", "Modbus TCP", 15024, "input:{}", [
                *((f"mec:power-supply:supply-{number}", "voltage_dips", "count", 1, [0, 1000], 15) for number in (1, 2)),
                *((f"mec:circuit:{name}", "load_share", "%", 0.1, [0, 300], 300) for name in (
                    "chillers-1", "chillers-2", "it-a", "it-b", "baggage-1", "baggage-2", "reclaim", "pier-east", "pier-west",
                    "transport", "airfield", "security"))]),
            ("chillers", "cooling", "BACnet/IP", 15025, "analog-input:{}", [
                *((f"mec:chiller:ch-{number}", "stopped", "count", 1, [0, 1], 60) for number in (1, 2, 3)),
                ("mec:controller:cooling", "water_setting", "°C", 1, [0, 30], 300),
                ("mec:controller:cooling", "outside_temperature", "°C", 1, [-40, 60], 300),
                *((f"mec:chiller:ch-{number}", *metric, 1, valid, 300) for number in (1, 2, 3) for *metric, valid in (
                    ("electric_power", "kW", [0, 2000]), ("cooling_power", "kW", [0, 6000]),
                    ("water_temperature", "°C", [0, 40]))),
                *((f"mec:air-handler:{area}-{number}", *metric, 1, valid, 300) for area in ("east", "west", "halls")
                  for number in range(1, 5) for *metric, valid in (
                      ("fan_power", "kW", [0, 100]), ("temperature", "°C", [-40, 80]), ("humidity", "%", [0, 100]),
                      ("co2", "ppm", [0, 10000]))[:4 if number == 1 else 1]),
                ("mec:chiller:ch-4", "stopped", "count", 1, [0, 1], 60),
                *(("mec:chiller:ch-4", *metric, 1, valid, 300) for *metric, valid in (
                    ("electric_power", "kW", [0, 2000]), ("cooling_power", "kW", [0, 6000]),
                    ("water_temperature", "°C", [0, 40])))]),
            ("airfield-lighting", "airfield-lighting", "Modbus TCP", 15026, "input:{}", [
                (f"mec:light-circuit:{circuit}", *metric) for circuit in circuits for metric in (
                    ("insulation", "MΩ", 0.01, [0, 600], 300), ("lamps_working", "%", 0.1, [0, 100], 300),
                    ("circuit_current", "A", 0.01, [0, 20], 60))]),
            ("boarding-bridges", "boarding-bridges", "Modbus TCP", 15027, "input:{}", [
                (f"mec:boarding-bridge:{gate}", "interlock_fault", "count", 1, [0, 1], 15) for gate in gates]),
            ("fire-alarm", "fire-alarm", "BACnet/IP", 15028, "analog-input:{}", [
                (f"mec:fire-panel:{area}", "fire_alarm", "count", 1, [0, 1], 60) for area in areas])):
        modbus = protocol == "Modbus TCP"
        found[name] = {
            "controller": f"mec:controller:{controller}",
            "protocol": protocol, "address": f"127.0.0.1:{port}", "points": [
                {"resource": resource, "metric": metric, "address": place_of.format(place),
                 **({"form": "uint16"} if modbus else {}), "unit": unit, **({"scale": scale} if modbus else {}),
                 "valid": valid, "interval_s": interval}
                for place, (resource, metric, unit, scale, valid, interval) in enumerate(rows, 1)]}
    for place, area in enumerate(("halls", "east", "west")):
        found[f"lighting-{area}"] = equipment_table(f"mec:lighting-controller:{area}", "BACnet/IP", 15041 + place, [
            (None, "working_circuits", "%", [0, 100], 60), (None, "brightness", "lx", [0, 5000], 60)])
        found[f"doors-{area}"] = equipment_table(f"mec:door-controller:{area}", "BACnet/IP", 15044 + place, [
            (None, "card_check_time", "ms", [0, 60000], 15),
            *((f"mec:door:{area}-{number}", "open_time", "s", [0, 86400], 15) for number in range(1, 5))])
    for place, side in enumerate(("north", "east", "south", "west")):
        found[f"fence-{side}"] = equipment_table(f"mec:fence-controller:{side}", "Modbus TCP", 15047 + place, [
            (None, "supply_voltage", "V", [0, 60], 15),
            *((f"mec:fence-section:{side}-{number}", "intrusion_alarm", "count", [0, 1], 15) for number in range(1, 4))])
    for side, port in (("a", 15031), ("b", 15032)):  # the number 32473 is reserved for examples (RFC 5612)
        found[f"ups-{side}"] = it_table(f"mec:ups:it-{side}", "SNMP", port, [
            (None, metric, f"1.3.6.1.4.1.32473.1.{place}.0", unit, scale, valid, interval)
            for place, (metric, unit, scale, valid, interval) in enumerate((
                ("on_battery", "count", 1, [0, 1], 15), ("reserve_left", "min", 0.1, [0, 600], 15),
                ("battery_temperature", "°C", 0.1, [0, 150], 60)), 1)], access="aco-read")
    for side, port in (("a", 15033), ("b", 15034)):
        found[f"climate-{side}"] = it_table(f"mec:climate-sensor:server-room-{side}", "SNMP", port, [
            (None, "temperature", "1.3.6.1.4.1.32473.2.1.0", "°C", 0.1, [-40, 80], 60),
            (None, "humidity", "1.3.6.1.4.1.32473.2.2.0", "%", 0.1, [0, 100], 60)], access="aco-read")
    for file, recorder, port, names in (("cameras", "security", 15035, CAMERAS), ("cameras-screening", "screening", 15036, MORE_CAMERAS)):
        found[file] = it_table(f"it:video-recorder:{recorder}", "SNMP", port, [
            (None, "storage_free", "1.3.6.1.4.1.32473.3.1.0", "%", 0.1, [0, 100], 300),
            *((f"it:camera:{name}", metric, f"1.3.6.1.4.1.32473.3.2.{column}.{number}", unit, scale, valid, 15)
              for number, (name, *_) in enumerate(names, 1)
              for column, (metric, unit, scale, valid) in enumerate((
                  ("offline", "count", 1, [0, 1]), ("frame_rate", "1/s", 0.1, [0, 120])), 1))], access="aco-read")
    return {**found, **it_points()}


def equipment_table(controller, protocol, port, rows):
    """A controller that has values of its own. rows: resource or None for the controller itself, metric, unit, valid, interval."""
    modbus = protocol == "Modbus TCP"
    return {"controller": controller, "protocol": protocol,
            "address": f"127.0.0.1:{port}", "points": [
                {"resource": resource or controller, "metric": metric,
                 "address": f"input:{place}" if modbus else f"analog-input:{place}", **({"form": "uint16"} if modbus else {}),
                 "unit": unit, **({"scale": 0.01} if unit == "V" else {}), "valid": valid, "interval_s": interval}
                for place, (resource, metric, unit, valid, interval) in enumerate(rows, 1)]}


def it_table(controller, protocol, port, rows, **more):
    """rows: resource or None for the controller itself, metric, address, unit, scale, valid, interval, and whether it counts."""
    return {"controller": controller, "protocol": protocol,
            "address": f"127.0.0.1:{port}", **more, "points": [
                {"resource": resource or controller, "metric": metric, "address": address, "unit": unit, "scale": scale,
                 "valid": valid, "interval_s": interval, **({"counter": True} if counts else {})}
                for resource, metric, address, unit, scale, valid, interval, *counts in rows]}


def it_points():
    """IT components, each over the protocol that is usual for it. The logins are only for the simulation."""
    found, login = {}, "aco-reader:simulated"
    switches = ["core-a", "core-b", "dist-east", "dist-west", "dist-halls", *(f"access-east-{number}" for number in range(1, 5))]
    for place, switch in enumerate(switches):  # IF-MIB: ifInErrors and ifHCInOctets of the first port
        found[f"switch-{switch}"] = it_table(f"it:switch:{switch}", "SNMP", 15101 + place, [
            (None, "port_errors", "1.3.6.1.2.1.2.2.1.14.1", "1/min", 60, [0, 1000000], 15, True),
            (None, "traffic", "1.3.6.1.2.1.31.1.1.1.6.1", "Mbit/s", 0.000008, [0, 400000], 15, True)], access="aco-read")
    for place, host in enumerate(("a-01", "b-01", "a-03", "b-03")):
        found[f"host-{host}"] = it_table(f"it:host:{host}", "Prometheus", 15121 + place, [
            (None, "cpu_share", "node_cpu_busy_ratio", "%", 100, [0, 100], 15),
            (None, "memory_share", "node_memory_used_ratio", "%", 100, [0, 100], 15)])
    thermal = "/redfish/v1/Chassis/1/Thermal#"
    found["hardware-a-03"] = it_table("it:host:a-03", "Redfish", 15131, [
        (None, "processor_temperature", f"{thermal}/Temperatures/0/ReadingCelsius", "°C", 1, [0, 150], 60),
        (None, "fan_speed", f"{thermal}/Fans/0/Reading", "1/min", 1, [0, 30000], 60)],
        access=login, certificate="simulated.pem")
    found["hardware-b-03"] = it_table("it:host:b-03", "IPMI", 15132, [
        (None, "processor_temperature", "sensor:1", "°C", 1, [0, 150], 60),
        (None, "fan_speed", "sensor:48", "1/min", 40, [0, 30000], 60)], access=login)
    found["gateway-flight-info"] = it_table("it:gateway:flight-info", "Prometheus", 15141, [
        (None, "response_time", 'http_request_duration_seconds{quantile="0.95"}', "ms", 1000, [0, 600000], 15),
        (None, "error_share", "http_error_ratio", "%", 100, [0, 100], 15),
        (None, "waiting_requests", "http_requests_waiting", "count", 1, [0, 1000000], 15),
        (None, "completed_requests", 'http_requests_total{state="completed"}', "1/s", 1, [0, 1000000], 15, True),
        (None, "requests", 'http_requests_total{state="received"}', "1/s", 1, [0, 1000000], 15, True)])
    application = (("response_time", "http.server.request.duration.p95", "ms", 1000, [0, 600000], 15),
                   ("error_share", "http.server.error.ratio", "%", 100, [0, 100], 15),
                   ("cpu_share", "process.cpu.utilization", "%", 100, [0, 100], 15),
                   ("requests", "http.server.requests", "1/s", 1, [0, 1000000], 15, True))
    for place, name in enumerate(("fids-core", "fids-search", "fids-layout", "fids-display", "announcements", "baggage-control",
                                  "gate-planning", "baggage-tracking", "access-control", "building-control")):
        found[f"application-{name}"] = it_table(f"it:application:{name}", "OTLP", 15181 + place, [
            (None, metric, f"{name}/{address}", *rest) for metric, address, *rest in application])
    for place, name in enumerate(("fids-01", "airport")):
        found[f"database-{name}"] = it_table(f"it:database:{name}", "JDBC/PostgreSQL", 15151 + place, [
            (None, "connections_used", "aco_load.connections_used", "count", 1, [0, 100000], 15),
            (None, "refused_connections", "aco_load.connections_refused", "1/min", 60, [0, 1000000], 15, True),
            (None, "query_time", "aco_statements.mean_time_ms", "ms", 1, [0, 600000], 15),
            (None, "queries", "aco_statements.calls", "1/s", 1, [0, 1000000], 15, True)], access=login, database="monitoring")
    found["messages-airport"] = it_table("it:message-service:airport", "REST", 15161, [
        (None, "data_age", "/api/overview#/oldest_update_age_s", "s", 1, [0, 86400], 15),
        (None, "messages", "/api/overview#/messages/delivered", "1/min", 60, [0, 10000000], 15, True),
        (None, "waiting_updates", "/api/queues#/queues/0/waiting", "count", 1, [0, 10000000], 15)],
        access="simulated-token", certificate="simulated.pem")
    found["displays-east"] = it_table("it:application:fids-display", "MQTT", 15171, [
        (f"it:display:east-{number:02}", "data_age", f"airport/displays/east-{number:02}/state#/data_age_s", "s", 1,
         [0, 86400], 15) for number in range(1, 13)], access=login)
    found["displays-apoc"] = it_table("it:overview:apoc", "MQTT", 15172, [
        (f"it:display:apoc-{number:02}", "data_age", f"airport/displays/apoc-{number:02}/state#/data_age_s", "s", 1,
         [0, 86400], 15) for number in range(1, 7)], access=login)
    return found


def cooling():
    f, center = "cooling", "apt:room:energy-center"
    plant = add(f, "mec:controller:cooling", text("Cooling plant controller", "冷站控制器"), "P1", center,
                BUILDING_TEAM, protocol="BACnet/IP", controls_cooling=True)
    link(f, plant, "DEPENDS_ON", "it:application:building-control")
    for number in range(1, 5):
        side = 1 if number <= 2 else 2
        status = "standby" if number == 4 else "in_service"
        chiller = add(f, f"mec:chiller:ch-{number}", text(f"Chiller {number}", f"{number} 号冷水机组"), "P1", center,
                      BUILDING_TEAM, status, model="Sample Chiller 5", rated_kw=620, cooling_kw=3500,
                      lowest_water_temp_c=5, highest_water_temp_c=12, highest_energy_per_cooling=220)
        pump = add(f, f"mec:pump:chw-{number}", text(f"Chilled water pump {number}", f"{number} 号冷冻水泵"), "P2",
                   center, BUILDING_TEAM, status, rated_kw=90)
        tower = add(f, f"mec:cooling-tower:ct-{number}", text(f"Cooling tower {number}", f"{number} 号冷却塔"), "P2",
                    center, BUILDING_TEAM, status, rated_kw=45)
        link(f, f"mec:circuit:chillers-{side}", "POWERS", chiller, pump, tower)
        link(f, plant, "CONTROLS", chiller, pump, tower)
        link(f, chiller, "DEPENDS_ON", pump, tower)
    for area, en, zh, place, circuit, chillers in (
            ("east", "east pier", "东指廊", "apt:area:east-pier", "air-east", (1, 2)),
            ("west", "west pier", "西指廊", "apt:area:west-pier", "air-west", (3,)),
            ("halls", "halls", "大厅", "apt:area:departures-hall", "air-west", (2, 3))):
        for number in range(1, 5):
            unit = add(f, f"mec:air-handler:{area}-{number}", text(
                f"Air handling unit {en} {number}", f"{zh} {number} 号空调机组"), "P2", place, BUILDING_TEAM, rated_kw=22,
                measures_area=number == 1)
            link(f, unit, "DEPENDS_ON", *(f"mec:chiller:ch-{chiller}" for chiller in chillers))
            link(f, f"mec:circuit:{circuit}", "POWERS", unit)
            link(f, unit, "SERVES", f"apt:service:comfort-{area}")
        lights = add(f, f"mec:lighting-controller:{area}", text(f"Lighting controller {en}", f"{zh}照明控制器"), "P2",
                     place, BUILDING_TEAM)
        link(f, lights, "DEPENDS_ON", "it:application:building-control")
        link(f, lights, "SERVES", f"apt:service:lighting-{area}")


def passenger_equipment():
    f = "passenger-equipment"
    controller = add(f, "mec:controller:escalators", text("Escalator controller", "扶梯控制器"), "P1",
                     "apt:area:departures-hall", BUILDING_TEAM, protocol="BACnet/IP")
    link(f, "mec:circuit:transport", "POWERS", controller)
    for number in range(1, 9):
        place = "apt:area:departures-hall" if number <= 4 else "apt:area:baggage-reclaim"  # 5 to 8: down from the gates
        escalator = add(f, f"mec:escalator:es-{number:02}", text(f"Escalator {number}", f"{number} 号自动扶梯"), "P1",
                        place, BUILDING_TEAM, model="Sample Escalator 2", rated_speed_mps=0.5)
        link(f, "mec:circuit:transport", "POWERS", escalator)
        link(f, escalator, "SERVES", "apt:service:passenger-movement")
    for number in range(1, 7):
        lift = add(f, f"mec:lift:lf-{number:02}", text(f"Lift {number}", f"{number} 号电梯"), "P1",
                   "apt:area:departures-hall", BUILDING_TEAM, model="Sample Lift 3", load_kg=1600)
        link(f, "mec:circuit:transport", "POWERS", lift)
        link(f, lift, "SERVES", "apt:service:passenger-movement")
    for side, letter in (("east", "e"), ("west", "w")):
        for number in range(1, 7):
            gate = f"{letter}{number:02}"
            bridge = add(f, f"mec:boarding-bridge:{gate}", text(
                f"Boarding bridge {gate.upper()}", f"{gate.upper()} 登机桥"), "P0", f"apt:gate:{gate}", BUILDING_TEAM,
                model="Sample Bridge 1", wind_limit_mps=25)
            link(f, f"mec:circuit:pier-{side}", "POWERS", bridge)
            link(f, bridge, "SERVES", f"apt:service:boarding-{side}")
    for name, en, zh, place in (("halls", "halls", "大厅", "apt:area:departures-hall"),
                                ("east", "east pier", "东指廊", "apt:area:east-pier"),
                                ("west", "west pier", "西指廊", "apt:area:west-pier"),
                                ("baggage", "baggage hall", "行李分拣大厅", "apt:area:baggage-hall"),
                                ("server-room-a", "server room A", "A 机房", "apt:room:server-room-a"),
                                ("server-room-b", "server room B", "B 机房", "apt:room:server-room-b")):
        add(f, f"mec:fire-panel:{name}", text(f"Fire alarm panel {en}", f"{zh}火灾报警控制器"), "P0", place,
            BUILDING_TEAM)


def monitors():
    """Devices that only report the state of safety-critical equipment."""
    f = "monitors"
    for name, en, zh, place, team, protocol in (
            ("power", "Power monitor", "电力监测装置", "apt:room:substation", POWER_TEAM, "Modbus TCP"),
            ("airfield-lighting", "Airfield lighting monitor", "助航灯光监测装置", "apt:room:lighting-station", AIRFIELD_TEAM,
             "Modbus TCP"),
            ("boarding-bridges", "Boarding bridge monitor", "登机桥监测装置", "apt:room:network-room-hall", BUILDING_TEAM,
             "Modbus TCP"),
            ("fire-alarm", "Fire alarm monitor", "火灾报警监测装置", "apt:room:network-room-hall", BUILDING_TEAM, "BACnet/IP")):
        add(f, f"mec:controller:{name}", text(en, zh), "P1", place, team, protocol=protocol)


def security():
    """The fence, and the staff doors between public and restricted areas. ACO only reads them."""
    f = "security"
    for side, en, zh in (("north", "north", "北侧"), ("east", "east", "东侧"), ("south", "south", "南侧"), ("west", "west", "西侧")):
        controller = add(f, f"mec:fence-controller:{side}", text(f"Fence controller {en}", f"{zh}围界控制器"), "P0",
                         "apt:area:perimeter", SECURITY_TEAM)
        link(f, "mec:circuit:security", "POWERS", controller)
        for number in range(1, 4):
            section = add(f, f"mec:fence-section:{side}-{number}", text(
                f"Fence section {en} {number}", f"{zh} {number} 号围界区段"), "P0", "apt:area:perimeter", SECURITY_TEAM, length_m=900)
            link(f, controller, "CONTROLS", section)
            link(f, section, "SERVES", "apt:service:perimeter-protection")
    for area, en, zh, place in (("east", "east pier", "东指廊", "apt:area:east-pier"),
                                ("west", "west pier", "西指廊", "apt:area:west-pier"),
                                ("halls", "halls", "大厅", "apt:area:arrivals-hall")):
        controller = add(f, f"mec:door-controller:{area}", text(f"Door controller {en}", f"{zh}门禁控制器"), "P1", place,
                         SECURITY_TEAM)
        link(f, controller, "DEPENDS_ON", "it:application:access-control")
        link(f, "mec:circuit:security", "POWERS", controller)
        for number in range(1, 5):
            door = add(f, f"mec:door:{area}-{number}", text(f"Staff door {en} {number}", f"{zh} {number} 号员工通道门"), "P1",
                       place, SECURITY_TEAM, open_limit_s=60)
            link(f, controller, "CONTROLS", door)
            link(f, door, "SERVES", "apt:service:staff-access")


CAMERAS = (("fence-north", "fence north", "北侧围界"), ("fence-east", "fence east", "东侧围界"), ("fence-south", "fence south", "南侧围界"),
           ("fence-west", "fence west", "西侧围界"), ("departures-hall", "departures hall", "出发大厅"),
           ("arrivals-hall", "arrivals hall", "到达大厅"), ("baggage-reclaim", "baggage reclaim hall", "行李提取厅"),
           ("east-pier", "east pier", "东指廊"), ("west-pier", "west pier", "西指廊"))

MORE_CAMERAS = (*((f"screening-{number}", f"security screening {number}", f"安检 {number} 号", "departures-hall") for number in range(1, 4)),
                ("panorama-east", "panorama east pier", "东指廊全景", "east-pier"), ("panorama-west", "panorama west pier", "西指廊全景", "west-pier"))


def cameras():
    """ACO reads from the recorders whether each camera works. It never gets a picture. The second recorder serves two smaller systems."""
    f = "cameras"
    recorder = add(f, "it:video-recorder:security", text("Video recorder", "视频录像机"), "P1", "apt:room:server-room-a", SECURITY_TEAM)
    link(f, recorder, "DEPENDS_ON", "it:switch:core-a")
    link(f, "mec:circuit:it-a", "POWERS", recorder)
    for name, en, zh in CAMERAS:
        at_fence = name.startswith("fence")
        camera = add(f, f"it:camera:{name}", text(f"Camera {en}", f"{zh}摄像机"), "P1" if at_fence else "P2",
                     "apt:area:perimeter" if at_fence else f"apt:area:{name}", SECURITY_TEAM)
        link(f, camera, "DEPENDS_ON", recorder)
        if at_fence:  # without its picture the fence sections still detect: the service is at risk, not failed
            link(f, camera, "SERVES", "apt:service:perimeter-protection")
        link(f, "mec:circuit:security", "POWERS", camera)
    recorder = add(f, "it:video-recorder:screening", text("Video recorder security screening", "安检视频录像机"), "P1", "apt:room:server-room-b",
                   SECURITY_TEAM)
    link(f, recorder, "DEPENDS_ON", "it:switch:core-b")
    link(f, "mec:circuit:it-b", "POWERS", recorder)
    for name, en, zh, area in MORE_CAMERAS:
        camera = add(f, f"it:camera:{name}", text(f"Camera {en}", f"{zh}摄像机"), "P2", f"apt:area:{area}", SECURITY_TEAM)
        link(f, camera, "DEPENDS_ON", recorder)
        link(f, "mec:circuit:security", "POWERS", camera)


def room_climate():
    f = "room-climate"
    for side in ("a", "b"):
        add(f, f"mec:climate-sensor:server-room-{side}", text(f"Climate sensor server room {side.upper()}", f"{side.upper()} 机房温湿度传感器"),
            "P1", f"apt:room:server-room-{side}", BUILDING_TEAM)


def operations_center():
    f, room = "operations-center", "apt:room:apoc"
    switch = add(f, "it:switch:apoc", text("Access switch operations center", "运控中心接入交换机"), "P1", room, IT_TEAM,
                 model="Sample Switch 2", ports=48, role="access")
    link(f, switch, "DEPENDS_ON", "it:switch:core-b")
    for number in range(1, 7):
        screen = add(f, f"it:display:apoc-{number:02}", text(f"Operations center screen {number}", f"运控中心 {number} 号屏"), "P1",
                     room, IT_TEAM, size_inch=55)
        link(f, screen, "DEPENDS_ON", switch, "it:overview:apoc")
        link(f, screen, "SERVES", "apt:service:airport-coordination")


def airfield():
    f, station = "airfield-lighting", "apt:room:lighting-station"
    for number, (name, en, zh, place, lamps) in enumerate((
            ("approach-09", "Approach lights 09", "09 号进近灯", "apt:runway:09-27", 120),
            ("approach-27", "Approach lights 27", "27 号进近灯", "apt:runway:09-27", 120),
            ("runway-edge", "Runway edge lights", "跑道边灯", "apt:runway:09-27", 124),
            ("runway-center", "Runway center line lights", "跑道中线灯", "apt:runway:09-27", 240),
            ("taxiway-a", "Taxiway A center line lights", "A 滑行道中线灯", "apt:taxiway:a", 160)), 1):
        regulator = add(f, f"mec:light-regulator:ccr-{number}", text(f"Regulator {number}", f"{number} 号调光器"), "P0",
                        station, AIRFIELD_TEAM, rated_kva=30)
        circuit = add(f, f"mec:light-circuit:{name}", text(en, zh), "P0", place, AIRFIELD_TEAM, lamps=lamps,
                      insulation_limit_mohm=1)
        link(f, "mec:ups:airfield", "POWERS", regulator)
        link(f, regulator, "POWERS", circuit)
        link(f, circuit, "SERVES", "apt:service:runway-operation")


# --- plans ----------------------------------------------------------------------------------
# Drawings for the overview: each shape stands for a resource, or for nothing when it is scenery (grass, a parked
# aircraft, seats). A resource looks like its type unless its shape names a look.

plans = []


def plan(identifier, width, height, location=None, name=None):
    found = {"id": identifier, **({"location": location} if location else {}), **({"name": name} if name else {}),
             "size": [width, height], "shapes": []}
    plans.append(found)
    return found["shapes"]


def box(shapes, resource, x, y, width, height, opens=None, label=False, look=None, icon=None):
    shapes.append({**({"r": resource} if resource else {}), **({"look": look} if look else {}), **({"icon": icon} if icon else {}),
                   "box": [round(value) for value in (x, y, width, height)],
                   **({"plan": opens} if opens else {}), **({"label": label} if label else {})})


def line(shapes, resource, *points, look=None):
    shapes.append({**({"r": resource} if resource else {}), **({"look": look} if look else {}),
                   "line": [round(value) for value in points]})


def dot(shapes, resource, x, y):
    shapes.append({"r": resource, "dot": [round(x), round(y)]})


def ground(shapes, look, x, y, width, height, caption=None, opens=None):
    """Scenery as a box; caption: (English, Chinese) in its top left corner."""
    box(shapes, None, x, y, width, height, opens, look=look)
    if caption:
        shapes[-1]["mark"] = text(*caption)


def core(shapes, words, kerb):
    """The escalators and lifts between arrivals and departures. The halls are as wide as each other and their kerb walls
    (at kerb) are one above the other, so the core is drawn at the same place from the kerb on both plans."""
    caption(shapes, *words, 420, kerb - 144)
    for number in range(1, 5):
        box(shapes, f"mec:escalator:es-{number:02}", 420 + (number - 1) * 56, kerb - 130, 40, 110)
    for number in range(1, 7):
        box(shapes, f"mec:lift:lf-{number:02}", 720 + (number - 1) % 3 * 56, kerb - (130 if number <= 3 else 72), 44, 44)


def caption(shapes, english, chinese, x, y):
    """A caption that starts at x and is centered on y."""
    shapes.append({"look": "caption", "dot": [round(x), round(y)], "mark": text(english, chinese)})


def scenery(shapes, look, x, y, size=24, turn=0, gate=None):
    """A picture: plane, tree or bench; turned clockwise from facing up. A plane at a gate is shown while a flight is there."""
    shapes.append({"look": look, "dot": [round(x), round(y)], **({"size": size} if size != 24 else {}),
                   **({"turn": turn} if turn else {}), **({"gate": gate} if gate else {})})


def mark(shapes, text, x, y, turn=0):
    """Text painted on the ground, such as a runway's number."""
    shapes.append({"mark": text, "dot": [round(x), round(y)], **({"turn": turn} if turn else {})})


def trees(shapes, *places):
    for x, y, size in places:
        scenery(shapes, "tree", x, y, size)


def fence(shapes, width, height, opens=None, controllers=None):
    """Three sections on each side, clockwise from the north-west corner, and a controller in the middle of each side, or at
    controllers: (side, x, y). With opens, each shape opens that plan."""
    right, bottom = width - 20, height - 20
    across, down = (right - 20) / 3, (bottom - 20) / 3
    first = len(shapes)
    for number in range(3):
        line(shapes, f"mec:fence-section:north-{number + 1}", 20 + number * across, 20, 20 + (number + 1) * across, 20)
        line(shapes, f"mec:fence-section:east-{number + 1}", right, 20 + number * down, right, 20 + (number + 1) * down)
        line(shapes, f"mec:fence-section:south-{number + 1}", right - number * across, bottom, right - (number + 1) * across, bottom)
        line(shapes, f"mec:fence-section:west-{number + 1}", 20, bottom - number * down, 20, bottom - (number + 1) * down)
    for side, x, y in controllers or (("north", width / 2, 56), ("east", right - 36, height / 2), ("south", width / 2, bottom - 36),
                                      ("west", 56, height / 2)):
        dot(shapes, f"mec:fence-controller:{side}", x, y)
        dot(shapes, f"it:camera:fence-{side}", *(
            (905, y) if side == "south" and controllers else (x + 40, y) if side in ("north", "south") else (x, y + 36)))
    for shape in shapes[first:] if opens else ():
        shape["plan"] = opens


def runway_numbers(shapes, x, y, width, height):
    key = min(width * 0.035, 30)
    mark(shapes, "09", x + key + 22, y + height / 2, 90)
    mark(shapes, "27", x + width - key - 22, y + height / 2, -90)


SIDE_TREES = ((60, 360, 24), (60, 410, 20), (60, 460, 24), (60, 510, 20), (940, 360, 24), (940, 410, 20), (940, 460, 24),
              (940, 510, 20), (60, 590, 22), (940, 590, 22))


def site_plans():
    shapes = plan("airport", 1000, 640, name=text("Airport", "机场"))
    ground(shapes, "grass", 0, 0, 1000, 640)
    for x in (170, 491, 812):
        ground(shapes, "taxiway", x, 100, 18, 32)
    ground(shapes, "apron", 110, 150, 780, 124, ("APRON", "站坪"), "airfield")
    line(shapes, None, 0, 552, 1000, 552, look="road")
    caption(shapes, "LANDSIDE ROAD", "陆侧道路", 126, 537)
    box(shapes, "apt:runway:09-27", 70, 54, 860, 48, "airfield", True)
    runway_numbers(shapes, 70, 54, 860, 48)
    box(shapes, "apt:taxiway:a", 80, 128, 840, 18, "airfield")
    shapes.append({"r": "apt:area:perimeter", "look": "fence", "line": [20, 20, 980, 20, 980, 620, 20, 620, 20, 20],
                   "plan": "airfield"})  # the airfield plan shows the fence closer
    # the fence again over the perimeter, so that a section shows its own state and not the whole fence that of one
    fence(shapes, 1000, 640, "airfield", (("north", 340, 37), ("east", 940, 220), ("south", 100, 590), ("west", 60, 220)))
    for left, gates in ((140, ("w06", "w05", "w04", "w03", "w02", "w01")), (530, ("e01", "e02", "e03", "e04", "e05", "e06"))):
        for number, gate in enumerate(gates):
            scenery(shapes, "plane", left + 27.5 + number * 55, 244, 52, 180, f"apt:gate:{gate}")
    # The terminal: two piers on its airside and the main hall below them, laid out on one grid: 16 points inside its outline,
    # 8 between boxes. The main hall has three columns: departures and arrivals, baggage, and the operations center above a
    # row of three technical rooms.
    pad, gap, top, left, right = 16, 8, 278, 110, 890
    pier_y, pier_high, row_high = top + pad, 48, 64
    piers = (("west-pier", 140, 330), ("east-pier", 530, 330))
    body = pier_y + pier_high  # where the main hall's outline begins beside the piers: level with their bottom
    row1 = body + pad
    row2 = row1 + row_high + gap
    bottom = row2 + row_high + pad
    outline = [left, bottom, left, body]
    for _, x, wide in piers:
        outline += [x - pad, body, x - pad, top, x + wide + pad, top, x + wide + pad, body]
    shapes.append({"r": "apt:terminal:t3", "area": outline + [right, body, right, bottom]})
    for name, x, wide in piers:
        box(shapes, f"apt:area:{name}", x, pier_y, wide, pier_high, name, True, icon="plane")
    rooms_wide = 100  # their names wrap
    third = 3 * rooms_wide + 2 * gap
    first_x, second_wide = left + pad, 152
    first_wide = right - pad - first_x - second_wide - third - 2 * gap
    second_x = first_x + first_wide + gap
    third_x = second_x + second_wide + gap
    for name, x, y, wide, icon in (("departures-hall", first_x, row1, first_wide, "takeoff"), ("arrivals-hall", first_x, row2, first_wide, "landing"),
                                   ("baggage-hall", second_x, row1, second_wide, "bag"), ("baggage-reclaim", second_x, row2, second_wide, "bag")):
        box(shapes, f"apt:area:{name}", x, y, wide, row_high, name, True, icon=icon)
    box(shapes, "apt:room:apoc", third_x, row1, third, row_high, "apoc", True, icon="screen")
    for number, (name, icon) in enumerate((("server-room-a", "server"), ("server-room-b", "server"), ("network-room-hall", "ports"))):
        box(shapes, f"apt:room:{name}", third_x + number * (rooms_wide + gap), row2, rooms_wide, row_high, name, True, icon=icon)
    for number, (name, icon) in enumerate((("energy-center", "snow"), ("substation", "bolt"), ("lighting-station", "bulb"))):
        box(shapes, f"apt:room:{name}", 126 + number * 253, 572, 242, 36, name, True, "building", icon)  # across the terminal
    trees(shapes, *SIDE_TREES)

    shapes = plan("airfield", 1000, 560, name=text("Airfield", "飞行区"))
    ground(shapes, "grass", 0, 0, 1000, 560)
    for x in (192, 491, 790):
        ground(shapes, "taxiway", x, 128, 18, 50)
    ground(shapes, "apron", 100, 226, 800, 110, ("APRON", "站坪"))
    line(shapes, None, 0, 410, 1000, 410, look="road")
    caption(shapes, "SERVICE ROAD", "服务道路", 100, 395)
    fence(shapes, 1000, 560)
    box(shapes, "apt:runway:09-27", 100, 70, 800, 60)
    runway_numbers(shapes, 100, 70, 800, 60)
    line(shapes, "mec:light-circuit:runway-edge", 106, 76, 894, 76, 894, 124, 106, 124, 106, 76)
    line(shapes, "mec:light-circuit:runway-center", 116, 100, 884, 100)
    line(shapes, "mec:light-circuit:approach-09", 44, 100, 100, 100)
    line(shapes, "mec:light-circuit:approach-27", 900, 100, 956, 100)
    box(shapes, "apt:taxiway:a", 100, 176, 800, 30)
    line(shapes, "mec:light-circuit:taxiway-a", 106, 191, 894, 191, look="taxilights")
    for side, letter, left in (("west", "w", 109), ("east", "e", 529)):
        for number in range(1, 7):
            x = left + (6 - number if side == "west" else number - 1) * 62
            box(shapes, f"apt:gate:{letter}{number:02}", x, 246, 52, 52, look="stand")
            scenery(shapes, "plane", x + 26, 268, 50, 180, f"apt:gate:{letter}{number:02}")
            line(shapes, f"mec:boarding-bridge:{letter}{number:02}", x + 26, 336, x + 26, 298)
        box(shapes, f"apt:area:{side}-pier", left - 9, 336, 380, 50, f"{side}-pier", True, "building", "plane")
    box(shapes, "apt:room:lighting-station", 100, 440, 240, 44, "lighting-station", True, "building", "bulb")


def mirror(shapes, width):
    """The same plan seen from the other side: left becomes right. Texts and turns stay readable."""
    for shape in shapes:
        if "box" in shape:
            x, y, wide, high = shape["box"]
            shape["box"] = [width - x - wide, y, wide, high]
        if "dot" in shape:
            shape["dot"] = [width - shape["dot"][0], shape["dot"][1]]
        if "line" in shape:
            shape["line"] = [width - value if place % 2 == 0 else value for place, value in enumerate(shape["line"])]


def terminal_plans():
    for side, letter in (("east", "e"), ("west", "w")):
        shapes = plan(f"{side}-pier", 1000, 436, f"apt:area:{side}-pier")
        ground(shapes, "apron", 0, 0, 1000, 140, ("APRON", "站坪"))
        ground(shapes, "floor", 20, 150, 960, 200)  # the pier
        ground(shapes, "plantroom", 20, 356, 960, 70, ("PLANT ROOM", "设备间"))
        for number in range(1, 7):
            x = 40 + (number - 1) * 160
            scenery(shapes, "plane", x + 70, 58, 92, 180, f"apt:gate:{letter}{number:02}")
            box(shapes, f"apt:gate:{letter}{number:02}", x, 160, 140, 84, label="top")
            for screen in (1, 2):
                dot(shapes, f"it:display:{side}-{(number - 1) * 2 + screen:02}", x + 30 + (screen - 1) * 80, 222)
            line(shapes, f"mec:boarding-bridge:{letter}{number:02}", x + 70, 160, x + 70, 128, x + 58, 108)
        for number in range(1, 9):
            dot(shapes, f"it:access-point:{side}-{number:02}", 80 + (number - 1) * 120, 272)
        for number, resource in enumerate((f"mec:door-controller:{side}", f"mec:fire-panel:{side}",
                                            f"mec:lighting-controller:{side}",
                                            f"it:camera:{side}-pier", f"it:camera:panorama-{side}")):
            dot(shapes, resource, 260 + number * 160, 304)
        # staff doors: one at the pier root, on the end wall towards the terminal's middle, and three in the wall to the apron,
        # between gates 1 and 2, 3 and 4, and 5 and 6
        for number, (x, y) in enumerate(((20, 250), (190, 150), (510, 150), (830, 150)), 1):
            dot(shapes, f"mec:door:{side}-{number}", x, y)
        for number in range(1, 5):
            box(shapes, f"mec:air-handler:{side}-{number}", 55 + (number - 1) * 160, 374, 110, 42)
        box(shapes, f"apt:room:network-room-{side}", 680, 374, 280, 42, f"network-room-{side}", True, icon="ports")
        if side == "west":  # as on the airport and airfield plans: the gates are numbered outward from the terminal
            mirror(shapes, 1000)

    # Departures: in from the kerb at the bottom, up from the lower levels beside it, to the counters, through the lanes
    # at the top to the gates
    shapes = plan("departures-hall", 1000, 520, "apt:area:departures-hall")
    ground(shapes, "floor", 20, 20, 960, 480)
    ground(shapes, "plantroom", 30, 30, 160, 460, ("PLANT ROOM", "设备间"))
    for number in range(1, 5):
        box(shapes, f"mec:air-handler:halls-{number}", 55, 60 + (number - 1) * 66, 110, 42)
    dot(shapes, "mec:lighting-controller:halls", 80, 360)
    dot(shapes, "mec:fire-panel:halls", 140, 360)
    caption(shapes, "TO THE GATES", "通往登机口", 420, 30)
    for number in range(6):
        ground(shapes, "lane", 420 + number * 58, 42, 40, 88)
    for start_x, end_x in ((190, 412), (768, 980)):  # the airside wall: the lanes are the only way through
        line(shapes, None, start_x, 136, end_x, 136, look="wall")
    caption(shapes, "COUNTERS", "柜台", 212, 160)
    for number in range(4):
        ground(shapes, "counters", 330 + number * 170, 168, 40, 136)
    for number in range(1, 9):
        dot(shapes, f"it:access-point:halls-{number:02}", (250, 435, 605, 775)[(number - 1) % 4], 200 if number <= 4 else 280)
    caption(shapes, "FLIGHT INFORMATION", "航班信息", 212, 326)
    for number in range(1, 9):
        dot(shapes, f"it:display:halls-{number:02}", 232 + (number - 1) % 4 * 40, 350 if number <= 4 else 378)
    core(shapes, ("FROM THE ARRIVALS LEVEL", "来自到达层"), 470)
    dot(shapes, "mec:controller:escalators", 670, 395)
    for start_x, end_x in ((190, 240), (320, 880), (950, 980)):  # the front wall, open at two entrances
        line(shapes, None, start_x, 470, end_x, 470, look="wall")
    caption(shapes, "ENTRANCES FROM THE KERB", "从路边进入", 212, 486)
    dot(shapes, "it:camera:departures-hall", 230, 430)
    for number, x in enumerate((440, 590, 740), 1):  # behind the lanes
        dot(shapes, f"it:camera:screening-{number}", x, 150)

    # Arrivals, under departures: as wide, less deep, with the kerb wall under the one of departures. In from baggage
    # reclaim at the top, people meeting them at the displays, out to the kerb at the bottom, up to departures by the core
    shapes = plan("arrivals-hall", 1000, 420, "apt:area:arrivals-hall")
    ground(shapes, "floor", 20, 20, 960, 380)
    for start_x, end_x in ((20, 520), (640, 700)):  # the back wall, open to baggage reclaim
        line(shapes, None, start_x, 20, end_x, 20, look="wall")
    caption(shapes, "FROM BAGGAGE RECLAIM", "来自行李提取厅", 524, 32)
    line(shapes, None, 700, 20, 700, 130, 980, 130, look="wall")
    caption(shapes, "STAFF ONLY", "员工专用", 712, 32)
    dot(shapes, "mec:door-controller:halls", 840, 75)
    for number in range(1, 5):
        dot(shapes, f"mec:door:halls-{number}", 740 + (number - 1) * 60, 130)
    caption(shapes, "ARRIVALS INFORMATION", "到达信息", 100, 50)
    for bank, middle in enumerate((180, 380)):  # each bank of displays with seats in front of it
        for number in range(4):
            dot(shapes, f"it:display:halls-{9 + bank * 4 + number:02}", middle - 60 + number * 40, 78)
        for x in (middle - 30, middle + 30):
            for y in (120, 155, 190):
                scenery(shapes, "bench", x, y, 52)
    core(shapes, ("TO THE DEPARTURES LEVEL", "通往出发层"), 370)
    for start_x, end_x in ((20, 240), (320, 880), (950, 980)):  # the front wall, open at two exits under the entrances
        line(shapes, None, start_x, 370, end_x, 370, look="wall")
    caption(shapes, "TO THE KERB", "通往路边", 28, 386)
    dot(shapes, "it:camera:arrivals-hall", 60, 330)

    # Baggage reclaim: down from the gates at the top, the belts, out to the arrivals hall at the bottom
    shapes = plan("baggage-reclaim", 1000, 480, "apt:area:baggage-reclaim")
    ground(shapes, "floor", 20, 20, 960, 440)
    caption(shapes, "FROM THE GATES", "来自登机口", 40, 32)
    for number in range(5, 9):
        box(shapes, f"mec:escalator:es-{number:02}", 40 + (number - 5) * 56, 44, 40, 110)
    for number in range(1, 7):
        box(shapes, f"mec:baggage-belt:{number:02}", 95 + (number - 1) % 3 * 290, 180 if number <= 3 else 310, 230, 100,
            label=True)
    for start_x, end_x in ((20, 440), (560, 980)):  # the wall to the arrivals hall, open in the middle
        line(shapes, None, start_x, 440, end_x, 440, look="wall")
    caption(shapes, "TO THE ARRIVALS HALL", "通往到达大厅", 28, 452)
    dot(shapes, "it:camera:baggage-reclaim", 900, 60)

    shapes = plan("baggage-hall", 1000, 520, "apt:area:baggage-hall")
    ground(shapes, "floor", 20, 20, 960, 480)
    for row, (name, first) in enumerate((("a", 1), ("s", 5), ("b", 9))):
        y = 120 + row * 120
        line(shapes, f"mec:conveyor-line:{name}", 50, y, 630, y)
        for number in range(first, first + 4):
            box(shapes, f"mec:conveyor:cv-t3-{number:03}", 60 + (number - first) * 142, y - 14, 122, 28)
    for number, y in ((1, 80), (2, 320)):
        box(shapes, f"mec:sorter:st-{number}", 670, y, 140, 80, label=True)
        for offset in range(4):
            box(shapes, f"mec:sorting-exit:{(number - 1) * 4 + offset + 1:02}", 840, y + offset * 21, 60, 16)
        for offset in range(2):
            dot(shapes, f"mec:bag-reader:{(number - 1) * 2 + offset + 1:02}", 650, y + 20 + offset * 40)
        dot(shapes, f"mec:controller:baggage-{number}", 740, y + 100)
    dot(shapes, "mec:fire-panel:baggage", 870, 470)

    shapes = plan("apoc", 800, 300, "apt:room:apoc")
    ground(shapes, "floor", 20, 20, 760, 260)
    caption(shapes, "VIDEO WALL", "大屏", 37, 28)
    ground(shapes, "desk", 120, 106, 560, 28)
    ground(shapes, "desk", 200, 172, 400, 28)
    for number in range(1, 7):
        box(shapes, f"it:display:apoc-{number:02}", 37 + (number - 1) * 122, 38, 104, 46)
    dot(shapes, "it:switch:apoc", 740, 250)  # in a small network cabinet in the corner


def technical_plans():
    for side in ("a", "b"):
        shapes = plan(f"server-room-{side}", 1000, 400, f"apt:room:server-room-{side}")
        ground(shapes, "tiles", 20, 20, 960, 360, ("RAISED FLOOR", "架空地板"))
        for number in range(1, 7):
            x = 95 + (number - 1) * 150
            box(shapes, f"it:rack:{side}{number:02}", x, 60, 120, 220, label="top")
            inside = ([f"it:host:{side}-{number * 2 - 1:02}", f"it:host:{side}-{number * 2:02}"] if number <= 4 else
                      [f"it:storage:{side}"] if number == 5 else [f"it:switch:core-{side}", f"it:firewall:{side}"])
            for slot, resource in enumerate(inside):
                box(shapes, resource, x + 10, 100 + slot * 46, 100, 36)
        box(shapes, f"mec:ups:it-{side}", 95, 310, 270, 50, label=True)
        dot(shapes, f"mec:fire-panel:server-room-{side}", 455, 335)
        dot(shapes, f"mec:climate-sensor:server-room-{side}", 535, 335)
        dot(shapes, f"it:video-recorder:{'security' if side == 'a' else 'screening'}", 605, 335)

    for area, room in (("east", "network-room-east"), ("west", "network-room-west"), ("halls", "network-room-hall")):
        # the front of a 12-unit network rack, true to its proportions: 19 inches between the rails, 1.75 inches a unit
        shapes = plan(room, 800, 300, f"apt:room:{room}")
        ground(shapes, "tiles", 20, 20, 760, 260)
        ground(shapes, "panel", 24, 56, 20, 70)  # where the fibres come in
        caption(shapes, "FIBRE ENTRY", "光纤引入", 24, 138)
        left, top, unit = 300, 41, 18
        ground(shapes, "rackframe", left - 10, top - 5, 216, 12 * unit + 10)
        caption(shapes, "NETWORK RACK 12U", "网络机柜 12U", left - 10, 27)
        at = lambda number: top + number * unit  # the top of a unit, counted from 0
        ground(shapes, "patchpanel", left, at(0), 196, unit - 1)
        box(shapes, f"it:switch:dist-{area}", left, at(1), 196, 2 * unit - 1, label="right")
        ground(shapes, "manager", left, at(3), 196, unit - 1)
        for number in range(1, 5):
            box(shapes, f"it:switch:access-{area}-{number}", left, at(3 + number), 196, unit - 1, label="right")
        ground(shapes, "manager", left, at(8), 196, unit - 1)
        for number in (9, 10):
            ground(shapes, "patchpanel", left, at(number), 196, unit - 1)
        for number in (11,):
            ground(shapes, "blank", left, at(number), 196, unit - 1)
        line(shapes, f"it:network-link:{area}-main", 44, 70, left, 70)
        line(shapes, f"it:network-link:{area}-standby", 44, 92, left, 92)
        for number in range(1, 5):  # uplinks from the distribution switch down to each access switch
            x = left + 196 - 34 + (number - 1) % 2 * 14 + (number - 1) // 2 * 3
            line(shapes, None, x, at(2) + 8, x, at(3 + number) + 9, look="patch")
        if area == "halls":
            for number, resource in enumerate(("mec:controller:boarding-bridges", "mec:controller:fire-alarm"), 1):
                dot(shapes, resource, 730, 70 + number * 75)

    shapes = plan("energy-center", 1000, 380, "apt:room:energy-center")
    ground(shapes, "plantroom", 20, 20, 960, 340)
    for y in (138, 189):
        line(shapes, None, 50, y, 950, y, look="pipe")
    caption(shapes, "CHILLED WATER", "冷冻水", 50, 128)
    for number in range(1, 5):
        x = 50 + (number - 1) * 230
        box(shapes, f"mec:chiller:ch-{number}", x, 40, 210, 80, label=True)
        box(shapes, f"mec:pump:chw-{number}", x, 145, 210, 36, label=True)
        box(shapes, f"mec:cooling-tower:ct-{number}", x, 196, 210, 46, label=True)
    for number in range(1, 3):
        box(shapes, f"mec:generator:gen-{number}", 50 + (number - 1) * 230, 290, 210, 50, label=True)
    dot(shapes, "mec:controller:cooling", 845, 315)

    shapes = plan("substation", 1000, 360, "apt:room:substation")
    ground(shapes, "plantroom", 20, 20, 960, 320)
    feeders = {"1a": ("it-a", "baggage-1"), "1b": ("chillers-1", "air-east", "pier-east"),
               "2a": ("it-b", "baggage-2", "reclaim", "airfield"), "2b": ("chillers-2", "air-west", "pier-west", "transport", "security")}
    for number in (1, 2):
        box(shapes, f"mec:power-supply:supply-{number}", 86 + (number - 1) * 470, 40, 360, 40, label=True)
    for column, (transformer, circuits) in enumerate(feeders.items()):
        x = 48 + column * 235
        line(shapes, None, 266 + (column // 2) * 470, 80, x + 100, 120, look="cable")
        box(shapes, f"mec:transformer:tr-{transformer}", x, 120, 200, 50, label=True)
        for number, circuit in enumerate(circuits):
            at = x + 100 + (number - (len(circuits) - 1) / 2) * 38
            line(shapes, f"mec:circuit:{circuit}", at, 186, at, 280)
    dot(shapes, "mec:controller:power", 500, 305)

    shapes = plan("lighting-station", 1000, 320, "apt:room:lighting-station")
    ground(shapes, "plantroom", 20, 20, 960, 280)
    for number in range(1, 6):
        box(shapes, f"mec:light-regulator:ccr-{number}", 48 + (number - 1) * 186, 60, 160, 60, label=True)
    box(shapes, "mec:ups:airfield", 48, 200, 220, 50, label=True)
    dot(shapes, "mec:controller:airfield-lighting", 314, 225)


def write_plans(path):
    body = ",\n".join("    {" + ", ".join(f'"{key}": {json.dumps(value, ensure_ascii=False)}' for key, value in found.items()
                                         if key != "shapes") + ', "shapes": [\n' + ",\n".join(
        "      " + json.dumps(shape) for shape in found["shapes"]) + "\n    ]}" for found in plans)
    path.write_text('{\n  "plans": [\n' + body + "\n  ]\n}\n", encoding="utf-8", newline="\n")


# --- uncertain entries and a second source --------------------------------------------------

def discovered():
    """Two relations that a simulated discovery found and a person has to confirm."""
    f = "discovered"
    link(f, "it:application:gate-planning", "DEPENDS_ON", "it:database:fids-01", origin="discovery", confidence=0.55)
    link(f, "mec:generator:gen-1", "POWERS", "mec:circuit:it-a", origin="discovery", confidence=0.4)


def write(folder, contents):
    if folder.exists():
        shutil.rmtree(folder)
    folder.mkdir(parents=True)
    for name, content in contents.items():
        rows = [f'  "{key}": {json.dumps(items)}' if isinstance(items, str) else f'  "{key}": [\n' + ",\n".join(
            "    " + json.dumps(item, ensure_ascii=False) for item in items) + "\n  ]"
                for key, items in content.items() if items]
        body = ",\n".join(rows)
        (folder / f"{name}.json").write_text("{\n" + body + "\n}\n", encoding="utf-8", newline="\n")


def write_systems(path):
    path.write_text("{\n" + ",\n".join(f'  "{key}": {json.dumps(text(en, zh), ensure_ascii=False)}' for key, (en, zh, _) in SYSTEMS.items())
                    + "\n}\n", encoding="utf-8", newline="\n")


def main():
    for part in (locations, power, server_rooms, network, displays, applications, baggage, cooling,
                 passenger_equipment, monitors, security, cameras, room_climate, operations_center,
                 airfield, discovered):
        part()
    write(CATALOGUE / "airport", files)
    write_systems(CATALOGUE / "systems.json")
    write(CATALOGUE / "points", points())
    for part in (site_plans, terminal_plans, technical_plans):
        part()
    write_plans(CATALOGUE / "plans.json")
    # The second source places one conveyor elsewhere and states another current.
    conveyor = next(item for item in files["baggage"]["resources"] if item["id"] == "mec:conveyor:cv-t3-012")
    other = {**conveyor, "location": "apt:area:baggage-reclaim",
             "fields": {**conveyor["fields"], "rated_current_a": 15.2}}
    write(CATALOGUE / "second-source", {"conveyors": {"resources": [other], "relations": []}})
    resources = [item["id"].split(":")[0] for content in files.values() for item in content["resources"]]
    relations = sum(len(content["relations"]) for content in files.values())
    print({domain: resources.count(domain) for domain in ("it", "mec", "apt")}, "relations:", relations)


if __name__ == "__main__":
    main()
