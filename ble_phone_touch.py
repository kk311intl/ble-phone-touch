#!/usr/bin/env python3
"""Turn a Linux computer into a Bluetooth touchscreen and keyboard for one paired phone.

It is a standard BLE HID peripheral on top of BlueZ, so nothing is installed on the phone. It does
not show the phone's screen.

- Closing standard input or stopping the program lifts all fingers, disconnects the phone, removes
  the service and restores the adapter's pairing setting.
- Always disconnect before removing the service. If it disappears while connected, the phone
  records that there is no keyboard or touchscreen and needs pairing again.
- Only the given phone is accepted. Other paired phones also connect as soon as they see the
  advertisement; those passed with --refuse are hung up at once, and advertising resumes. Blocking
  them in BlueZ does not work: after a blocked phone connects, the kernel stops advertising.
- The service's handle is fixed (HANDLE): phones remember handles and miss reports if they change.
- After a reconnect BlueZ keeps the old subscription and does not tell this program. If a phone is
  connected for a few seconds without subscribing, the service is registered again.
- Standard input takes one JSON action per line, standard output gives one JSON event per line.

Command line: python3 ble_phone_touch.py --help
"""
import argparse
import collections
import ctypes
import json
import os
import re
import signal
import socket
import struct
import sys

HANDLE = 0x30
KEYBOARD, POINTER, BUTTONS, TOUCH = 1, 2, 3, 4
INPUT, OUTPUT, FEATURE = 1, 2, 3
BASE = "org.bluez."
CHARACTERISTIC, DESCRIPTOR, SERVICE = BASE + "GattCharacteristic1", BASE + "GattDescriptor1", BASE + "GattService1"
ADAPTER, DEVICE = BASE + "Adapter1", BASE + "Device1"
PROPERTIES, OBJECTS = "org.freedesktop.DBus.Properties", "org.freedesktop.DBus.ObjectManager"
ROOT = "/ble_phone_touch"

KEYBOARD_MAP = bytes.fromhex(
    "05010906a1018501050719e029e71500250175019508810275089501810105081901290575019505910275039501910105071900296515002565"
    "750895068100c0")
POINTER_MAP = bytes.fromhex(
    "05010902a10185020901a1000509190129031500250195037501810295017505810105010930093109381581257f750895038106c0c0")
TOUCH_MAP = bytes.fromhex(
    "050d0904a1018504050d0922a102094215002501750195018102750781030951257f75088102050109300931261027751095028102c0050d0922"
    "a102094215002501750195018102750781030951257f75088102050109300931261027751095028102c0050d0954150025027508950181020955"
    "b102c0")      # two fingers, report ID 4
# System buttons as consumer usage codes, one bit each. iPhone has only home.
PHONE_BUTTONS = {"iphone": {"home": 0x40}, "android": {"home": 0x223, "back": 0x224, "recent": 0x1A2, "power": 0x30, "volume-up": 0xE9, "volume-down": 0xEA}}
KEYS = {"enter": (0, 40), "escape": (0, 41), "delete": (0, 42), "tab": (0, 43), "forward-delete": (0, 76),
        "right": (0, 79), "left": (0, 80), "down": (0, 81), "up": (0, 82)}
IPHONE_KEYS = {"recent": (8, 43), "search": (8, 44)}      # Command+Tab, Command+Space
LETTERS = {}
for first, plain, shifted in ((4, "abcdefghijklmnopqrstuvwxyz", "ABCDEFGHIJKLMNOPQRSTUVWXYZ"), (30, "1234567890", "!@#$%^&*()"),
                              (44, " -=[]\\", " _+{}|"), (51, ";'`,./", ":\"~<>?")):
    for code, (low, high) in enumerate(zip(plain, shifted), first):
        LETTERS[high] = (2, code)
        LETTERS[low] = (0, code)


def buttons_map(kind):
    codes = list(PHONE_BUTTONS[kind].values())
    usages = b"".join(b"\x0a" + struct.pack("<H", code) if code > 255 else bytes([9, code]) for code in codes)
    return (bytes.fromhex("050c0901a10185") + bytes([BUTTONS]) + usages + bytes([0x15, 0, 0x25, 1, 0x75, 1, 0x95, len(codes), 0x81, 2])
            + bytes([0x75, 8 - len(codes)]) + (b"\x95\x01" if len(codes) > 1 else b"") + b"\x81\x03\xc0")


