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


def probe():
    msg = f"""<s:Envelope xmlns:s="http://www.w3.org/2003/05/soap-envelope" xmlns:a="http://schemas.xmlsoap.org/ws/2004/08/addressing" xmlns:d="http://schemas.xmlsoap.org/ws/2005/04/discovery" xmlns:dn="http://www.onvif.org/ver10/network/wsdl"><s:Header><a:MessageID>urn:uuid:{uuid.uuid4()}</a:MessageID><a:To>urn:schemas-xmlsoap-org:ws:2005:04:discovery</a:To><a:Action>http://schemas.xmlsoap.org/ws/2005/04/discovery/Probe</a:Action></s:Header><s:Body><d:Probe><d:Types>dn:NetworkVideoTransmitter</d:Types></d:Probe></s:Body></s:Envelope>"""
    return msg.encode()


import select
from contextlib import ExitStack
from urllib.parse import unquote


def parse_announcements(data, ip):
    root = ET.fromstring(data)
    for match in root.iterfind(".//{*}ProbeMatch"):
        scopes = val(match, "Scopes").split()
        title = next(
            (
                unquote(s.split("/name/", 1)[1]).replace("_", " ")[:40]
                for s in scopes
                if "/name/" in s
            ),
            "",
        )
        for address in val(match, "XAddrs").split():
            if address.startswith(("http://", "https://")):
                try:
                    yield endpoint(address, ip), title
                except ValueError:
                    continue


def nearby(interfaces, emit, seconds=4):
    """Listen for standards-based WS-Discovery replies. No credentials or unicast probes."""
    found = set()
    with ExitStack() as stack:
        sockets = []
        for ip in interfaces or ["0.0.0.0"]:
            try:
                sock = stack.enter_context(
                    socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
                )
                sock.bind((ip, 0))
                sock.setsockopt(socket.IPPROTO_IP, socket.IP_MULTICAST_TTL, 1)
                sock.setsockopt(
                    socket.IPPROTO_IP, socket.IP_MULTICAST_IF, socket.inet_aton(ip)
                )
                sock.sendto(probe(), ("239.255.255.250", 3702))
                sockets.append(sock)
            except OSError:
                continue
        if not sockets:
            raise OSError
        end = time.monotonic() + seconds
        second = False
        while time.monotonic() < end:
            if not second and time.monotonic() > end - seconds / 2:
                second = True
                for sock in sockets:
                    try:
                        sock.sendto(probe(), ("239.255.255.250", 3702))
                    except OSError:
                        pass
            for sock in select.select(sockets, [], [], 0.25)[0]:
                try:
                    raw, (ip, _) = sock.recvfrom(65535)
                    for device, title in parse_announcements(raw, ip):
                        if device not in found and len(found) < 128:
                            found.add(device)
                            emit(device, title)
                except (ValueError, ET.ParseError, OSError):
                    continue
    return len(found)


def discover():
    urls = []
    nearby([], lambda url, _: urls.append(url))
    return sorted(urls)


def camera_url(model, ip, small=False):
    host = local(ip.strip())
    paths = {"V380": ("/live/ch00_1", "/live/ch00_0"), "Yoosee": ("/onvif1", "/onvif2")}
    return f"rtsp://{host}:554" + paths[model][int(small)]


def preferred(profiles):
    """Prefer one high-resolution stream per physical source; no guessed channel IDs."""
    by_source = {}
    for label, url, source, pixels in profiles:
        key = source or url
        if key not in by_source or pixels > by_source[key][2]:
            by_source[key] = (label, url, pixels)
    return list(
        dict((url, (label, url)) for label, url, _ in by_source.values()).values()
    )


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

    def call(self, kind, method, params="", *, diagnostic=False):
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
            timeout=(2, 2) if diagnostic else (4, 7),
            stream=diagnostic,
            allow_redirects=False,
        )
        with r:
            if r.status_code in (401, 403):
                raise PermissionError
            if r.is_redirect:
                raise ValueError
            r.raise_for_status()
            root = ET.fromstring(r.raw.read(65536, decode_content=True) if diagnostic else r.content)
        if val(root, "Fault") or root.find(".//{*}Fault") is not None:
            raise ValueError
        return root

    def list_sources(self, archive=False, grouped=False):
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
                if grouped and not archive:
                    width = val(item, "Width")
                    height = val(item, "Height")
                    resolution = (
                        int(width) * int(height)
                        if width.isdigit() and height.isdigit()
                        else 0
                    )
                    result.append((name, url, val(item, "SourceToken"), resolution))
                else:
                    result.append(
                        (f"{name} · {token}" if name != token else token, url)
                    )
            except PermissionError:
                raise
            except (ValueError, requests.RequestException, ET.ParseError):
                continue
        return preferred(result) if grouped and not archive else result


