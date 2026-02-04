from __future__ import annotations

import time

from fastapi import APIRouter
from fastapi.responses import HTMLResponse

router = APIRouter()


@router.get("/viewer", response_class=HTMLResponse)
def viewer() -> str:
    cache_bust = str(int(time.time()))
    return f"""<!doctype html>
<html lang="en">
  <head>
    <meta charset="utf-8" />
    <meta name="viewport" content="width=device-width, initial-scale=1" />
    <title>GPR Viewer</title>
    <style>
      :root {{
        color-scheme: dark;
      }}
      body {{
        margin: 0;
        font-family: ui-sans-serif, system-ui, -apple-system, Segoe UI, Roboto, Helvetica, Arial;
        background: #0b1220;
        color: #e5e7eb;
      }}
      .wrap {{
        max-width: 1100px;
        margin: 0 auto;
        padding: 18px;
      }}
      .row {{
        display: flex;
        gap: 12px;
        flex-wrap: wrap;
        align-items: center;
      }}
      .card {{
        background: #0f1a32;
        border: 1px solid rgba(255,255,255,0.08);
        border-radius: 12px;
        padding: 12px;
      }}
      button {{
        background: #111827;
        color: #e5e7eb;
        border: 1px solid rgba(255,255,255,0.12);
        border-radius: 10px;
        padding: 10px 12px;
        cursor: pointer;
      }}
      button:hover {{
        border-color: rgba(255,255,255,0.25);
      }}
      .muted {{
        color: #9ca3af;
        font-size: 12px;
      }}
      canvas {{
        width: 100%;
        height: 520px;
        display: block;
      }}
      code {{
        background: rgba(255,255,255,0.06);
        padding: 2px 6px;
        border-radius: 6px;
      }}
    </style>
  </head>
  <body>
    <div class="wrap">
      <div class="row" style="justify-content: space-between;">
        <div>
          <div style="font-size: 18px; font-weight: 600;">Ground Penetrating Radar – Viewer</div>
          <div class="muted">Polls <code>/api/v1/debug/frame/latest</code> (non-drain).</div>
        </div>
        <div class="row">
          <button id="btn-on">POWER ON (FFFF_FF01)</button>
          <button id="btn-off">POWER OFF (FFFF_FF00)</button>
        </div>
      </div>

      <div class="row" style="margin-top: 12px;">
        <div class="card" style="flex: 1 1 360px;">
          <div id="status">Waiting for data...</div>
          <div class="muted" id="aux"></div>
        </div>
        <div class="card" style="flex: 0 0 260px;">
          <div class="muted">Display</div>
          <div class="row" style="margin-top: 8px;">
            <label class="muted">Max points</label>
            <input id="maxPoints" type="number" min="200" max="20000" value="3000"
              style="width: 110px; background:#0b1220; color:#e5e7eb; border:1px solid rgba(255,255,255,0.12); border-radius:10px; padding:8px 10px;" />
          </div>
          <div class="row" style="margin-top: 8px;">
            <label class="muted">Poll (ms)</label>
            <input id="pollMs" type="number" min="50" max="2000" value="200"
              style="width: 110px; background:#0b1220; color:#e5e7eb; border:1px solid rgba(255,255,255,0.12); border-radius:10px; padding:8px 10px;" />
            <button id="btn-apply">Apply</button>
          </div>
        </div>
      </div>

      <div class="card" style="margin-top: 12px;">
        <canvas id="plot" width="1100" height="520"></canvas>
      </div>
    </div>

    <script>
      const statusEl = document.getElementById("status");
      const auxEl = document.getElementById("aux");
      const canvas = document.getElementById("plot");
      const ctx = canvas.getContext("2d");

      function resizeCanvasToCssPixels() {{
        const dpr = window.devicePixelRatio || 1;
        const rect = canvas.getBoundingClientRect();
        canvas.width = Math.max(1, Math.floor(rect.width * dpr));
        canvas.height = Math.max(1, Math.floor(rect.height * dpr));
        ctx.setTransform(dpr, 0, 0, dpr, 0, 0);
      }}
      window.addEventListener("resize", () => {{ resizeCanvasToCssPixels(); }});
      resizeCanvasToCssPixels();

      function drawLine(samples) {{
        const w = canvas.getBoundingClientRect().width;
        const h = canvas.getBoundingClientRect().height;
        ctx.clearRect(0, 0, w, h);
        ctx.fillStyle = "#0b1220";
        ctx.fillRect(0, 0, w, h);

        // axes
        ctx.strokeStyle = "rgba(255,255,255,0.10)";
        ctx.lineWidth = 1;
        ctx.beginPath();
        ctx.moveTo(40, 10); ctx.lineTo(40, h - 30);
        ctx.lineTo(w - 10, h - 30);
        ctx.stroke();

        if (!samples || samples.length === 0) return;

        // scale: fixed int12 range [-2048, 2047]
        const yMin = -2048, yMax = 2047;
        const plotLeft = 40, plotRight = w - 10, plotTop = 10, plotBottom = h - 30;
        const plotW = plotRight - plotLeft;
        const plotH = plotBottom - plotTop;

        ctx.strokeStyle = "#60a5fa";
        ctx.lineWidth = 1.2;
        ctx.beginPath();
        for (let i = 0; i < samples.length; i++) {{
          const x = plotLeft + (i / (samples.length - 1)) * plotW;
          const v = samples[i];
          const y = plotTop + (1 - (v - yMin) / (yMax - yMin)) * plotH;
          if (i === 0) ctx.moveTo(x, y); else ctx.lineTo(x, y);
        }}
        ctx.stroke();
      }}

      function downsample(samples, maxPoints) {{
        if (!samples) return [];
        if (samples.length <= maxPoints) return samples;
        const step = Math.ceil(samples.length / maxPoints);
        const out = [];
        for (let i = 0; i < samples.length; i += step) out.push(samples[i]);
        return out;
      }}

      async function postPower(state) {{
        try {{
          await fetch("/api/v1/fpga/power", {{
            method: "POST",
            headers: {{ "Content-Type": "application/json" }},
            body: JSON.stringify({{ state }}),
          }});
        }} catch (e) {{
          console.error(e);
        }}
      }}
      document.getElementById("btn-on").onclick = () => postPower("on");
      document.getElementById("btn-off").onclick = () => postPower("off");

      let pollTimer = null;
      async function pollOnce() {{
        const maxPoints = parseInt(document.getElementById("maxPoints").value || "3000", 10);
        try {{
          const resp = await fetch("/api/v1/debug/frame/latest?max_samples=200000&_={cache_bust}");
          const data = await resp.json();
          if (!data.available) {{
            statusEl.textContent = "Waiting for data...";
            drawLine([]);
            return;
          }}
          const id = data.capture_id;
          const ts = data.ts;
          const count = data.echo.count;
          const shown = data.echo.samples.length;
          statusEl.textContent = `capture_id=${{id}} ts=${{ts.toFixed(3)}} echo_count=${{count}} (showing ${{shown}})`;
          const gps = data.aux.gps;
          const wheel = data.aux.wheel;
          auxEl.textContent =
            `GPS lat_e7=${{gps.lat_e7}} lon_e7=${{gps.lon_e7}} alt_mm=${{gps.alt_mm}} fix=${{gps.fix_type}} sat=${{gps.sat_cnt}} | ` +
            `WHEEL ticks_total=${{wheel.ticks_total}} ticks_delta=${{wheel.ticks_delta}}`;
          drawLine(downsample(data.echo.samples, maxPoints));
        }} catch (e) {{
          statusEl.textContent = "Viewer error (see console).";
          console.error(e);
        }}
      }}

      function startPolling() {{
        const pollMs = Math.max(50, Math.min(2000, parseInt(document.getElementById("pollMs").value || "200", 10)));
        if (pollTimer) clearInterval(pollTimer);
        pollTimer = setInterval(pollOnce, pollMs);
        pollOnce();
      }}
      document.getElementById("btn-apply").onclick = startPolling;
      startPolling();
    </script>
  </body>
</html>"""