def contacts(rows):
    """One touch report from [[slot, pressed, x, y], ...] with x and y from 0 to 10000; empty lifts all fingers."""
    fingers = [bytes(6), bytes(6)]
    for slot, down, x, y in rows:
        fingers[slot] = struct.pack("<BBHH", int(bool(down)), slot + 1, x, y)
    return b"".join(fingers) + bytes([len(rows)])


def reports(message, kind):
    """One action -> [(report ID, data, milliseconds to wait after sending)]"""
    if "touch" in message:
        return [(TOUCH, contacts(message["touch"]), 0)]
    if "key" in message:
        name, system = message["key"], PHONE_BUTTONS[kind]
        if name in system:
            return [(BUTTONS, bytes([1 << list(system).index(name)]), 60), (BUTTONS, b"\0", 20)]
        stroke = KEYS.get(name) or (IPHONE_KEYS.get(name) if kind == "iphone" else None)
        return _press(*stroke) if stroke else []
    return [row for letter in message.get("text", "") if letter in LETTERS for row in _press(*LETTERS[letter])]


def _press(modifiers, code):
    held = [(KEYBOARD, bytes([modifiers]) + bytes(7), 15)] if modifiers & 8 else []
    return [*held, (KEYBOARD, bytes([modifiers, 0, code, 0, 0, 0, 0, 0]), 15), (KEYBOARD, bytes(8), 15)]


SIZES = {KEYBOARD: 8, POINTER: 4, TOUCH: 13, BUTTONS: 1}      # the order sets the handles phones remember: do not change it


def goodbye(index, address, kind):
    """The Disconnect command of the kernel's Bluetooth management interface."""
    return (struct.pack("<HHH", 0x0014, index, 7) + bytes.fromhex(address.replace(":", ""))[::-1]
            + bytes([2 if kind == "random" else 1]))


def hang_up(index, address, kind):
    """Drop a phone at once. BlueZ's own Disconnect takes 2 seconds, without advertising meanwhile."""
    try:
        with socket.socket(socket.AF_BLUETOOTH, socket.SOCK_RAW, socket.BTPROTO_HCI) as control:
            place = struct.pack("<HHH", socket.AF_BLUETOOTH, 0xFFFF, 3)      # no adapter, control channel
            if not ctypes.CDLL(None).bind(control.fileno(), place, len(place)):
                control.send(goodbye(index, address, kind))
    except OSError:
        pass


def say(event, **values):
    try:
        print(json.dumps({"ev": event, **values}, ensure_ascii=False), flush=True)
    except OSError:
        pass