def router_routes(table, interfaces):
    """Read IPv4 default routes independent of the Windows display language."""
    routes = []
    for row in table.splitlines():
        cols = row.split()
        if len(cols) != 5 or cols[:2] != ["0.0.0.0"] * 2:
            continue
        try:
            gateway, interface = local(cols[2]), local(cols[3])
            if interface in interfaces and gateway not in interfaces:
                routes.append((int(cols[4]), gateway, interface))
        except ValueError:
            continue
    return sorted(set(routes))


def client_addresses(text, networks, exclude):
    """Extract only usable, on-link addresses. Never keep pasted names or MACs."""
    import re
    found = []
    for token in re.findall(r"(?<![\d.])(?:\d{1,3}\.){3}\d{1,3}(?![\d.])", text[:65536]):
        if token in exclude or token in found:
            continue
        try:
            ip = ipaddress.IPv4Address(token)
        except ValueError:
            continue
        if any(ip in n and ip not in (n.network_address, n.broadcast_address) for n in networks):
            found.append(token)
        if len(found) >= 256:
            break
    return found


def windows_network(interfaces):
    """Read only the routing table and cached neighbors. No probes or router login."""
    import subprocess
    if os.name != "nt":
        return [], []
    folder = os.path.join(os.environ["SystemRoot"], "System32")

    def read(command, *args):
        return subprocess.check_output(
            [os.path.join(folder, command), *args], timeout=3,
            creationflags=subprocess.CREATE_NO_WINDOW, stderr=subprocess.DEVNULL,
        ).decode("ascii", "ignore")

    try:
        routes = router_routes(read("route.exe", "print", "-4"), interfaces)
    except (OSError, subprocess.SubprocessError):
        routes = []
    neighbors = []
    try:
        for line in read("arp.exe", "-a").splitlines():
            fields = line.split()
            if len(fields) >= 3 and len(fields[1].split("-")) == 6:
                neighbors.append(fields[0])
    except (OSError, subprocess.SubprocessError):
        pass
    return routes, neighbors


def router_page(ip):
    """Only check the selected local gateway. No login, proxies or redirects."""
    import http.client as http
    import ssl
    ip = local(ip)
    for scheme, client in (("https", http.HTTPSConnection), ("http", http.HTTPConnection)):
        conn = client(ip, timeout=2)
        try:
            conn.request("GET", "/", headers={"Connection": "close"})
            with conn.getresponse() as response:
                if 200 <= response.status < 400 or response.status in (401, 403):
                    return f"{scheme}://{ip}/"
        except ssl.SSLCertVerificationError:
            # Do not silently downgrade an existing TLS service.
            return "certificate"
        except (OSError, http.HTTPException):
            pass
        finally:
            conn.close()
    return ""


def rtsp_status(ip):
    """Ask the selected camera about RTSP without requesting images or logging in."""
    ip = local(ip)
    try:
        with socket.create_connection((ip, 554), timeout=2) as sock:
            sock.sendall(b"OPTIONS * RTSP/1.0\r\nCSeq: 1\r\n\r\n")
            data = b""
            deadline = time.monotonic() + 2
            while b"\n" not in data and len(data) < 256:
                remaining = deadline - time.monotonic()
                if remaining <= 0:
                    return "timeout"
                sock.settimeout(remaining)
                part = sock.recv(256)
                if not part:
                    break
                data += part
        fields = data.split()
        if len(fields) >= 2 and fields[0] in (b"RTSP/1.0", b"RTSP/2.0") and fields[1].isdigit():
            return "auth" if fields[1] in (b"401", b"403") else "rtsp"
        return "other"
    except ConnectionRefusedError:
        return "refused"
    except OSError:
        return "timeout"


def camera_check(ip):
    """No credentials. Check the two supported ONVIF endpoints and RTSP on one device."""
    from concurrent.futures import ThreadPoolExecutor
    ip = local(ip)

    def capabilities(port):
        cam = Camera(f"http://{ip}:{port}/onvif/device_service", "", "")
        with cam.http:
            try:
                root = cam.call("device", "GetCapabilities", "<m:Category>All</m:Category>",
                                diagnostic=True)
                if root.find(".//{*}GetCapabilitiesResponse") is not None:
                    return "onvif"
            except PermissionError:
                return "auth"  # A plain protected HTTP page is not proof of ONVIF.
            except Exception:
                pass
        return ""

    with ThreadPoolExecutor(max_workers=3) as pool:
        stream = pool.submit(rtsp_status, ip)
        standard = pool.submit(capabilities, 80)
        alternate = pool.submit(capabilities, 5000)
        return stream.result(), {80: standard.result(), 5000: alternate.result()}
