#!/usr/bin/env python3
"""
Range-capable static server for running MMGIS-Lite locally.
===========================================================
Python's stock `python -m http.server` answers a Range request with the WHOLE
file (HTTP 200), and pmtiles.js explicitly rejects that — it reads a .pmtiles
archive through byte-range requests and bails when the server returns more than
it asked for. This handler adds `Range:` / `206 Partial Content` support (plus
`Accept-Ranges: bytes`) so the pmtiles:// layer works when serving locally.

    python web/serve-local.py            # port 8000, serving the current directory
    python web/serve-local.py 8137       # explicit port

Run it from the directory that holds the page and its data/ (a host repo's root,
or web/ next to a data/ folder). Deployed hosts (nginx, Caddy, GitHub Pages)
already support ranges.
"""
import http.server, os, re, socketserver, sys



class RangeHandler(http.server.SimpleHTTPRequestHandler):
    def end_headers(self):
        # Without Cache-Control the browser caches heuristically (10% of the file's age), so
        # a rebuilt data/reference.json can stay stale for a day. no-cache revalidates every
        # load (a cheap 304 when unchanged). Responses that set their own header keep it.
        if not any(h.lower().startswith(b"cache-control:") for h in getattr(self, "_headers_buffer", [])):
            self.send_header("Cache-Control", "no-cache")
        super().end_headers()

    def send_head(self):
        rng = self.headers.get("Range")
        path = self.translate_path(self.path)

        # No range, or not a plain file: fall back to the stock handler, but still
        # advertise range support so pmtiles trusts the backend on the next request.
        if not rng or not os.path.isfile(path):
            return super().send_head()

        m = re.match(r"bytes=(\d*)-(\d*)$", rng.strip())
        size = os.path.getsize(path)
        if not m:
            return super().send_head()
        start = int(m.group(1)) if m.group(1) else 0
        end = int(m.group(2)) if m.group(2) else size - 1
        end = min(end, size - 1)
        if start > end or start >= size:
            self.send_response(416)
            self.send_header("Content-Range", f"bytes */{size}")
            self.send_header("Accept-Ranges", "bytes")
            self.end_headers()
            return None

        f = open(path, "rb")
        f.seek(start)
        self.send_response(206)
        self.send_header("Content-Type", self.guess_type(path))
        self.send_header("Accept-Ranges", "bytes")
        self.send_header("Content-Range", f"bytes {start}-{end}/{size}")
        self.send_header("Content-Length", str(end - start + 1))
        self.end_headers()
        self._range = (start, end)
        return f

    def copyfile(self, source, outputfile):
        rng = self.__dict__.pop("_range", None)
        if not rng:
            return super().copyfile(source, outputfile)
        start, end = rng
        remaining = end - start + 1
        while remaining > 0:
            chunk = source.read(min(64 * 1024, remaining))
            if not chunk:
                break
            outputfile.write(chunk)
            remaining -= len(chunk)


class Server(socketserver.ThreadingTCPServer):
    allow_reuse_address = True
    daemon_threads = True


if __name__ == "__main__":
    PORT = int(sys.argv[1]) if len(sys.argv) > 1 else 8000
    with Server(("", PORT), RangeHandler) as httpd:
        print(f"Range-capable server on http://localhost:{PORT}  (Ctrl-C to stop)")
        try:
            httpd.serve_forever()
        except KeyboardInterrupt:
            print("\nstopped")
