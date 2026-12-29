import os, json, subprocess, urllib.request, urllib.parse, tempfile, pathlib, threading, time, asyncio, shutil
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

_ck=os.environ.get("YT_COOKIES","")
if _ck:
    pathlib.Path("/tmp/cookies.txt").write_text(_ck)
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
            body += f"--{boundary}\r\nContent-Disposition: form-data; name=\"{k}\"; filename=\"{pathlib.Path(path).name}\"\r\nContent-Type: {"image/png" if str(path).endswith(".png") else "audio/mpeg"}\r\n\r\n".encode() + pathlib.Path(path).read_bytes() + b"\r\n"
        body += f"--{boundary}--\r\n".encode()
        req = urllib.request.Request(f"{API}/{method}", data=body,
                                     headers={"Content-Type": f"multipart/form-data; boundary={boundary}"})
    else:
        req = urllib.request.Request(f"{API}/{method}", data=urllib.parse.urlencode(data or {}).encode())
    with urllib.request.urlopen(req, timeout=120) as r:
        return json.load(r)


# ---- Voice Chat assistants (multiple accounts) ----
ASSISTANTS=[]; CHAT_ASST={}
QUEUES={}; CURRENT={}; HISTORY={}; PAUSED=set(); LOOP=set()
BUTTONS=json.dumps({'inline_keyboard':[[{'text':'⏮','callback_data':'prev'},{'text':'⏸','callback_data':'pause'},{'text':'▶️','callback_data':'resume'},{'text':'🔁','callback_data':'loop'},{'text':'⏭','callback_data':'skip'},{'text':'⏹','callback_data':'stop'}]]})
def register_assistant(loop,user,calls):
    a={"loop":loop,"user":user,"calls":calls,"busy":None,"groups":set()}
    from pytgcalls.types import StreamEnded
    @calls.on_update()
    async def _ended(_, update):
        if isinstance(update, StreamEnded):
            threading.Thread(target=play_next, args=(update.chat_id,), daemon=True).start()
    ASSISTANTS.append(a); return a
def vc_start(session):
    api_id=os.environ.get("API_ID","").strip(); api_hash=os.environ.get("API_HASH","").strip()
    if not (api_id and api_hash and session): return
    from telethon import TelegramClient
    from telethon.sessions import StringSession
    from pytgcalls import PyTgCalls
    loop=asyncio.new_event_loop(); asyncio.set_event_loop(loop)
    user=TelegramClient(StringSession(session),int(api_id),api_hash)
    calls=PyTgCalls(user); register_assistant(loop,user,calls)
    async def run():
        await asyncio.sleep(10)
        await user.connect(); await user.get_dialogs(); await calls.start()
        print("VC assistant စပြီ",len(ASSISTANTS),flush=True); await asyncio.Event().wait()
    loop.run_until_complete(run())
for _k in ["SESSION_STRING","SESSION_STRING_2","SESSION_STRING_3","SESSION_STRING_4","SESSION_STRING_5"]:
    _v=os.environ.get(_k,"").strip()
    if _v: threading.Thread(target=vc_start,args=(_v,),daemon=True).start()
def pick(chat):
    a=CHAT_ASST.get(chat)
    if a: return a
    free=[a for a in ASSISTANTS if a["busy"] is None]
    free.sort(key=lambda a: chat not in a["groups"])
    if free:
        a=free[0]; a["busy"]=chat; CHAT_ASST[chat]=a; return a
    return None
def vc_play(chat,path,username=None,invite=None):
    a=pick(chat)
    if not a: raise RuntimeError("assistant အကောင့်အားလုံး အလုပ်များနေတယ်")
    from pytgcalls.types import MediaStream
    from pytgcalls.types.stream import AudioQuality
    async def go():
        try: await a["user"].get_entity(chat)
        except Exception:
            if username:
                from telethon.tl.functions.channels import JoinChannelRequest
                await a["user"](JoinChannelRequest(username))
            elif invite:
                from telethon.tl.functions.messages import ImportChatInviteRequest
                await a["user"](ImportChatInviteRequest(invite.rstrip("/").split("/")[-1].lstrip("+")))
        await a["calls"].play(chat,MediaStream(path,audio_parameters=AudioQuality.HIGH,video_flags=MediaStream.Flags.IGNORE))
    asyncio.run_coroutine_threadsafe(go(),a["loop"]).result(timeout=60); a["groups"].add(chat); return True
