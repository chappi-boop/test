from __future__ import annotations

from datetime import datetime
from html import escape
from http.server import BaseHTTPRequestHandler, HTTPServer
from urllib.parse import parse_qs
import subprocess

HOST = "0.0.0.0"
PORT = 5000

SERVER_OPTIONS = [
    "192.168.1.10",
    "192.168.1.20",
    "192.168.1.30",
]


def render_page(
    form_data: dict[str, str] | None = None,
    result: str = "",
    command_text: str = "",
) -> str:
    form_data = form_data or {}
    selected_server = form_data.get("server", "")
    custom_server = form_data.get("custom_server", "")
    scheduled_at = form_data.get("scheduled_at", "")
    batch_path = form_data.get("batch_path", "")

    options = ['<option value="">選択してください</option>']
    for server in SERVER_OPTIONS:
        selected = " selected" if selected_server == server else ""
        options.append(
            f'<option value="{escape(server)}"{selected}>{escape(server)}</option>'
        )

    custom_selected = " selected" if selected_server == "custom" else ""
    options.append(
        f'<option value="custom"{custom_selected}>その他（直接入力）</option>'
    )

    custom_hidden_class = "" if selected_server == "custom" else "hidden"
    result_html = ""
    if result:
        result_html = f"""
        <div class="result">
            <strong>実行結果:</strong>
            <div>{escape(result)}</div>
            {f'<div class="cmd">{escape(command_text)}</div>' if command_text else ''}
        </div>
        """

    return f"""<!doctype html>
<html lang="ja">
  <head>
    <meta charset="UTF-8" />
    <meta name="viewport" content="width=device-width, initial-scale=1.0" />
    <title>バッチ起動スケジュール作成</title>
    <style>
      body {{ font-family: Arial, sans-serif; max-width: 760px; margin: 24px auto; line-height: 1.6; }}
      .panel {{ border: 1px solid #d3d3d3; border-radius: 8px; padding: 18px; }}
      .row {{ margin-bottom: 12px; }}
      label {{ font-weight: bold; display: block; }}
      select, input, button {{ width: 100%; box-sizing: border-box; padding: 8px; margin-top: 4px; }}
      button {{ background: #0050b3; color: white; border: none; border-radius: 4px; cursor: pointer; }}
      button:hover {{ background: #003c87; }}
      .result {{ margin-top: 18px; padding: 12px; border-radius: 6px; background: #f3f5f8; white-space: pre-wrap; }}
      .hidden {{ display: none; }}
      .cmd {{ margin-top: 10px; background: #111; color: #c8ffc8; padding: 10px; border-radius: 6px; font-family: Consolas, monospace; }}
    </style>
  </head>
  <body>
    <h1>バッチ起動スケジュール作成</h1>
    <div class="panel">
      <form method="post" action="/schedule">
        <div class="row">
          <label for="server">サーバー選択（IPアドレス）</label>
          <select id="server" name="server" onchange="toggleCustomServer()" required>
            {''.join(options)}
          </select>
        </div>

        <div class="row {custom_hidden_class}" id="customServerRow">
          <label for="custom_server">カスタムIPアドレス</label>
          <input id="custom_server" name="custom_server" type="text" placeholder="例: 10.0.0.55" value="{escape(custom_server)}" />
        </div>

        <div class="row">
          <label for="scheduled_at">起動日時選択</label>
          <input id="scheduled_at" name="scheduled_at" type="datetime-local" required value="{escape(scheduled_at)}" />
        </div>

        <div class="row">
          <label for="batch_path">起動バッチパス</label>
          <input id="batch_path" name="batch_path" type="text" placeholder="例: C:\\scripts\\nightly.bat" required value="{escape(batch_path)}" />
        </div>

        <button type="submit">実行</button>
      </form>
      {result_html}
    </div>

    <script>
      function toggleCustomServer() {{
        const serverSelect = document.getElementById("server");
        const customRow = document.getElementById("customServerRow");
        if (serverSelect.value === "custom") customRow.classList.remove("hidden");
        else customRow.classList.add("hidden");
      }}
    </script>
  </body>
</html>"""


def build_result(form_data: dict[str, str]) -> tuple[str, str]:
    selected_server = form_data.get("server", "").strip()
    custom_server = form_data.get("custom_server", "").strip()
    server = custom_server if selected_server == "custom" else selected_server

    scheduled_at = form_data.get("scheduled_at", "").strip()
    batch_path = form_data.get("batch_path", "").strip()

    if not server or not scheduled_at or not batch_path:
        return "エラー: サーバー、起動日時、起動バッチパスをすべて入力してください。", ""

    try:
        dt = datetime.strptime(scheduled_at, "%Y-%m-%dT%H:%M")
    except ValueError:
        return "エラー: 起動日時の形式が正しくありません。", ""

    task_name = f"RemoteBatch_{dt.strftime('%Y%m%d_%H%M')}"
    schtasks_args = [
        "schtasks",
        "/Create",
        "/S",
        server,
        "/SC",
        "ONCE",
        "/TN",
        task_name,
        "/TR",
        batch_path,
        "/ST",
        dt.strftime("%H:%M"),
        "/SD",
        dt.strftime("%m/%d/%Y"),
        "/F",
    ]
    command_text = " ".join(schtasks_args)

    try:
        completed = subprocess.run(
            schtasks_args,
            capture_output=True,
            text=True,
            check=False,
        )
        if completed.returncode == 0:
            return f"成功: タスクを作成しました。\n{completed.stdout.strip()}", command_text
        return (
            "失敗: タスク作成に失敗しました。\n"
            f"終了コード: {completed.returncode}\n"
            f"{completed.stderr.strip() or completed.stdout.strip()}",
            command_text,
        )
    except FileNotFoundError:
        return (
            "実行不可: この環境では schtasks コマンドが見つかりません。Windows 環境で実行してください。",
            command_text,
        )
    except Exception as exc:  # pragma: no cover
        return f"予期しないエラーが発生しました: {exc}", command_text


class AppHandler(BaseHTTPRequestHandler):
    def do_GET(self) -> None:  # noqa: N802
        if self.path != "/":
            self.send_error(404)
            return
        body = render_page().encode("utf-8")
        self.send_response(200)
        self.send_header("Content-Type", "text/html; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def do_POST(self) -> None:  # noqa: N802
        if self.path != "/schedule":
            self.send_error(404)
            return

        content_len = int(self.headers.get("Content-Length", "0"))
        raw_data = self.rfile.read(content_len).decode("utf-8")
        parsed = parse_qs(raw_data)
        form_data = {key: values[0] for key, values in parsed.items()}

        result, command_text = build_result(form_data)
        body = render_page(form_data=form_data, result=result, command_text=command_text).encode(
            "utf-8"
        )

        self.send_response(200)
        self.send_header("Content-Type", "text/html; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)


def run() -> None:
    server = HTTPServer((HOST, PORT), AppHandler)
    print(f"Server running at http://{HOST}:{PORT}")
    server.serve_forever()


if __name__ == "__main__":
    run()
