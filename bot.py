import os, json, subprocess, urllib.request, urllib.parse, tempfile, pathlib, threading, time
from http.server import BaseHTTPRequestHandler, HTTPServer

TOKEN = os.environ.get("BOT_TOKEN", "").strip()
if not TOKEN:
    raise SystemExit("BOT_TOKEN မထည့်ရသေးဘူး")
API = f"https://api.telegram.org/bot{TOKEN}"

# Render free Web Service: port ဖွင့်ထားမှ run နေတယ်လို့ သိတယ်
class Health(BaseHTTPRequestHandler):
    def do_GET(self):
        self.send_response(200); self.end_headers(); self.wfile.write(b"Music Bot OK")
    def log_message(self, *a):
        pass

threading.Thread(
    target=lambda: HTTPServer(("0.0.0.0", int(os.environ.get("PORT", "10000"))), Health).serve_forever(),
    daemon=True,
).start()

def call(method, data=None, files=None):
    if files:
        import uuid
        boundary = uuid.uuid4().hex; body = b""
        for k, v in (data or {}).items():
            body += f"--{boundary}\r\nContent-Disposition: form-data; name=\"{k}\"\r\n\r\n{v}\r\n".encode()
        for k, path in files.items():
            body += f"--{boundary}\r\nContent-Disposition: form-data; name=\"{k}\"; filename=\"{pathlib.Path(path).name}\"\r\nContent-Type: audio/mpeg\r\n\r\n".encode() + pathlib.Path(path).read_bytes() + b"\r\n"
        body += f"--{boundary}--\r\n".encode()
        req = urllib.request.Request(f"{API}/{method}", data=body,
                                     headers={"Content-Type": f"multipart/form-data; boundary={boundary}"})
    else:
        req = urllib.request.Request(f"{API}/{method}", data=urllib.parse.urlencode(data or {}).encode())
    with urllib.request.urlopen(req, timeout=120) as r:
        return json.load(r)

def send(chat, text):
    call("sendMessage", {"chat_id": chat, "text": text})

def handle(msg):
    chat = msg["chat"]["id"]; text = (msg.get("text") or "").strip()
    if text.startswith("/start") or text.startswith("/help"):
        send(chat, "မင်္ဂလာပါ၊ Music Bot ပါ။\n/play သီချင်းနာမည် လို့ ပို့ပေးပါ။"); return
    if text.startswith("/play"):
        q = text.split(None, 1)[1].strip() if len(text.split(None, 1)) > 1 else ""
        if not q:
            send(chat, "/play သီချင်းနာမည် လို့ ပို့ပေးပါ။"); return
        send(chat, f"🔎 ရှာနေတယ်: {q}")
        with tempfile.TemporaryDirectory() as d:
            out = os.path.join(d, "song.%(ext)s")
            # ffmpeg မလိုအောင် m4a audio ကို တိုက်ရိုက်ယူတယ် (Render free မှာ ffmpeg မပါဘူး)
            r = None; files = []
            for client in ["mweb", "web_safari", "tv", "android_vr", "web"]:
                r = subprocess.run(
                    ["yt-dlp", "--no-playlist", "--ignore-errors", "--js-runtimes", "node,deno",
                     "--extractor-args", f"youtube:player_client={client}",
                     "-f", "bestaudio[ext=m4a]/bestaudio/best[height<=360]/best",
                     "--max-filesize", "45M", "--max-downloads", "1", "--print", "%(title)s", "--no-simulate",
                     "-o", out, f"ytsearch5:{q}"],
                    capture_output=True, text=True, timeout=300)
                print(client, r.stderr[-500:], flush=True)
                files = [p for p in pathlib.Path(d).glob("song.*") if p.suffix != ".part"]
                if files:
                    break
            if not files:
                # YouTube ပိတ်ရင် SoundCloud ကနေ ရှာတယ်
                r = subprocess.run(
                    ["yt-dlp", "--no-playlist", "--ignore-errors",
                     "-f", "bestaudio/best", "--max-filesize", "45M", "--max-downloads", "1",
                     "--print", "%(title)s", "--no-simulate", "-o", out, f"scsearch5:{q}"],
                    capture_output=True, text=True, timeout=300)
                print("soundcloud", r.stderr[-500:], flush=True)
                files = [p for p in pathlib.Path(d).glob("song.*") if p.suffix != ".part"]
            if not files:
                send(chat, "ရှာမတွေ့ဘူး၊ တခြားနာမည်နဲ့ စမ်းကြည့်ပါ။"); return
            title = (r.stdout.strip().splitlines() or [q])[-1]
            # Telegram မှာ ဖွင့်ရအောင် mp3 ပြောင်းပြီး duration ထည့်တယ်
            mp3 = os.path.join(d, "final.mp3")
            subprocess.run(["ffmpeg", "-y", "-i", str(files[0]), "-vn", "-codec:a", "libmp3lame", "-b:a", "128k", mp3],
                           capture_output=True, timeout=300)
            audio = mp3 if os.path.exists(mp3) and os.path.getsize(mp3) > 0 else str(files[0])
            dur = 0
            try:
                p = subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration",
                                    "-of", "csv=p=0", audio], capture_output=True, text=True, timeout=60)
                dur = int(float(p.stdout.strip()))
            except Exception:
                pass
            call("sendAudio", {"chat_id": chat, "caption": title, "title": title[:64], "duration": dur},
                 files={"audio": audio})

offset = 0
print("Music Bot စပြီ", flush=True)
while True:
    try:
        res = call("getUpdates", {"offset": offset, "timeout": 30})
        for u in res.get("result", []):
            offset = u["update_id"] + 1
            if "message" in u:
                try:
                    handle(u["message"])
                except Exception as e:
                    print(e, flush=True)
    except Exception as e:
        print(e, flush=True)
        time.sleep(5)