def vc_action(chat,action):
    a=CHAT_ASST.get(chat) or (ASSISTANTS[0] if ASSISTANTS else None)
    if not a: return False
    async def go():
        if action=="stop": await a["calls"].leave_call(chat)
        elif action=="pause": await a["calls"].pause(chat)
        elif action=="resume": await a["calls"].resume(chat)
    asyncio.run_coroutine_threadsafe(go(),a["loop"]).result(timeout=60)
    if action=="stop": a["busy"]=None; CHAT_ASST.pop(chat,None)
    return True

def play_next(chat):
    if chat in LOOP and chat in CURRENT:
        title,path,username,invite=CURRENT[chat]
        try: vc_play(chat,path,username,invite)
        except Exception: pass
        return
    cur=CURRENT.pop(chat,None)
    if cur: HISTORY.setdefault(chat,[]).append(cur)
    q=QUEUES.get(chat) or []
    if not q:
        try: vc_action(chat,"stop")
        except Exception: pass
        return
    title,path,username,invite=q.pop(0); CURRENT[chat]=(title,path,username,invite)
    try:
        vc_play(chat,path,username,invite)
        call("sendMessage",{"chat_id":chat,"text":f"▶️ VC မှာ ဖွင့်နေပြီ: {title}","reply_markup":BUTTONS})
    except Exception as e: print("next",e,flush=True)

def handle_callback(cb):
    chat=cb["message"]["chat"]["id"]; data=cb.get("data","")
    try: call("answerCallbackQuery",{"callback_query_id":cb["id"]})
    except Exception: pass
    try:
        if data=="skip": play_next(chat)
        elif data=="stop":
            QUEUES[chat]=[]; CURRENT.pop(chat,None); vc_action(chat,"stop"); send(chat,"⏹ ရပ်ပြီ။")
        elif data=="prev":
            h=HISTORY.get(chat) or []
            if h:
                title,path,username,invite=h.pop(); CURRENT[chat]=(title,path,username,invite)
                vc_play(chat,path,username,invite)
                call("sendMessage",{"chat_id":chat,"text":f"⏮ {title}","reply_markup":BUTTONS})
        elif data=="loop":
            LOOP.symmetric_difference_update({chat}); send(chat,"🔁 Loop ဖွင့်ပြီ။" if chat in LOOP else "🔁 Loop ပိတ်ပြီ။")
        elif data in ("pause","resume"):
            vc_action(chat,data); send(chat,"⏸ ခဏရပ်ပြီ။" if data=="pause" else "▶️ ပြန်ဖွင့်ပြီ။")
    except Exception as e: print("cb",e,flush=True)

