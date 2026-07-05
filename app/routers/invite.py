"""
Публичные эндпоинты для инвайт-ссылок.
GET /invite/{yandex_uid}?name=Аня — HTML-страница для тех у кого нет приложения.
  Если приложение установлено, Android Intent Filter откроет его напрямую.
"""

from fastapi import APIRouter
from fastapi.responses import HTMLResponse

router = APIRouter(tags=["invite"])


@router.get("/invite/{yandex_uid}", response_class=HTMLResponse)
async def invite_page(yandex_uid: str, name: str | None = None):
    display = name or "Друг"
    safe_name = display.replace("<", "&lt;").replace(">", "&gt;")

    html = f"""<!DOCTYPE html>
<html lang="ru">
<head>
  <meta charset="utf-8" />
  <meta name="viewport" content="width=device-width, initial-scale=1" />
  <title>{safe_name} зовёт тебя в my friends</title>
  <style>
    * {{ box-sizing: border-box; margin: 0; padding: 0; }}
    body {{
      min-height: 100vh;
      display: flex;
      align-items: center;
      justify-content: center;
      background: #070E1C;
      font-family: -apple-system, 'Segoe UI', sans-serif;
      color: #E9EDF4;
      padding: 24px;
    }}
    .card {{
      max-width: 380px;
      width: 100%;
      background: #101219;
      border: 1px solid rgba(255,255,255,.08);
      border-radius: 24px;
      padding: 36px 28px;
      text-align: center;
    }}
    .star {{ font-size: 36px; margin-bottom: 18px; }}
    h1 {{ font-size: 22px; font-weight: 700; margin-bottom: 10px; }}
    p  {{ font-size: 15px; color: rgba(233,237,244,.6); line-height: 1.5; margin-bottom: 28px; }}
    .btn {{
      display: inline-block;
      padding: 14px 32px;
      border-radius: 14px;
      background: #5B8CFF;
      color: #000;
      font-weight: 700;
      font-size: 16px;
      text-decoration: none;
      transition: opacity .15s;
    }}
    .btn:active {{ opacity: .8; }}
    .hint {{ margin-top: 18px; font-size: 12px; color: rgba(233,237,244,.35); }}
  </style>
</head>
<body>
  <div class="card">
    <div class="star">✦</div>
    <h1>{safe_name} зовёт тебя<br>в my friends</h1>
    <p>Следите за музыкой друзей в реальном времени прямо с главного экрана.</p>
    <a class="btn"
       href="https://ym-widget-server-production.up.railway.app/invite/{yandex_uid}{'?name=' + name if name else ''}">
      Открыть приложение
    </a>
    <div class="hint">Если приложение не открылось — установи его и попроси {safe_name} прислать ссылку снова.</div>
  </div>
</body>
</html>"""
    return HTMLResponse(content=html)
