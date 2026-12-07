"""Minimal XMPP server that a Nefit Easy thermostat accepts as its backend.

The thermostat (JID rrcgateway_<serial>) opens a plain-text XMPP session and
logs in with SASL DIGEST-MD5. It does not use TLS and does not check the
server's proof (rspauth), so no thermostat credential is necessary here.

Standard library only, no Home Assistant imports.
"""
from __future__ import annotations

import asyncio
import base64
import logging
import re
import secrets
import socket
from collections.abc import Callable
from xml.parsers import expat

DEFAULT_HOST = "wa2-mz36-qrmzh6.bosch.de"
GATEWAY_PREFIX = "rrcgateway_"
CONTACT_PREFIX = "rrccontact_"
LOCAL_RESOURCE = "local"

NS_STREAMS = "http://etherx.jabber.org/streams"
NS_SASL = "urn:ietf:params:xml:ns:xmpp-sasl"
NS_BIND = "urn:ietf:params:xml:ns:xmpp-bind"
NS_SESSION = "urn:ietf:params:xml:ns:xmpp-session"

_LOGGER = logging.getLogger(__name__)


def esc_text(s: str) -> str:
    return s.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")


def esc_attr(s: str) -> str:
    return esc_text(s).replace('"', "&quot;")


class Element:
    def __init__(self, name: str, attrs: dict[str, str] | None = None) -> None:
        self.name = name
        self.attrs = dict(attrs or {})
        self.children: list[Element | str] = []

    def find(self, name: str) -> Element | None:
        for c in self.children:
            if isinstance(c, Element) and c.name == name:
                return c
        return None

    def text(self) -> str:
        return "".join(c for c in self.children if isinstance(c, str))


class StanzaParser:
    """Incremental parser that returns stream and stanza events."""

    def __init__(self) -> None:
        self.reset()

    def reset(self) -> None:
        self._p = expat.ParserCreate()
        self._p.buffer_text = True
        self._p.StartElementHandler = self._start
        self._p.EndElementHandler = self._end
        self._p.CharacterDataHandler = self._chars
        self._events: list[tuple[str, Element | None]] = []
        self._stack: list[Element] = []
        self._depth = 0

    def _start(self, name: str, attrs: dict[str, str]) -> None:
        if self._depth == 0:
            self._events.append(("stream", None))
        else:
            el = Element(name, attrs)
            if self._stack:
                self._stack[-1].children.append(el)
            self._stack.append(el)
        self._depth += 1

    def _end(self, name: str) -> None:
        self._depth -= 1
        if self._depth == 0:
            self._events.append(("end", None))
            return
        el = self._stack.pop()
        if not self._stack:
            self._events.append(("stanza", el))

    def _chars(self, data: str) -> None:
        if self._stack:
            self._stack[-1].children.append(data)

    def feed(self, data: bytes) -> list[tuple[str, Element | None]]:
        self._p.Parse(data, False)
        events, self._events = self._events, []
        return events


class LocalContact:
    """The in-process peer of one thermostat."""

    def __init__(
        self,
        on_message: Callable[[str], None],
        on_state: Callable[[bool], None],
    ) -> None:
        self.on_message = on_message
        self.on_state = on_state


