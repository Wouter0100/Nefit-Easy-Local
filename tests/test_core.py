"""Tests for the XMPP server and the request layer against a fake thermostat.

Run with: python3 -m unittest discover -s tests
"""
import asyncio
import base64
import importlib
import json
import pathlib
import re
import sys
import types
import unittest

# Import the two core modules without the package __init__, which needs Home Assistant.
PKG_DIR = pathlib.Path(__file__).parent.parent / "custom_components" / "nefit_easy_local"
pkg = types.ModuleType("nel")
pkg.__path__ = [str(PKG_DIR)]
sys.modules["nel"] = pkg
xmpp = importlib.import_module("nel.xmpp")
api = importlib.import_module("nel.api")

SERIAL = "123456789"
ACCESS_KEY = "abcdEFGH1234ijkl"
PASSWORD = "secret"


class FakeThermostat:
    """Speaks the thermostat side of the protocol as captured from a real device."""

    def __init__(self, port, serial=SERIAL):
        self.port = port
        self.serial = serial
        self.requests = []  # raw request stanzas as received
        self.setpoint = 20.5
        self.silent = False
        # Same key derivation as the device; used to answer like the device.
        self.gw = api.NefitGateway.__new__(api.NefitGateway)
        self.gw._key = api.NefitGateway(xmpp.Router(), serial, ACCESS_KEY, PASSWORD)._key

    async def _read_until(self, marker):
        buf = b""
        while marker not in buf:
            chunk = await self.reader.read(4096)
            if not chunk:
                raise ConnectionError(f"closed while waiting for {marker!r}; got {buf!r}")
            buf += chunk
        return buf.decode()

    async def connect(self, username=None, presence=True):
        self.reader, self.writer = await asyncio.open_connection("127.0.0.1", self.port)
        w = self.writer
        user = username or f"rrcgateway_{self.serial}"
        head = (
            f"<?xml version='1.0'?><stream:stream from='{user}' to='{xmpp.DEFAULT_HOST}' version='1.0' "
            "xml:lang='en' xmlns='jabber:client' xmlns:stream='http://etherx.jabber.org/streams'>"
        )
        w.write(head.encode())
        feats = await self._read_until(b"</stream:features>")
        assert "DIGEST-MD5" in feats and "starttls" not in feats
        w.write(b"<auth xmlns='urn:ietf:params:xml:ns:xmpp-sasl' mechanism='DIGEST-MD5'/>")
        challenge = await self._read_until(b"</challenge>")
        fields = base64.b64decode(re.search(r">([^<]+)</challenge>", challenge).group(1)).decode()
        nonce = re.search(r'nonce="([^"]+)"', fields).group(1)
        resp = (
            f'username="{user}",realm="{xmpp.DEFAULT_HOST}",nonce="{nonce}",cnonce="1",nc=00000001,'
            f'qop=auth,digest-uri="xmpp/{xmpp.DEFAULT_HOST}",response={"0" * 32},charset=utf-8'
        )
        w.write(
            b"<response xmlns='urn:ietf:params:xml:ns:xmpp-sasl'>" + base64.b64encode(resp.encode()) + b"</response>"
        )
        result = await self._read_until(b">")
        if "<failure" in result:
            return False
        if "</success>" not in result:
            await self._read_until(b"</success>")
        w.write(head.encode())
        await self._read_until(b"</stream:features>")
        w.write(
            b"<iq type='set' id='bind_1'><bind xmlns='urn:ietf:params:xml:ns:xmpp-bind'>"
            b"<resource>RRC-RestApi</resource></bind></iq>"
        )
        bound = await self._read_until(b"</iq>")
        assert f"rrcgateway_{self.serial}@{xmpp.DEFAULT_HOST}/RRC-RestApi" in bound
        w.write(f"<iq to='{xmpp.DEFAULT_HOST}' type='set' id='sess_1'><session xmlns='urn:ietf:params:xml:ns:xmpp-session'/></iq>".encode())
        await self._read_until(b"sess_1")
        if not presence:
            return True
        await self.announce()
        return True

    async def announce(self):
        w = self.writer
        w.write(
            f"<presence><status>RRC</status></presence><message to='gservice_time@{xmpp.DEFAULT_HOST}' "
            "xmlns='jabber:client' type='chat' xml:lang='en'><body>AAAA</body></message>".encode()
        )
        self.task = asyncio.create_task(self._serve())
        return True

    async def _serve(self):
        buf = ""
        while True:
            chunk = await self.reader.read(65536)
            if not chunk:
                return
            buf += chunk.decode()
            while "</message>" in buf:
                stanza, buf = buf.split("</message>", 1)
                self.requests.append(stanza)
                if not self.silent:
                    self._answer(stanza)

    def _answer(self, stanza):
        sender = re.search(r'from="([^"]+)"', stanza).group(1)
        body = re.search(r"<body>(.*)</body>", stanza, re.S).group(1)
        head, _, payload = body.partition("\r\n\r\n")
        method, uri, _ = head.split("\r\n")[0].split(" ")
        if method == "GET":
            value = {"TSP": str(self.setpoint)} if uri.endswith("uiStatus") else self.setpoint
            plain = json.dumps({"id": uri, "value": value}).encode()
            enc = base64.b64encode(self.gw._crypt(plain, True)).decode()
            reply = f"HTTP/1.0 200 OK\r\nContent-Length:  {len(enc)}\r\nContent-Type: application/json\r\nconnection: close\r\n\r\n{enc}"
        elif "\r\n\r\n" not in body or "&#13;" in stanza:
            reply = "HTTP/1.0 400 Bad Request\r\nContent-Type: application/json\r\nconnection: close\r\n\r\n"
        else:
            self.setpoint = json.loads(self.gw._crypt(base64.b64decode(payload), False).rstrip(b"\0"))["value"]
            reply = "HTTP/1.0 204 No Content\r\nContent-Type: application/json\r\nconnection: close\r\n\r\n"
        self.writer.write(f"<message to='{sender}' xmlns='jabber:client' type='chat' xml:lang='en'><body>{reply}</body></message>".encode())

    async def close(self):
        self.writer.close()
        await asyncio.sleep(0.05)


