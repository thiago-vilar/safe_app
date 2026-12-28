"""Local RTSP-over-TCP simulator, no camera required."""

import re, socketserver, threading, time, struct, unittest, tempfile
from datetime import datetime, timezone
from pathlib import Path
import av
from video import Feed


class Handler(socketserver.StreamRequestHandler):
    def handle(self):
        try:
            self.serve()
        except (ConnectionError, OSError):
            pass

    def serve(self):
        while line := self.rfile.readline():
            method, url, _ = line.decode().split()
            headers = {}
            while h := self.rfile.readline().strip():
                k, v = h.decode().split(":", 1)
                headers[k.lower()] = v.strip()
            response = f"RTSP/1.0 200 OK\r\nCSeq: {headers['cseq']}\r\n"
            data = ""
            if method == "OPTIONS":
                response += "Public: OPTIONS, DESCRIBE, SETUP, PLAY, TEARDOWN\r\n"
            if method == "DESCRIBE":
                data = "v=0\r\no=- 0 0 IN IP4 127.0.0.1\r\ns=Test\r\nt=0 0\r\nm=video 0 RTP/AVP 96\r\na=rtpmap:96 H264/90000\r\na=control:track1\r\n"
                response += (
                    f"Content-Type: application/sdp\r\nContent-Length: {len(data)}\r\n"
                )
            if method == "SETUP":
                response += "Transport: RTP/AVP/TCP;unicast;interleaved=0-1\r\nSession: 1234\r\n"
            if method == "PLAY":
                response += "Session: 1234\r\n"
                self.server.ranges.append(headers.get("range", ""))
            self.wfile.write((response + "\r\n" + data).encode())
            if method != "PLAY":
                continue
            n = 0
            for i in range(110):
                for j, nal in enumerate(self.server.units):
                    n += 1
                    rtp = (
                        struct.pack(
                            "!BBHII",
                            128,
                            224 if j == len(self.server.units) - 1 else 96,
                            n,
                            9000 * i,
                            789,
                        )
                        + nal
                    )
                    self.wfile.write(struct.pack("!BBH", 36, 0, len(rtp)) + rtp)
                time.sleep(0.012)
            break


class Live(unittest.TestCase):
    def test_rtsp_replay(self):
        with (
            socketserver.ThreadingTCPServer(("127.0.0.1", 0), Handler) as server,
            tempfile.TemporaryDirectory() as temp,
        ):
            enc = av.CodecContext.create("libx264", "w")
            from fractions import Fraction

            enc.width = 160
            enc.height = 96
            enc.pix_fmt = "yuv420p"
            enc.time_base = Fraction(1, 10)
            enc.options = {"tune": "zerolatency", "preset": "ultrafast"}
            image = av.VideoFrame(160, 96, "yuv420p")
            for plane in image.planes:
                plane.update(bytes(plane.buffer_size))
            server.units = [
                n
                for n in re.split(b"\x00\x00(?:\x00)?\x01", bytes(enc.encode(image)[0]))
                if n
            ]
            server.ranges = []
            threading.Thread(target=server.serve_forever, daemon=True).start()
            src = dict(
                url=f"rtsp://127.0.0.1:{server.server_address[1]}/stream", record=True
            )
            live = Feed(src, Path(temp))
            past = Feed(src, start=datetime(2026, 1, 1, tzinfo=timezone.utc))
            for j in [live, past]:
                j.start()
            time.sleep(1.8)
            for j in [live, past]:
                j.stop.set()
                j.join(4)
            server.shutdown()
            self.assertIn("clock=20260101T000000Z-", server.ranges)
            for j in [live, past]:
                self.assertIsNotNone(j.image, j.state)
            self.assertFalse(live.error)
            with av.open(str(next(Path(temp).glob("*.mkv")))) as v:
                self.assertGreater(len(list(v.decode(video=0))), 30)