class Router:
    """Holds the thermostat sessions and their in-process peers."""

    def __init__(self, host: str = DEFAULT_HOST) -> None:
        self.host = host
        self.locals: dict[str, LocalContact] = {}
        self.gateways: dict[str, Connection] = {}
        self._connections: set[Connection] = set()
        self._server: asyncio.Server | None = None

    async def start(self, bind: str, port: int) -> None:
        self._server = await asyncio.start_server(self._on_connect, bind, port)
        _LOGGER.debug("listening on %s:%s", bind, port)

    async def stop(self) -> None:
        if self._server is not None:
            self._server.close()
            for conn in list(self._connections):
                conn.close()
            await self._server.wait_closed()
            self._server = None

    async def _on_connect(self, reader: asyncio.StreamReader, writer: asyncio.StreamWriter) -> None:
        sock = writer.get_extra_info("socket")
        if sock is not None:
            sock.setsockopt(socket.SOL_SOCKET, socket.SO_KEEPALIVE, 1)
        conn = Connection(self, reader, writer)
        self._connections.add(conn)
        try:
            await conn.run()
        finally:
            self._connections.discard(conn)

    def register(self, serial: str, contact: LocalContact) -> None:
        self.locals[serial] = contact

    def unregister(self, serial: str) -> None:
        self.locals.pop(serial, None)
        conn = self.gateways.get(serial)
        if conn is not None:
            conn.close()

    def is_connected(self, serial: str) -> bool:
        return serial in self.gateways

    def send(self, serial: str, body: str) -> bool:
        """Send a request body to the thermostat. Return False if it is offline."""
        conn = self.gateways.get(serial)
        if conn is None:
            return False
        # The thermostat needs raw CR LF line ends. It rejects a PUT whose
        # lines end with the character reference &#13;, so CR is not escaped.
        text = body.replace("\r\n", "\n").replace("\r", "\n").replace("\n", "\r\n")
        _LOGGER.debug("-> thermostat %s: %.60r", serial, text)
        conn.send(
            f'<message from="{CONTACT_PREFIX}{serial}@{self.host}/{LOCAL_RESOURCE}" '
            f'to="{GATEWAY_PREFIX}{serial}@{self.host}" type="chat"><body>{esc_text(text)}</body></message>'
        )
        return True