class CoreTest(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        self.router = xmpp.Router()
        await self.router.start("127.0.0.1", 0)
        self.port = self.router._server.sockets[0].getsockname()[1]
        self.gateway = api.NefitGateway(self.router, SERIAL, ACCESS_KEY, PASSWORD)
        self.states = []
        self.gateway.add_state_listener(self.states.append)
        self.thermostat = FakeThermostat(self.port)

    async def asyncTearDown(self):
        await self.router.stop()

    async def test_login_get_put(self):
        self.assertFalse(self.gateway.connected)
        self.assertTrue(await self.thermostat.connect())
        await asyncio.sleep(0.05)
        self.assertTrue(self.gateway.connected)
        self.assertEqual(self.states, [True])

        data = await self.gateway.get("/ecus/rrc/uiStatus")
        self.assertEqual(data["value"]["TSP"], "20.5")

        await self.gateway.put("/heatingCircuits/hc1/temperatureRoomManual", 21.0)
        self.assertEqual(self.thermostat.setpoint, 21.0)
        put = self.thermostat.requests[-1]
        self.assertIn("PUT /heatingCircuits/hc1/temperatureRoomManual HTTP/1.1\r\nContent-Type", put)
        self.assertNotIn("&#13;", put)

        await self.thermostat.close()
        self.assertFalse(self.gateway.connected)
        self.assertEqual(self.states, [True, False])

    async def test_not_connected_before_presence(self):
        self.assertTrue(await self.thermostat.connect(presence=False))
        await asyncio.sleep(0.05)
        self.assertFalse(self.gateway.connected)
        self.assertEqual(self.states, [])
        await self.thermostat.announce()
        await asyncio.sleep(0.05)
        self.assertTrue(self.gateway.connected)

    async def test_offline_request_fails(self):
        with self.assertRaises(api.NefitOffline):
            await self.gateway.get("/ecus/rrc/uiStatus")

    async def test_unknown_serial_is_refused(self):
        other = FakeThermostat(self.port, serial="999999999")
        self.assertFalse(await other.connect())

    async def test_contact_user_is_refused(self):
        self.assertFalse(await self.thermostat.connect(username=f"rrccontact_{SERIAL}"))

    async def test_wrong_password_reports_decrypt_error(self):
        self.assertTrue(await self.thermostat.connect())
        await asyncio.sleep(0.05)
        self.gateway._key = bytes(32)
        with self.assertRaisesRegex(api.NefitError, "cannot decrypt"):
            await self.gateway.get("/ecus/rrc/uiStatus")

    async def test_timeout_then_reconnect(self):
        api.REQUEST_TIMEOUT = 0.2
        self.assertTrue(await self.thermostat.connect())
        await asyncio.sleep(0.05)
        self.thermostat.silent = True
        with self.assertRaisesRegex(api.NefitError, "no response"):
            await self.gateway.get("/ecus/rrc/uiStatus")
        # A second session of the same thermostat replaces the first one.
        second = FakeThermostat(self.port)
        self.assertTrue(await second.connect())
        await asyncio.sleep(0.05)
        self.assertTrue(self.gateway.connected)
        self.assertEqual((await self.gateway.get("/ecus/rrc/uiStatus"))["value"]["TSP"], "20.5")
        self.assertEqual(self.states, [True, True])


class ClockTest(unittest.TestCase):
    def test_format_is_plain_local_time(self):
        import datetime

        self.assertEqual(api.format_clock(datetime.datetime(2026, 1, 31, 7, 5, 9)), "2026-01-31T07:05:09")

    def test_parse_reported_value(self):
        import datetime

        self.assertEqual(
            api.parse_clock("2026-01-31T07:05:09+00:00 Sa"), datetime.datetime(2026, 1, 31, 7, 5, 9)
        )
        self.assertIsNone(api.parse_clock(""))


if __name__ == "__main__":
    unittest.main()
