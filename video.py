"""Video capture, local recording and ONVIF RTSP replay."""

from contextlib import contextmanager
from datetime import datetime, timezone
import os, socket, threading, time, shutil, re
from urllib.parse import urlsplit
import av
from PySide6.QtGui import QImage
from devices import login

av.logging.set_level(av.logging.PANIC)


def play_request(request, start):
    if not request.startswith(b"PLAY "):
        return request
    stamp = start.astimezone(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    head = re.sub(rb"(?im)^(Range|Require|Rate-Control):[^\n]*\n", b"", request)
    return (
        head[:-2]
        + f"Require: onvif-replay\r\nRange: clock={stamp}-\r\nRate-Control: yes\r\n\r\n".encode()
    )


@contextmanager
def replay(url, start):
    """Insert absolute time into RTSP PLAY for FFmpeg (interleaved TCP)."""
    if start is None:
        yield url
        return
    u = urlsplit(url)
    if u.scheme != "rtsp":
        raise ValueError
    with socket.socket() as server:
        server.bind(("127.0.0.1", 0))
        server.listen(1)
        server.settimeout(6)
        pair = []

        def send_media(remote, client):
            try:
                while data := remote.recv(65536):
                    client.sendall(data)
            except OSError:
                pass
            finally:
                client.close()

        def bridge():
            try:
                client, _ = server.accept()
                with (
                    client,
                    socket.create_connection(
                        (u.hostname, u.port or 554), timeout=8
                    ) as remote,
                ):
                    pair.extend([client, remote])
                    client.settimeout(65)
                    remote.settimeout(20)
                    threading.Thread(
                        target=send_media, args=(remote, client), daemon=True
                    ).start()
                    buf = b""
                    while data := client.recv(16384):
                        buf += data
                        if len(buf) > 1048576:
                            break
                        while buf:
                            if buf.startswith(b"$"):
                                if len(buf) < 4:
                                    break
                                n = 4 + int.from_bytes(buf[2:4], "big")
                                if len(buf) < n:
                                    break
                                remote.sendall(buf[:n])
                            else:
                                end = buf.find(b"\r\n\r\n")
                                if end < 0:
                                    break
                                n = end + 4
                                remote.sendall(
                                    play_request(
                                        buf[:n].replace(
                                            local.encode(), u.netloc.encode()
                                        ),
                                        start,
                                    )
                                )
                            buf = buf[n:]
            except OSError:
                pass

        local = "127.0.0.1:" + str(server.getsockname()[1])
        threading.Thread(target=bridge, daemon=True).start()
        try:
            yield u._replace(netloc=local).geturl()
        finally:
            for s in pair:
                try:
                    s.shutdown(socket.SHUT_RDWR)
                except OSError:
                    pass
                s.close()


class Recorder:
    def __init__(self, folder):
        self.folder = folder
        self.output = None
        self.started = 0

    def close(self):
        if self.output:
            out, self.output = self.output, None
            out.close()
            os.replace(self.path, self.path.with_suffix(""))

    def write(self, pkt):
        if pkt.pts is None:
            return
        if pkt.is_keyframe and time.monotonic() - self.started >= 60:
            self.close()
        if not self.output:
            if not pkt.is_keyframe:
                return
            self.folder.mkdir(parents=True, exist_ok=True)
            if shutil.disk_usage(self.folder).free < 2_000_000_000:
                raise OSError
            self.path = self.folder / datetime.now().strftime(
                "%Y-%m-%d_%H-%M-%S_%f.mkv.part"
            )
            self.output = av.open(str(self.path), "w", format="matroska")
            self.target = self.output.add_stream_from_template(pkt.stream)
            self.origin = pkt.dts if pkt.dts is not None else pkt.pts or 0
            self.started = time.monotonic()
        pkt.pts -= self.origin
        if pkt.dts is not None:
            pkt.dts -= self.origin
        pkt.stream = self.target
        self.output.mux(pkt)


class Feed(threading.Thread):
    def __init__(self, source, folder=None, start=None, offset=0):
        super().__init__(daemon=True)
        self.source = source.copy()
        self.folder = folder
        self.start_time = start
        self.offset = offset
        self.stop = threading.Event()
        self.paused = threading.Event()
        self.image = None
        self.duration = 0
        self.position = 0
        self.state = "Conectando…"
        self.record = source.get("record", False) and folder is not None
        self.recording = False
        self.error = ""
        self.active = False

    def run(self):
        retry = 1
        while not self.stop.is_set():
            try:
                self.read()
                self.state = "Fim do vídeo"
            except Exception as ex:
                self.state = (
                    "Acesso negado"
                    if isinstance(
                        ex,
                        (av.error.HTTPUnauthorizedError, av.error.HTTPForbiddenError),
                    )
                    or "401 Unauthorized" in str(ex)
                    or "403 Forbidden" in str(ex)
                    else "Sem vídeo · verifique endereço e protocolo"
                )
            if self.active:
                retry = 1
            self.active = False
            if self.folder is None or self.state == "Acesso negado":
                return
            self.state += f" · nova tentativa em {retry}s"
            if self.stop.wait(retry):
                return
            retry = min(retry * 2, 30)

    def read(self):
        s = self.source
        path = s["url"]
        options = {}
        if not s.get("file"):
            options = {"protocol_whitelist": "rtsp,rtp,tcp,udp,http,https,tls,crypto"}
            if path.startswith(("rtsp:", "rtsps:")):
                options["rtsp_transport"] = "tcp"
            else:
                options["max_redirects"] = "0"
        else:
            options = {"protocol_whitelist": "file"}
        with replay(path, self.start_time) as host:
            with av.open(
                login(host, s.get("user"), s.get("pw", "")),
                timeout=(9, 12),
                options=options,
            ) as video:
                stream = video.streams.video[0]
                self.duration = (video.duration or 0) / av.time_base
                initial = (video.start_time or 0) / av.time_base
                self.position = self.offset
                if self.offset:
                    video.seek(int((initial + self.offset) * av.time_base))
                rec = Recorder(self.folder)
                last = 0
                try:
                    for p in video.demux(stream):
                        if self.stop.is_set():
                            break
                        if not p.size and not s.get("file"):
                            continue
                        try:
                            frames = p.decode()
                        except av.error.InvalidDataError:
                            continue
                        if self.folder is not None:
                            try:
                                if self.record:
                                    rec.write(p)
                                else:
                                    rec.close()
                                self.recording = bool(rec.output)
                            except Exception:
                                self.record = False
                                self.recording = False
                                self.error = (
                                    "Erro de gravação · verifique espaço e codec"
                                )
                                rec.close()
                        for frame in frames:
                            if s.get("file"):
                                pos = max(0, float(frame.time or 0) - initial)
                                if pos < self.offset:
                                    continue
                                while self.paused.is_set():
                                    if self.stop.wait(0.08):
                                        return
                                if self.stop.wait(
                                    min(0.25, max(0, pos - self.position))
                                ):
                                    return
                                self.position = pos
                            if time.monotonic() - last < 0.065:
                                continue
                            last = time.monotonic()
                            w = min(1280, frame.width)
                            h = max(1, int(frame.height * w / frame.width))
                            rgb = frame.reformat(width=w, height=h, format="rgb24")
                            plane = rgb.planes[0]
                            self.image = QImage(
                                bytes(plane),
                                w,
                                h,
                                plane.line_size,
                                QImage.Format.Format_RGB888,
                            ).copy()
                            self.active = True
                            self.state = f"{frame.width} × {frame.height}"
                finally:
                    self.recording = False
                    try:
                        rec.close()
                    except Exception:
                        self.error = "Não foi possível finalizar o vídeo"
                        self.record = False
