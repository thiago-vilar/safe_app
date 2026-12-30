"""Local WS-Discovery and ONVIF Media, Recording and Replay clients."""

import base64, hashlib, os, socket, time, uuid, ipaddress
from datetime import datetime, timezone
from urllib.parse import urlsplit, quote
from xml.sax.saxutils import escape
import requests
from requests.auth import HTTPDigestAuth
from defusedxml import ElementTree as ET


def local(host):
    ip = ipaddress.IPv4Address(host)
    if not (
        ip.is_private
        and not ip.is_multicast
        and not ip.is_unspecified
        and not ip.is_reserved
    ):
        raise ValueError("Use o IPv4 local da câmera")
    return str(ip)


def endpoint(url, device=None):
    u = urlsplit(url.strip())
    if (
        u.scheme not in ("rtsp", "http", "https", "rtsps")
        or u.username is not None
        and not device
    ):
        raise ValueError("Use URL sem usuário ou senha")
    host = local(device or u.hostname)
    return u._replace(
        netloc=host + (f":{u.port}" if u.port else ""), fragment=""
    ).geturl()


def login(url, user, pw):
    u = urlsplit(url)
    if not user:
        return url
    return u._replace(
        netloc=quote(user, safe="") + ":" + quote(pw, safe="") + "@" + u.netloc
    ).geturl()


def discover():
    msg = f"""<s:Envelope xmlns:s="http://www.w3.org/2003/05/soap-envelope" xmlns:a="http://schemas.xmlsoap.org/ws/2004/08/addressing" xmlns:d="http://schemas.xmlsoap.org/ws/2005/04/discovery" xmlns:dn="http://www.onvif.org/ver10/network/wsdl"><s:Header><a:MessageID>urn:uuid:{uuid.uuid4()}</a:MessageID><a:To>urn:schemas-xmlsoap-org:ws:2005:04:discovery</a:To><a:Action>http://schemas.xmlsoap.org/ws/2005/04/discovery/Probe</a:Action></s:Header><s:Body><d:Probe><d:Types>dn:NetworkVideoTransmitter</d:Types></d:Probe></s:Body></s:Envelope>"""
    found = set()
    with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as sock:
        sock.settimeout(0.4)
        sock.setsockopt(socket.IPPROTO_IP, socket.IP_MULTICAST_TTL, 1)
        sock.sendto(msg.encode(), ("239.255.255.250", 3702))
        end = time.monotonic() + 4
        while time.monotonic() < end:
            try:
                raw, (ip, _) = sock.recvfrom(65535)
                for node in ET.fromstring(raw).iterfind(".//{*}XAddrs"):
                    for url in (node.text or "").split():
                        if url.startswith(("http://", "https://")):
                            found.add(endpoint(url, ip))
            except (TimeoutError, ValueError, ET.ParseError):
                continue
    return sorted(found)


NS = {
    k: f"http://www.onvif.org/ver{v}/{k}/wsdl"
    for k, v in [("device", 10), ("media", 10), ("recording", 10), ("replay", 10)]
}


def val(node, key):
    return node.findtext(".//{*}" + key) or ""


class Camera:
    def __init__(self, url, user, pw):
        self.url = endpoint(url)
        self.ip = urlsplit(url).hostname
        self.user = user
        self.pw = pw
        self.services = {"device": self.url}
        self.http = requests.Session()
        self.http.trust_env = False
        if user:
            self.http.auth = HTTPDigestAuth(user, pw)

    def call(self, kind, method, params=""):
        ns = NS[kind]
        security = ""
        if self.user:
            stamp = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
            nonce = os.urandom(20)
            enc = lambda b: base64.b64encode(b).decode()
            digest = enc(
                hashlib.sha1(nonce + stamp.encode() + self.pw.encode()).digest()
            )
            base = "http://docs.oasis-open.org/wss/2004/01/oasis-200401-wss-"
            security = f"""<w:Security xmlns:w="{base}wssecurity-secext-1.0.xsd" xmlns:u="{base}wssecurity-utility-1.0.xsd"><w:UsernameToken><w:Username>{escape(self.user)}</w:Username><w:Password Type="{base}username-token-profile-1.0#PasswordDigest">{digest}</w:Password><w:Nonce EncodingType="{base}soap-message-security-1.0#Base64Binary">{enc(nonce)}</w:Nonce><u:Created>{stamp}</u:Created></w:UsernameToken></w:Security>"""
        data = f"""<s:Envelope xmlns:s="http://www.w3.org/2003/05/soap-envelope" xmlns:m="{ns}" xmlns:t="http://www.onvif.org/ver10/schema"><s:Header>{security}</s:Header><s:Body><m:{method}>{params}</m:{method}></s:Body></s:Envelope>"""
        r = self.http.post(
            self.services[kind],
            data=data.encode(),
            headers={
                "Content-Type": f'application/soap+xml; charset=utf-8; action="{ns}/{method}"'
            },
            timeout=(4, 7),
            allow_redirects=False,
        )
        if r.status_code in (401, 403):
            raise PermissionError
        r.raise_for_status()
        root = ET.fromstring(r.content)
        if val(root, "Fault") or root.find(".//{*}Fault") is not None:
            raise ValueError
        return root

    def list_sources(self, archive=False):
        root = self.call("device", "GetCapabilities", "<m:Category>All</m:Category>")
        for k in ("media", "recording", "replay"):
            node = root.find(".//{*}" + k.capitalize())
            if node is not None and val(node, "XAddr"):
                self.services[k] = endpoint(val(node, "XAddr"), self.ip)
        needed = {"recording", "replay"} if archive else {"media"}
        if not needed.issubset(self.services):
            for s in self.call(
                "device",
                "GetServices",
                "<m:IncludeCapability>false</m:IncludeCapability>",
            ).iterfind(".//{*}Service"):
                for k in needed:
                    if val(s, "Namespace") == NS[k]:
                        self.services[k] = endpoint(val(s, "XAddr"), self.ip)
        setup = "<m:StreamSetup><t:Stream>RTP-Unicast</t:Stream><t:Transport><t:Protocol>RTSP</t:Protocol></t:Transport></m:StreamSetup>"
        result = []
        if archive:
            items = self.call("recording", "GetRecordings").iterfind(
                ".//{*}RecordingItem"
            )
        else:
            items = self.call("media", "GetProfiles").iterfind(".//{*}Profiles")
        for item in items:
            token = val(item, "RecordingToken") if archive else item.get("token")
            if not token:
                continue
            name = val(item, "Name") or val(item, "Content") or token
            try:
                if archive:
                    info = self.call(
                        "replay",
                        "GetReplayUri",
                        setup + f"<m:RecordingToken>{escape(token)}</m:RecordingToken>",
                    )
                else:
                    info = self.call(
                        "media",
                        "GetStreamUri",
                        setup + f"<m:ProfileToken>{escape(token)}</m:ProfileToken>",
                    )
                url = endpoint(val(info, "Uri"), self.ip)
                result.append((f"{name} · {token}" if name != token else token, url))
            except PermissionError:
                raise
            except (ValueError, requests.RequestException, ET.ParseError):
                continue
        return result