def run(config):
    import dbus
    import dbus.mainloop.glib
    import dbus.service
    from gi.repository import GLib

    empty = dbus.Dictionary({}, signature="sv")
    uuid = lambda code: f"0000{code:04x}-0000-1000-8000-00805f9b34fb"
    octets = lambda data: dbus.Array([dbus.Byte(value) for value in data], signature="y")
    kind, known = config["kind"], set(config["known"])

    class Refused(dbus.DBusException):
        def __init__(self, name):
            super().__init__(name)
            self._dbus_error_name = BASE + "Error." + name

    class Item(dbus.service.Object):
        def __init__(self, path, interface, values):
            self.interface, self.values = interface, values
            super().__init__(bus, path)

        @dbus.service.method(PROPERTIES, in_signature="s", out_signature="a{sv}")
        def GetAll(self, interface):
            return dbus.Dictionary(self.values if interface == self.interface else {}, signature="sv")

        @dbus.service.method(PROPERTIES, in_signature="ss", out_signature="v")
        def Get(self, _interface, key):
            return self.values[key]

        @dbus.service.method(PROPERTIES, in_signature="ssv")
        def Set(self, _interface, key, value):
            if key == "Handle":
                self.values[key] = dbus.UInt16(value)

    class Readable(Item):
        def __init__(self, path, interface, values, data):
            self.data = data
            super().__init__(path, interface, values)

        def read(self, options):
            offset = int(options.get("offset", 0))
            if offset > len(self.data):
                raise Refused("InvalidOffset")
            return octets(self.data[offset:])

    class Reference(Readable):
        @dbus.service.method(DESCRIPTOR, in_signature="a{sv}", out_signature="ay")
        def ReadValue(self, options):
            return self.read(options)

    class Characteristic(Readable):
        report = None

        @dbus.service.method(CHARACTERISTIC, in_signature="a{sv}", out_signature="ay")
        def ReadValue(self, options):
            return self.read(options)

        @dbus.service.method(CHARACTERISTIC, in_signature="aya{sv}")
        def WriteValue(self, value, _options):
            if len(value) != 1:
                raise Refused("InvalidValueLength")
            self.data = bytes(value)

        @dbus.service.method(CHARACTERISTIC, in_signature="a{sv}", out_signature="hq")
        def AcquireNotify(self, options):
            if self.report is None or not link.allow(str(options.get("device", ""))):
                raise Refused("NotPermitted")
            link.drop(self.report)
            ours, theirs = socket.socketpair(socket.AF_UNIX, socket.SOCK_SEQPACKET)
            ours.setblocking(False)
            link.channels[self.report] = (ours, GLib.io_add_watch(ours.fileno(), GLib.IO_HUP | GLib.IO_ERR,
                                                                 lambda *_: link.drop(self.report, False)))
            handle = dbus.types.UnixFd(theirs)
            theirs.close()
            GLib.idle_add(link.check)
            return handle, dbus.UInt16(options.get("mtu", 23))

        @dbus.service.method(CHARACTERISTIC)
        def StartNotify(self):
            raise Refused("NotSupported")

        @dbus.service.method(CHARACTERISTIC)
        def StopNotify(self):
            if self.report is not None:
                link.drop(self.report)

    class Application(dbus.service.Object):
        items = {}

        @dbus.service.method(OBJECTS, out_signature="a{oa{sa{sv}}}")
        def GetManagedObjects(self):
            return {dbus.ObjectPath(path): {item.interface: dbus.Dictionary(item.values, signature="sv")} for path, item in self.items.items()}

    class Advertisement(Item):
        @dbus.service.method(BASE + "LEAdvertisement1")
        def Release(self):
            pass

    class Agent(dbus.service.Object):
        def decide(self, device):
            if not link.allow(str(device)):
                raise Refused("Rejected")

        @dbus.service.method(BASE + "Agent1")
        def Release(self):
            pass

        @dbus.service.method(BASE + "Agent1")
        def Cancel(self):
            pass

        @dbus.service.method(BASE + "Agent1", in_signature="o")
        def RequestAuthorization(self, device):
            self.decide(device)

        @dbus.service.method(BASE + "Agent1", in_signature="ou")
        def RequestConfirmation(self, device, _code):
            self.decide(device)

        @dbus.service.method(BASE + "Agent1", in_signature="os")
        def AuthorizeService(self, device, _service):
            self.decide(device)

    class Link:
        def __init__(self):
            self.channels, self.peer, self.ready, self.failed = {}, None, False, ""
            self.beat = 0
            self.missing, self.busy, self.queue, self.playing, self.buffer = 0, False, collections.deque(), False, b""

        def device(self, path):
            try:
                return bus.get_object("org.bluez", path).GetAll(DEVICE, dbus_interface=PROPERTIES)
            except dbus.DBusException:
                return {}

        def devices(self):
            tree = bus.get_object("org.bluez", "/").GetManagedObjects(dbus_interface=OBJECTS)
            return {str(path): value[DEVICE] for path, value in tree.items() if DEVICE in value}

        def allow(self, path):
            row = self.device(path)
            address = str(row.get("Address", ""))
            if config["peer"]:
                if address != config["peer"]:
                    return False
            elif address in known or (self.peer not in (None, path) and self.device(self.peer).get("Paired")):
                return False                     # pairing: skip refused phones and take only the first
            self.peer = path
            return True

        def refuse(self, path):
            """Another paired phone connected: hang up."""
            row = self.device(path)
            address = str(row.get("Address", ""))
            if row.get("Connected") and address in known and address != config["peer"]:
                hang_up(int(adapter.object_path.rsplit("hci", 1)[1]), address, str(row.get("AddressType", "public")))
            return False

        def drop(self, report, remove=True):
            channel = self.channels.pop(report, None)
            if channel:
                if remove:
                    GLib.source_remove(channel[1])
                channel[0].close()
                GLib.idle_add(self.check)
            return False

        def check(self):
            """Ready once the phone subscribed to both touch and keyboard."""
            row = self.device(self.peer) if self.peer else {}
            ready = bool(TOUCH in self.channels and KEYBOARD in self.channels and row.get("Paired") and row.get("Connected"))
            if ready != self.ready:
                self.ready = ready
                if ready:
                    say("ready", peer=str(row["Address"]))
                else:
                    self.queue.clear()
                    say("waiting")
            return False

        def power(self):
            """Report the phone's battery level if it offers the standard battery service."""
            self.beat = self.beat + 1 if self.ready else 0
            if self.beat % 20 != 2:
                return
            try:
                level = int(bus.get_object("org.bluez", self.peer).Get(BASE + "Battery1", "Percentage", dbus_interface=PROPERTIES))
            except dbus.DBusException:
                return
            if 0 <= level <= 100:
                say("battery", level=level)

        def tick(self):
            if self.peer is None:
                for path, row in self.devices().items():
                    if config["peer"] and str(row.get("Address", "")) == config["peer"]:
                        self.peer = path
            for path, row in self.devices().items():      # any that were missed
                if row.get("Connected"):
                    self.refuse(path)
            self.check()
            self.power()
            row = self.device(self.peer) if self.peer and not self.ready and not self.busy else {}
            self.missing = self.missing + 1 if row.get("Connected") and row.get("Paired") and row.get("ServicesResolved") else 0
            if self.missing >= 4:
                self.missing, self.busy = -6, True

                def done(*_):
                    self.busy = False
                adapter.UnregisterApplication(ROOT, dbus_interface=BASE + "GattManager1", error_handler=done,
                                              reply_handler=lambda: adapter.RegisterApplication(ROOT, empty, dbus_interface=BASE + "GattManager1",
                                                                                               reply_handler=done, error_handler=done))
            return True

        def play(self):
            """Send in order, with a short gap between key strokes so the phone tells them apart."""
            while self.queue:
                report, data, wait = self.queue[0]
                channel = self.channels.get(report)
                if channel:
                    try:
                        channel[0].send(data)
                    except BlockingIOError:
                        GLib.timeout_add(8, self.play)
                        return False
                    except OSError:
                        self.drop(report)
                self.queue.popleft()
                if wait:
                    GLib.timeout_add(wait, self.play)
                    return False
            self.playing = False
            return False

        def command(self, *_):
            data = os.read(0, 65536)
            if not data:
                loop.quit()
                return False
            *lines, self.buffer = (self.buffer + data).split(b"\n")
            for line in lines:
                try:
                    rows = reports(json.loads(line), kind)
                except (ValueError, TypeError, KeyError, IndexError, AttributeError, struct.error):
                    say("ignored")
                    continue
                if self.ready:
                    self.queue.extend(rows)
            if self.queue and not self.playing:
                self.playing = True
                self.play()
            return True

        def stop(self):
            for report in list(self.channels):
                try:
                    self.channels[report][0].send(bytes(SIZES[report]))      # release keys and fingers
                except OSError:
                    pass
            context = GLib.MainContext.default()
            GLib.timeout_add(120, lambda: False)
            context.iteration(True)
            for report in list(self.channels):
                self.drop(report)
            steps = [lambda: adapter.UnregisterAdvertisement(ROOT + "/ad", dbus_interface=BASE + "LEAdvertisingManager1"),
                     lambda: adapter.UnregisterApplication(ROOT, dbus_interface=BASE + "GattManager1"),
                     lambda: adapter.Set(ADAPTER, "Pairable", dbus.Boolean(pairable), dbus_interface=PROPERTIES)]
            if self.peer:
                steps.insert(1, lambda: bus.get_object("org.bluez", self.peer).Disconnect(dbus_interface=DEVICE))      # returns once disconnected, about 2 seconds
            for step in steps:
                try:
                    step()
                except dbus.DBusException:
                    pass

    dbus.mainloop.glib.DBusGMainLoop(set_as_default=True)
    bus, loop, link = dbus.SystemBus(), GLib.MainLoop(), Link()
    tree = bus.get_object("org.bluez", "/").GetManagedObjects(dbus_interface=OBJECTS)
    adapter = bus.get_object("org.bluez", next(path for path, item in tree.items() if BASE + "LEAdvertisingManager1" in item))
    pairable = bool(adapter.Get(ADAPTER, "Pairable", dbus_interface=PROPERTIES))

    service = ROOT + "/service"
    items = Application.items
    items[service] = Item(service, SERVICE, {"UUID": uuid(0x1812), "Primary": dbus.Boolean(True), "Handle": dbus.UInt16(HANDLE)})

    def add(name, code, data, flags, reference=None):
        path = f"{service}/{name}"
        values = {"UUID": uuid(code), "Service": dbus.ObjectPath(service), "Flags": dbus.Array(flags, signature="s")}
        if "notify" in flags:
            values["NotifyAcquired"] = dbus.Boolean(False)
        item = items[path] = Characteristic(path, CHARACTERISTIC, values, data)
        if reference:
            items[path + "/ref"] = Reference(path + "/ref", DESCRIPTOR, {
                "UUID": uuid(0x2908), "Characteristic": dbus.ObjectPath(path), "Flags": dbus.Array(["encrypt-read"], signature="s")}, bytes(reference))
            if reference[1] == INPUT:
                item.report = reference[0]

    secret = ["encrypt-read"]
    add("info", 0x2A4A, bytes([0x11, 1, 0, 2]), secret)
    add("map", 0x2A4B, KEYBOARD_MAP + POINTER_MAP + TOUCH_MAP + buttons_map(kind), secret)
    add("control", 0x2A4C, b"\0", ["write-without-response"])
    for report, size in SIZES.items():
        add(f"in{report}", 0x2A4D, bytes(size), secret + ["notify", "encrypt-notify"], (report, INPUT))
    add("led", 0x2A4D, b"\0", secret + ["encrypt-write", "write-without-response"], (KEYBOARD, OUTPUT))
    add("contacts", 0x2A4D, b"\x02", secret, (TOUCH, FEATURE))

    keep = [Application(bus, ROOT), Agent(bus, ROOT + "/agent"), Advertisement(ROOT + "/ad", BASE + "LEAdvertisement1", {
        "Type": "peripheral", "LocalName": config["name"], "ServiceUUIDs": dbus.Array([uuid(0x1812)], signature="s"),
        "Appearance": dbus.UInt16(0x03C1), "Discoverable": dbus.Boolean(True),
        "MinInterval": dbus.UInt32(30), "MaxInterval": dbus.UInt32(50)})]      # milliseconds; the default 1.28 seconds makes reconnecting slow

    def failed(_error):
        say("error", text="BlueZ could not start the touchscreen")
        loop.quit()

    def changed(interface, values, _gone, path=None):
        if interface == DEVICE and values.get("Connected"):
            link.refuse(path)
        if interface == DEVICE and any(key in values for key in ("Connected", "Paired")):
            GLib.idle_add(link.check)

    bus.add_signal_receiver(changed, "PropertiesChanged", PROPERTIES, "org.bluez", path_keyword="path")
    try:
        manager = dbus.Interface(bus.get_object("org.bluez", "/org/bluez"), BASE + "AgentManager1")
        manager.RegisterAgent(ROOT + "/agent", "NoInputNoOutput")
        manager.RequestDefaultAgent(ROOT + "/agent")
        if not config["peer"]:
            adapter.Set(ADAPTER, "Pairable", dbus.Boolean(True), dbus_interface=PROPERTIES)
        adapter.RegisterApplication(ROOT, empty, dbus_interface=BASE + "GattManager1", error_handler=failed,
                                    reply_handler=lambda: adapter.RegisterAdvertisement(
                                        ROOT + "/ad", empty, dbus_interface=BASE + "LEAdvertisingManager1",
                                        error_handler=failed, reply_handler=lambda: say("waiting")))
        GLib.timeout_add_seconds(1, link.tick)
        GLib.io_add_watch(0, GLib.IO_IN | GLib.IO_HUP | GLib.IO_ERR, link.command)
        for number in (signal.SIGTERM, signal.SIGHUP, signal.SIGINT):
            GLib.unix_signal_add(GLib.PRIORITY_HIGH, number, loop.quit)
        loop.run()
    finally:
        link.stop()
        del keep


def address(text):
    if not re.fullmatch(r"([0-9A-Fa-f]{2}:){5}[0-9A-Fa-f]{2}", text):
        raise argparse.ArgumentTypeError("not a Bluetooth address")
    return text.upper()


def options(argv=None):
    parser = argparse.ArgumentParser(description="Bluetooth touchscreen and keyboard for one phone")
    parser.add_argument("kind", choices=sorted(PHONE_BUTTONS), help="type of phone")
    parser.add_argument("--peer", type=address, help="address of the paired phone; without it, a new phone can pair")
    parser.add_argument("--name", default="Phone Touch", help="name shown on the phone (default: Phone Touch)")
    parser.add_argument("--refuse", type=address, action="append", default=[], metavar="ADDRESS",
                        help="another paired phone nearby, hung up when it connects; repeatable")
    args = parser.parse_args(argv)
    return {"kind": args.kind, "peer": args.peer, "name": args.name, "known": args.refuse}


if __name__ == "__main__":
    run(options())
