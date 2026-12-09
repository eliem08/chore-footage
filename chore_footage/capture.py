"""A capture page for one bounty: contributors record on their phone or laptop and get a file ready to submit.

`capture-page fold-laundry --out capture.html` writes one HTML file; host it or send it. It shows the task, the
pay, the length limits and a checklist (hands in view, good light, no faces), records with the device camera at
the bounty's resolution and frame rate, prefers MP4 so `submit` can read the clip's specs from the file, and
saves the recording on the device. Nothing is uploaded by the page: the page makes no network requests, and the
contributor submits the file afterwards.
"""

from __future__ import annotations

import html
import json

HEIGHT = {"480p": 480, "720p": 720, "1080p": 1080, "4k": 2160}

PAGE = r"""<!DOCTYPE html>
<html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">
<meta http-equiv="Content-Security-Policy" content="default-src 'none'; style-src 'unsafe-inline'; script-src 'unsafe-inline'; media-src blob: mediastream:; img-src data: blob:">
<title>Record: __TASK__</title><style>
body{margin:0;font:16px/1.5 system-ui,sans-serif;color:#1d232a;background:#fbfbf8}main{max-width:640px;margin:0 auto;padding:16px}
h1{font-size:20px;margin:4px 0}video{width:100%;background:#111;border-radius:8px;aspect-ratio:16/9}
.row{display:flex;gap:10px;flex-wrap:wrap;margin:10px 0}button{font:inherit;padding:10px 16px;border-radius:8px;border:0;background:#2f6f4f;color:#fff}
button:disabled{opacity:.5}.ghost{background:#e7ebe8;color:#1d232a}.mute{color:#5b6670;font-size:14px}.err{color:#a12c2c}
ul{padding-left:20px}#t{font-variant-numeric:tabular-nums;font-weight:700}</style></head><body><main>
<h1>__TASK__</h1><p class="mute">Bounty __ID__ - $__PAY__ per accepted minute - __MIN__ to __MAX__ seconds - __VIEW__ view</p>
<ul><li>Keep both hands in view most of the time.</li><li>Use good, even light.</li>
<li>No faces: point away from people, and do not film anyone who has not agreed.</li><li>Do the task naturally, start to finish.</li></ul>
<video id="v" playsinline muted></video>
<div class="row"><button id="cam">Turn on camera</button><button id="rec" disabled>Record</button>
<button id="stop" class="ghost" disabled>Stop</button><span id="t">0s</span></div>
<p id="msg" class="mute"></p>
<p class="mute">The recording stays on this device. Save it, then submit it for bounty __ID__.</p>
<script>
(() => {
  const want = __WANT__;
  const v = document.getElementById("v"), msg = document.getElementById("msg"), t = document.getElementById("t");
  const cam = document.getElementById("cam"), rec = document.getElementById("rec"), stop = document.getElementById("stop");
  let stream, recorder, chunks = [], started = 0, timer;
  const types = ["video/mp4;codecs=avc1", "video/mp4", "video/webm;codecs=vp9", "video/webm"];
  const type = (window.MediaRecorder && types.find((x) => MediaRecorder.isTypeSupported(x))) || "";
  cam.onclick = async () => {
    try {
      stream = await navigator.mediaDevices.getUserMedia({audio: false, video: {
        facingMode: want.view === "egocentric" ? "environment" : "user",
        height: {ideal: want.height}, frameRate: {ideal: want.fps}}});
    } catch (e) { msg.className = "err"; msg.textContent = "Camera not available: " + e.message; return; }
    v.srcObject = stream; await v.play();
    const s = stream.getVideoTracks()[0].getSettings();
    const short = Math.min(s.width || 0, s.height || 0);
    msg.className = short >= want.height * 0.98 && (s.frameRate || 0) >= want.fps - 1 ? "mute" : "err";
    msg.textContent = `Camera: ${s.width}x${s.height} at ${Math.round(s.frameRate || 0)} fps` +
      (msg.className === "err" ? ` (this bounty needs ${want.height}p at ${want.fps} fps)` : "") +
      (type.startsWith("video/mp4") ? "" : ". This browser records WebM: give the length, resolution and fps when you submit.");
    rec.disabled = false;
  };
  rec.onclick = () => {
    chunks = []; recorder = new MediaRecorder(stream, type ? {mimeType: type} : undefined);
    recorder.ondataavailable = (e) => e.data.size && chunks.push(e.data);
    recorder.onstop = save;
    recorder.start(1000); started = Date.now(); rec.disabled = true; stop.disabled = false;
    timer = setInterval(() => {
      const s = Math.floor((Date.now() - started) / 1000);
      t.textContent = s + "s" + (s < want.min ? ` (at least ${want.min}s)` : "");
      if (s >= want.max) stop.click();
    }, 250);
  };
  stop.onclick = () => { clearInterval(timer); recorder.stop(); stop.disabled = true; rec.disabled = false; };
  function save() {
    const secs = (Date.now() - started) / 1000;
    if (secs < want.min) { msg.className = "err"; msg.textContent = `Only ${Math.round(secs)}s: this bounty needs at least ${want.min}s.`; return; }
    const ext = (recorder.mimeType || type).includes("mp4") ? "mp4" : "webm";
    const a = document.createElement("a");
    a.href = URL.createObjectURL(new Blob(chunks, {type: recorder.mimeType || type}));
    a.download = `${want.id}-${new Date().toISOString().slice(0, 19).replace(/[:T]/g, "-")}.${ext}`;
    document.body.appendChild(a); a.click(); setTimeout(() => { URL.revokeObjectURL(a.href); a.remove(); }, 2000);
    msg.className = "mute"; msg.textContent = `Saved ${a.download} (${Math.round(secs)}s). Submit it for bounty ${want.id}.`;
  }
  window.captureSettings = () => ({want, type});
})();
</script></main></body></html>
"""


def page(b) -> str:
    want = {
        "id": b.bounty_id,
        "min": b.min_seconds,
        "max": b.max_seconds,
        "fps": b.min_fps,
        "height": HEIGHT.get(b.min_resolution, 1080),
        "view": b.view,
    }
    out = PAGE
    for k, v in {
        "__TASK__": html.escape(b.task),
        "__ID__": html.escape(b.bounty_id),
        "__PAY__": f"{b.pay_per_minute:.2f}",
        "__MIN__": str(b.min_seconds),
        "__MAX__": str(b.max_seconds),
        "__VIEW__": html.escape(b.view),
    }.items():
        out = out.replace(k, v)
    return out.replace("__WANT__", json.dumps(want).replace("<", "\\u003c"))