def vc_qr_setup(chat,slot=1):
    """Private chat: QR scan နဲ့ assistant login, session string ထုတ်ပေးတယ်"""
    api_id = os.environ.get("API_ID","").strip(); api_hash = os.environ.get("API_HASH","").strip()
    if not (api_id and api_hash):
        send(chat, "API_ID / API_HASH အရင်ထည့်ပါ။"); return
    def work():
        try:
            from telethon import TelegramClient
            from telethon.sessions import StringSession
            from pytgcalls import PyTgCalls
            import qrcode
            loop = asyncio.new_event_loop(); asyncio.set_event_loop(loop)
            async def go():
                user = TelegramClient(StringSession(), int(api_id), api_hash)
                await user.connect()
                qr = await user.qr_login()
                for i in range(3):
                    img = "/tmp/vc_qr.png"; qrcode.make(qr.url).save(img)
                    call("sendPhoto", {"chat_id": chat, "caption": "Settings > Devices > Link Desktop Device နဲ့ အခုချက်ချင်း scan ပါ။"},
                         files={"photo": img})
                    try:
                        await qr.wait(timeout=55); break
                    except Exception:
                        await qr.recreate()
                else:
                    raise TimeoutError("QR expired")
                session = user.session.save()
                await user.get_dialogs(); calls=PyTgCalls(user); register_assistant(loop,user,calls); await calls.start()
                key="SESSION_STRING" if slot==1 else f"SESSION_STRING_{slot}"; send(chat, f"✅ VC assistant {slot} ဝင်ပြီ။ အောက်က စာကို Railway Variables မှာ {key} အနေနဲ့ သိမ်းပါ၊ ဘယ်သူ့ကိုမှ မပို့ပါနဲ့။")
                send(chat, session)
                await asyncio.Event().wait()
            loop.run_until_complete(go())
        except Exception as e:
            print("qr", e, flush=True)
            try: send(chat, "QR login မရသေးဘူး၊ /vcsetup ပြန်နှိပ်ပါ။")
            except Exception: pass
    threading.Thread(target=work, daemon=True).start()

def send(chat, text):
    call("sendMessage", {"chat_id": chat, "text": text})