class Connection:
    def __init__(self, router: Router, reader: asyncio.StreamReader, writer: asyncio.StreamWriter) -> None:
        self.r = router
        self.reader = reader
        self.writer = writer
        peer = writer.get_extra_info("peername")
        self.peer = peer[0] if peer else "?"
        self.parser = StanzaParser()
        self.stream_id = secrets.token_hex(5)
        self.nonce: str | None = None
        self.serial: str | None = None  # set after SASL
        self.bound = False
        self.closed = False

    def send(self, data: str) -> None:
        if not self.closed:
            self.writer.write(data.encode())

    async def run(self) -> None:
        try:
            first = True
            while True:
                data = await self.reader.read(65536)
                if not data:
                    break
                if first and data[:1] not in (b"<", b" ", b"\n", b"\r", b"\t"):
                    break  # TLS or another protocol; the thermostat never sends this
                first = False
                for kind, el in self.parser.feed(data):
                    if kind == "stream":
                        self._on_stream()
                    elif kind == "stanza" and el is not None:
                        self._on_stanza(el)
                    else:
                        return
                    if self.closed:
                        return
                await self.writer.drain()
        except expat.ExpatError as err:
            _LOGGER.debug("[%s] XML error: %s", self.peer, err)
        except (OSError, asyncio.IncompleteReadError) as err:
            _LOGGER.debug("[%s] connection error: %r", self.peer, err)
        finally:
            self.close()

    def close(self) -> None:
        if self.closed:
            return
        self.closed = True
        if self.bound and self.r.gateways.get(self.serial) is self:
            del self.r.gateways[self.serial]
            _LOGGER.info("Thermostat %s disconnected (%s)", self.serial, self.peer)
            contact = self.r.locals.get(self.serial)
            if contact is not None:
                contact.on_state(False)
        try:
            self.writer.close()
        except Exception:  # noqa: BLE001
            pass

    def _on_stream(self) -> None:
        if self.serial is None:
            feats = f'<mechanisms xmlns="{NS_SASL}"><mechanism>DIGEST-MD5</mechanism></mechanisms>'
        else:
            feats = f'<bind xmlns="{NS_BIND}"/><session xmlns="{NS_SESSION}"><optional/></session>'
        self.send(
            "<?xml version='1.0' encoding='UTF-8'?>"
            f'<stream:stream xmlns:stream="{NS_STREAMS}" xmlns="jabber:client" '
            f'from="{self.r.host}" id="{self.stream_id}" xml:lang="en" version="1.0">'
            f"<stream:features>{feats}</stream:features>"
        )

    def _on_stanza(self, el: Element) -> None:
        if el.name == "auth":
            self._on_auth(el)
        elif el.name == "response":
            self._on_response(el)
        elif self.serial is None:
            self.close()
        elif el.name == "iq":
            self._on_iq(el)
        elif el.name == "presence":
            self._on_presence()
        elif el.name == "message" and self.bound:
            self._on_message(el)

    def _sasl_fail(self, why: str) -> None:
        _LOGGER.warning("Login from %s refused: %s", self.peer, why)
        self.send(f'<failure xmlns="{NS_SASL}"><not-authorized/></failure></stream:stream>')
        self.close()

    def _on_auth(self, el: Element) -> None:
        if el.attrs.get("mechanism") != "DIGEST-MD5":
            self.send(f'<failure xmlns="{NS_SASL}"><invalid-mechanism/></failure>')
            return
        self.nonce = base64.b64encode(secrets.token_bytes(30)).decode()
        challenge = f'realm="{self.r.host}",nonce="{self.nonce}",charset=utf-8,algorithm=md5-sess'
        self.send(f'<challenge xmlns="{NS_SASL}">{base64.b64encode(challenge.encode()).decode()}</challenge>')

    def _on_response(self, el: Element) -> None:
        try:
            text = base64.b64decode(el.text()).decode()
        except ValueError:
            self._sasl_fail("malformed response")
            return
        fields = {
            m.group(1): m.group(2) if m.group(2) is not None else m.group(3)
            for m in re.finditer(r'([\w-]+)=(?:"([^"]*)"|([^,]*))', text)
        }
        user = fields.get("username", "")
        serial = user[len(GATEWAY_PREFIX):]
        if self.nonce is None or fields.get("nonce") != self.nonce:
            self._sasl_fail("nonce mismatch")
            return
        if not user.startswith(GATEWAY_PREFIX) or serial not in self.r.locals:
            self._sasl_fail(f"unknown user {user!r}")
            return
        # The thermostat's own password is not known, so its response cannot
        # be verified and no valid rspauth can be computed. The thermostat
        # accepts any rspauth value.
        self.serial = serial
        self.parser.reset()
        rspauth = base64.b64encode(b"rspauth=" + b"0" * 32).decode()
        self.send(f'<success xmlns="{NS_SASL}">{rspauth}</success>')

    def _on_iq(self, el: Element) -> None:
        iq_id = esc_attr(el.attrs.get("id", ""))
        bind = el.find("bind")
        if bind is not None:
            res = bind.find("resource")
            resource = (res.text() if res is not None else "") or "RRC-RestApi"
            jid = f"{GATEWAY_PREFIX}{self.serial}@{self.r.host}/{resource}"
            self.send(
                f'<iq type="result" id="{iq_id}"><bind xmlns="{NS_BIND}">'
                f"<jid>{esc_text(jid)}</jid></bind></iq>"
            )
            return
        if el.attrs.get("type") in ("get", "set"):
            # Session start and XMPP ping: an empty result is sufficient.
            self.send(f'<iq type="result" id="{iq_id}" from="{self.r.host}"/>')

    def _on_presence(self) -> None:
        # The thermostat sends presence when its session is ready. A request
        # that arrives earlier, for example directly after the resource bind,
        # makes the thermostat stall and reconnect.
        if self.bound:
            return
        old = self.r.gateways.get(self.serial)
        self.r.gateways[self.serial] = self
        self.bound = True
        if old is not None and old is not self:
            old.bound = False  # replaced; do not report a disconnect
            old.close()
        _LOGGER.info("Thermostat %s connected (%s)", self.serial, self.peer)
        contact = self.r.locals.get(self.serial)
        if contact is not None:
            contact.on_state(True)

    def _on_message(self, el: Element) -> None:
        body = el.find("body")
        if body is None:
            return
        local = el.attrs.get("to", "").split("@")[0]
        _LOGGER.debug("Thermostat %s -> %s: %.40r", self.serial, local, body.text())
        if local == CONTACT_PREFIX + self.serial:
            contact = self.r.locals.get(self.serial)
            if contact is not None:
                contact.on_message(body.text())
        else:
            # gservice_time, gservice_weather and gservice_alarm are Bosch
            # cloud services. Their encryption key is unknown; no answer.
            _LOGGER.debug("Thermostat %s sent a message to %s; not answered", self.serial, local)