def handle(msg):
    chat = msg["chat"]["id"]; text = (msg.get("text") or "").strip()
    if text.startswith("/start") or text.startswith("/help"):
        send(chat, "မင်္ဂလာပါ၊ Music Bot ပါ။\n/play သီချင်းနာမည် လို့ ပို့ပေးပါ။"); return
    if text.split("@")[0].startswith("/vcsetup"):
        if msg["chat"].get("type") == "private":
            suf=text.split("@")[0][8:]; vc_qr_setup(chat,int(suf) if suf.isdigit() else 1)
        else:
            send(chat, "Bot chat ထဲမှာ /vcsetup ပို့ပါ။")
        return
    if text.split("@")[0] in ("/stop", "/pause", "/resume"):
        try:
            ok = vc_action(chat, text.split("@")[0][1:])
            send(chat, "ရပြီရှင့်။" if ok else "VC မပြင်ရသေးဘူး။")
        except Exception as e:
            print(e, flush=True); send(chat, "VC မှာ မလုပ်နိုင်သေးဘူး။")
        return
    if text.startswith("/play"):
        q = text.split(None, 1)[1].strip() if len(text.split(None, 1)) > 1 else ""
        if not q:
            send(chat, "/play သီချင်းနာမည် လို့ ပို့ပေးပါ။"); return
        send(chat, f"🔎 ရှာနေတယ်: {q}")
        with tempfile.TemporaryDirectory() as d:
            out = os.path.join(d, "song.%(ext)s")
            # ffmpeg မလိုအောင် m4a audio ကို တိုက်ရိုက်ယူတယ် (Render free မှာ ffmpeg မပါဘူး)
            r = None; files = []
            for client in ["tv","android_vr","mweb"]:
                r = subprocess.run(
                    ["yt-dlp", "--no-playlist", "--ignore-errors", "--socket-timeout", "10", "--retries", "1", "--js-runtimes", "node,deno",
                     "--extractor-args", f"youtube:player_client={client}", "--extractor-args", "youtubepot-bgutilhttp:base_url=http://127.0.0.1:4416", *(["--cookies","/tmp/cookies.txt"] if os.path.exists("/tmp/cookies.txt") else []),
                     "-f", "bestaudio[ext=m4a]/bestaudio/best[height<=360]/best",
                     "--max-filesize", "45M", "--max-downloads", "1", "--print", "%(title)s", "--no-simulate",
                     "-o", out, f"ytsearch1:{q}"],
                    capture_output=True, text=True, timeout=300)
                print(client, r.stderr[-500:], flush=True)
                files = [p for p in pathlib.Path(d).glob("song.*") if p.suffix != ".part"]
                if files:
                    break
            if False:
                # YouTube ပိတ်ရင် SoundCloud ကနေ နာမည်အကိုက်ဆုံး ရှာတယ်
                eng=" ".join(w for w in q.split() if all(ord(c)<128 for c in w))
                targets = [] + ([f"scsearch10:{eng}"] if eng and eng!=q else [])
                try:
                    s = subprocess.run(["yt-dlp", "--flat-playlist", "-J", f"scsearch10:{q}"],
                                       capture_output=True, text=True, timeout=120)
                    entries = json.loads(s.stdout).get("entries", [])
                    words = [w for w in q.lower().split() if len(w) > 2]
                    def score(e):
                        t = ((e.get("title") or "") + " " + (e.get("uploader") or "")).lower()
                        dur = e.get("duration") or 0
                        return (sum(1 for w in words if w in t),
                                1 if 120 <= dur <= 420 else 0,
                                e.get("view_count") or 0)
                    entries = [e for e in entries if e.get("url") or e.get("webpage_url")]
                    if entries:
                        entries.sort(key=score, reverse=True)
                        targets = [(e.get("webpage_url") or e.get("url")) for e in entries[:5]]
                except Exception as e:
                    print("sc search", e, flush=True)
                for target in targets:
                    r = subprocess.run(
                        ["yt-dlp", "--no-playlist", "--ignore-errors",
                         "-f", "bestaudio/best", "--max-filesize", "45M", "--max-downloads", "1",
                         "--print", "%(title)s", "--no-simulate", "-o", out, target],
                        capture_output=True, text=True, timeout=300)
                    print("soundcloud", r.stderr[-500:], flush=True)
                    files = [p for p in pathlib.Path(d).glob("song.*") if p.suffix != ".part" and p.stat().st_size > 100000]
                    if files:
                        break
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
            if msg["chat"].get("type") in ("group", "supergroup"):
                vc_file = f"/tmp/vc_{chat}_{int(time.time()*1000)}.mp3"; shutil.copy(audio, vc_file)
                try:
                    invite = None
                    try: invite = call("exportChatInviteLink", {"chat_id": chat})["result"]
                    except Exception: pass
                    item=(title,vc_file,msg["chat"].get("username"),invite)
                    if chat in CURRENT:
                        QUEUES.setdefault(chat,[]).append(item)
                        call("sendMessage",{"chat_id":chat,"text":f"➕ Queue #{len(QUEUES[chat])}: {title}","reply_markup":BUTTONS}); return
                    if vc_play(chat, vc_file, msg["chat"].get("username"), invite):
                        CURRENT[chat]=item
                        call("sendMessage",{"chat_id":chat,"text":f"▶️ VC မှာ ဖွင့်နေပြီ: {title}","reply_markup":BUTTONS}); return
                except Exception as e:
                    print("vc", e, flush=True)
                    send(chat, "VC ဖွင့်မရသေးဘူး၊ VC အရင်စထားပါ။ Mp3 ပို့ပေးမယ်။")
            call("sendAudio", {"chat_id": chat, "caption": title, "title": title[:64], "duration": dur},
                 files={"audio": audio})

offset = 0
print("Music Bot စပြီ", flush=True)
while True:
    try:
        res = call("getUpdates", {"offset": offset, "timeout": 30, "allowed_updates": json.dumps(["message","callback_query","chat_join_request"])})
        for u in res.get("result", []):
            offset = u["update_id"] + 1
            if "chat_join_request" in u:
                jr=u["chat_join_request"]
                try: call("approveChatJoinRequest",{"chat_id":jr["chat"]["id"],"user_id":jr["from"]["id"]})
                except Exception as e: print("approve",e,flush=True)
            if "callback_query" in u:
                threading.Thread(target=handle_callback,args=(u["callback_query"],),daemon=True).start()
            if "message" in u:
                try:
                    handle(u["message"])
                except Exception as e:
                    print(e, flush=True)
    except Exception as e:
        print(e, flush=True)
        time.sleep(5)
