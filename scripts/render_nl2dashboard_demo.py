"""Capture screenshots locally and render a captioned three-minute NL2Dashboard demo."""

from __future__ import annotations

import argparse
import base64
import json
import os
import re
import subprocess
import tempfile
import urllib.parse
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path

import cv2
import numpy as np
from PIL import Image, ImageDraw, ImageFont

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "artifacts" / "demo"
TEMP = Path(os.environ.get("TEMP", tempfile.gettempdir())) / "nl2dashboard-video-review"
FRAMES = OUT / "frames"
WIDTH, HEIGHT, FPS = 1920, 1080, 24
FRAME_NAMES = (
    "project", "semantic", "clarification", "preview", "trace", "refined",
    "approval", "published", "viewer",
)

SCENES = [
    {
        "id": "opening", "title": "Câu hỏi kinh doanh không nên chờ nhiều ngày",
        "focus": "NL2Dashboard · DATA-16", "frame": None,
        "caption": "Một câu hỏi về doanh số có thể mất vài ngày mới thành dashboard. Nhóm phải chờ BI, làm rõ KPI, rà nguồn dữ liệu rồi kiểm tra quyền. Video này đi qua một luồng tạo dashboard có thể kiểm tra trước khi phát hành.",
    },
    {
        "id": "project", "title": "Bắt đầu trong workspace của dự án",
        "focus": "Dự án · nguồn dữ liệu · dashboard", "frame": "project",
        "caption": "Người dùng làm việc trong workspace riêng của project. Video dùng bộ dữ liệu bất động sản tổng hợp đã nạp sẵn, không kết nối nguồn doanh nghiệp thật. Các màn hình tiếp theo cho thấy cách Builder xem schema và thống nhất KPI trước khi tạo dashboard.",
    },
    {
        "id": "semantic", "title": "Xác nhận schema và cách tính KPI",
        "focus": "Schema · semantic mapping · lineage", "frame": "semantic",
        "caption": "Trước khi hỏi agent, Builder xem các bảng, quan hệ và định nghĩa chỉ số. Giá trị đặt mua khác tiền đã thu: một chỉ tính booking còn hiệu lực, một cộng thanh toán theo quý tiền về. Đây là điểm dễ tạo ra hai con số cùng mang tên doanh thu.",
    },
    {
        "id": "clarification", "title": "Yêu cầu mơ hồ được hỏi lại",
        "focus": "Không tự đoán định nghĩa doanh thu", "frame": "clarification",
        "caption": "Builder nhập doanh thu miền Bắc quý hai. Hệ thống chưa tự chọn metric, mà yêu cầu làm rõ giữa giá trị đặt mua và tiền đã thu. Người dùng có thể kiểm tra lựa chọn trước khi số liệu được tạo.",
    },
    {
        "id": "preview", "title": "Tạo preview có số liệu đối chiếu",
        "focus": "Tiền đã thu · Miền Bắc · Q2", "frame": "preview",
        "caption": "Sau khi chọn tiền đã thu, preview hiển thị một nghìn ba trăm triệu đồng. Biểu đồ, quý thanh toán và phạm vi khu vực được nêu cạnh nhau để người xem biết chính xác con số đang trả lời câu hỏi nào.",
    },
    {
        "id": "trace", "title": "Kiểm tra định nghĩa và SQL hiển thị",
        "focus": "Công thức KPI · SQL để kiểm tra · trace", "frame": "trace",
        "caption": "Trace trên màn hình hiện ghi không có bước nào nên chưa cho thấy pipeline chi tiết. Với PostgreSQL mẫu, backend kiểm tra schema trong transaction chỉ đọc, chạy EXPLAIN để ước lượng chi phí rồi mới chạy SELECT. Số liệu lấy từ PostgreSQL local.",
    },
    {
        "id": "refined", "title": "Tinh chỉnh rồi kiểm tra bản mới",
        "focus": "Hội thoại · phiên bản dashboard", "frame": "refined",
        "caption": "Builder yêu cầu đổi biểu đồ cột sang đường. Nhưng với một quý, biểu đồ chỉ có một điểm và chưa cho thấy xu hướng. Hệ thống tạo bản nháp v2 và giữ v1 trong lịch sử; bản mới cần được duyệt trước khi phát hành.",
    },
    {
        "id": "approval", "title": "Duyệt đúng phiên bản trước khi phát hành",
        "focus": "Metric · bộ lọc · quyền · cảnh báo", "frame": "approval",
        "caption": "Trước khi phát hành, hộp duyệt cho xem phiên bản, KPI, khu vực, quý, nguồn, đơn vị và công thức. Người duyệt rà lại các thông tin đó rồi xác nhận để Viewer nhận đúng bản đã xem.",
    },
    {
        "id": "published", "title": "Bản được duyệt có thể xem lại",
        "focus": "Trạng thái phát hành · lịch sử phiên bản", "frame": "published",
        "caption": "Workspace ghi nhận v2 đã phát hành cùng người duyệt. Bản này sẵn sàng cho Viewer; các phiên bản sau tiếp tục qua bước duyệt. Builder có thể xuất HTML của bản đang xem để chia sẻ độc lập.",
    },
    {
        "id": "viewer", "title": "Viewer chỉ nhận dữ liệu trong phạm vi",
        "focus": "Dashboard đã duyệt · phạm vi miền Bắc", "frame": "viewer",
        "caption": "Ở vai trò Viewer, giao diện chỉ đọc và ghi rõ phạm vi Miền Bắc. Bộ lọc khu vực chỉ có Miền Bắc; bản đã phát hành hiển thị một nghìn ba trăm triệu. Đây là policy mô phỏng trên dữ liệu fixture, chưa thay thế phân quyền production.",
    },
    {
        "id": "closing", "title": "Từ câu hỏi đến dashboard đáng tin",
        "focus": "Hiểu KPI · kiểm tra · có người duyệt",
        "frame": None,
        "caption": "Luồng này minh hoạ việc làm rõ semantic, xem công thức và SQL, tinh chỉnh dashboard rồi duyệt trước khi phát hành. Dữ liệu là tổng hợp, xử lý local xác định; bản thử chưa đo chất lượng LLM thật và chưa chứng minh bảo mật production.",
    },
]


def ffmpeg_exe() -> str:
    found = subprocess.run(
        [str(ROOT / ".venv" / "Scripts" / "python.exe"), "-c", "import imageio_ffmpeg; print(imageio_ffmpeg.get_ffmpeg_exe())"],
        capture_output=True, text=True, check=True,
    )
    return found.stdout.strip()


def capture_server(port: int) -> None:
    FRAMES.mkdir(parents=True, exist_ok=True)

    class Handler(BaseHTTPRequestHandler):
        def _cors(self) -> None:
            self.send_header("Access-Control-Allow-Origin", "*")
            self.send_header("Access-Control-Allow-Methods", "POST, OPTIONS")
            self.send_header("Access-Control-Allow-Headers", "Content-Type")

        def do_OPTIONS(self) -> None:
            self.send_response(204)
            self._cors()
            self.end_headers()

        def do_GET(self) -> None:
            match = re.fullmatch(r"/upload/([a-z]+)", self.path)
            if not match or match.group(1) not in FRAME_NAMES:
                self.send_error(404)
                return
            name = match.group(1)
            page = (
                "<!doctype html><html lang='vi'><meta charset='utf-8'><title>Lưu ảnh demo</title>"
                "<body style='font:16px Segoe UI,Arial;max-width:760px;margin:40px auto'>"
                f"<h1>Lưu ảnh {name}</h1><form method='post' action='/frame/{name}'>"
                "<label>Ảnh PNG mã hoá base64<textarea name='png' rows='12' style='width:100%'></textarea></label>"
                "<button>Lưu ảnh vào thư mục tạm</button></form></body></html>"
            ).encode("utf-8")
            self.send_response(200)
            self.send_header("Content-Type", "text/html; charset=utf-8")
            self.send_header("Content-Length", str(len(page)))
            self.end_headers()
            self.wfile.write(page)

        def do_POST(self) -> None:
            match = re.fullmatch(r"/frame/([a-z]+)", self.path)
            length = int(self.headers.get("Content-Length", "0"))
            if not match or match.group(1) not in FRAME_NAMES or not 0 < length <= 10_000_000:
                self.send_error(400, "Invalid frame name or size")
                return
            payload = self.rfile.read(length)
            if "application/x-www-form-urlencoded" in self.headers.get("Content-Type", ""):
                form = urllib.parse.parse_qs(payload.decode("ascii"), strict_parsing=True)
                try:
                    payload = base64.b64decode(form["png"][0], validate=True)
                except (KeyError, ValueError) as exc:
                    self.send_error(400, "Invalid base64 screenshot")
                    return
            image = cv2.imdecode(np.frombuffer(payload, dtype=np.uint8), cv2.IMREAD_COLOR)
            if image is None:
                self.send_error(415, "Expected a PNG screenshot")
                return
            path = FRAMES / f"{match.group(1)}.png"
            path.write_bytes(payload)
            body = json.dumps({"saved": path.name, "size": [image.shape[1], image.shape[0]]}).encode()
            self.send_response(200)
            self._cors()
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

        def log_message(self, _format: str, *_args: object) -> None:
            return

    print(f"Capture receiver listening at http://127.0.0.1:{port}/", flush=True)
    HTTPServer(("127.0.0.1", port), Handler).serve_forever()


def fonts() -> tuple[ImageFont.FreeTypeFont, ImageFont.FreeTypeFont, ImageFont.FreeTypeFont]:
    font_path = Path(os.environ.get("WINDIR", r"C:\Windows")) / "Fonts" / "segoeui.ttf"
    bold_path = Path(os.environ.get("WINDIR", r"C:\Windows")) / "Fonts" / "segoeuib.ttf"
    return (
        ImageFont.truetype(str(font_path), 31),
        ImageFont.truetype(str(font_path), 28),
        ImageFont.truetype(str(bold_path), 38),
    )


def wrap_text(draw: ImageDraw.ImageDraw, text: str, font: ImageFont.FreeTypeFont, max_width: int) -> list[str]:
    words = text.split()
    lines: list[str] = []
    line = ""
    for word in words:
        candidate = (line + " " + word).strip()
        if draw.textbbox((0, 0), candidate, font=font)[2] <= max_width:
            line = candidate
        else:
            if line:
                lines.append(line)
            line = word
    if line:
        lines.append(line)
    return lines


def make_slide(scene: dict, frame: Path | None, index: int, total: int) -> Image.Image:
    image = Image.new("RGB", (WIDTH, HEIGHT), "#eef3f9")
    draw = ImageDraw.Draw(image)
    regular, small, headline = fonts()
    navy, blue, muted = "#14243d", "#1767c8", "#60738b"
    draw.rectangle((0, 0, WIDTH, 98), fill=navy)
    draw.text((74, 27), "NL2Dashboard", font=headline, fill="white")
    draw.text((1580, 38), f"DATA-16  ·  REVIEW DEMO  ·  {index:02d}/{total:02d}", font=small, fill="#c6d8ef")
    draw.text((76, 119), scene["title"], font=headline, fill=navy)

    if frame:
        screenshot = Image.open(frame).convert("RGB")
        box = (72, 190, 1340, 910)
        max_w, max_h = box[2] - box[0], box[3] - box[1]
        scale = min(max_w / screenshot.width, max_h / screenshot.height)
        size = (round(screenshot.width * scale), round(screenshot.height * scale))
        screenshot = screenshot.resize(size, Image.Resampling.LANCZOS)
        x, y = box[0] + (max_w - size[0]) // 2, box[1] + (max_h - size[1]) // 2
        draw.rounded_rectangle((60, 178, 1352, 922), radius=18, fill="white", outline="#d6e1ee", width=2)
        image.paste(screenshot, (x, y))
    else:
        draw.rounded_rectangle((110, 205, 1810, 895), radius=28, fill=navy)
        draw.ellipse((1290, 230, 1710, 650), fill="#1c3d69")
        draw.ellipse((1390, 330, 1610, 550), fill=blue)
        draw.text((180, 310), "Từ câu hỏi KPI", font=headline, fill="#c9dbf1")
        draw.text((180, 380), "đến dashboard", font=ImageFont.truetype(str(Path(os.environ.get("WINDIR", r"C:\Windows")) / "Fonts" / "segoeuib.ttf"), 64), fill="white")
        draw.text((184, 500), "có thể kiểm tra trước khi phát hành", font=regular, fill="#c9dbf1")
        draw.rounded_rectangle((180, 625, 560, 697), radius=18, fill="#1c3d69")
        draw.text((212, 646), "DATA-16  ·  P-149", font=small, fill="white")

    # Side panel calls out one concrete observation from each screen.
    draw.rounded_rectangle((1380, 178, 1860, 922), radius=18, fill="white", outline="#d6e1ee", width=2)
    draw.text((1420, 224), "ĐIỂM CẦN NHÌN", font=small, fill=blue)
    focus_lines = wrap_text(draw, scene["focus"], regular, 390)
    for line_index, line in enumerate(focus_lines[:3]):
        draw.text((1420, 273 + line_index * 42), line, font=regular, fill=navy)
    callouts = {
        "opening": ["Chờ BI", "Định nghĩa KPI", "Phạm vi truy cập"],
        "project": ["Project cách ly dữ liệu", "Nguồn có chủ sở hữu", "Luồng tạo dashboard"],
        "semantic": ["Giá trị booking", "Tiền đã thu", "Công thức và lineage"],
        "clarification": ["Không đoán metric", "Hỏi lại để thống nhất", "Builder chọn định nghĩa"],
        "preview": ["1.300 triệu VND", "Miền Bắc · Q2", "Preview chờ duyệt"],
        "trace": ["Công thức KPI", "Truy vấn chỉ đọc", "Trace: 0 bước"],
        "refined": ["1 quý · 1 điểm", "Bản nháp v2", "Giữ v1 trong lịch sử"],
        "approval": ["KPI · vùng · quý", "Nguồn · đơn vị", "Duyệt đúng phiên bản"],
        "published": ["Bản phát hành", "Người duyệt", "Audit theo version"],
        "viewer": ["Chỉ đọc", "Phạm vi: Miền Bắc", "Policy mô phỏng"],
        "closing": ["Hiểu KPI", "Xem số liệu fixture", "LLM chưa được đánh giá"],
    }[scene["id"]]
    y = 396
    for callout in callouts:
        draw.ellipse((1420, y + 5, 1440, y + 25), fill=blue)
        draw.text((1462, y), callout, font=regular, fill=navy)
        y += 86

    draw.rectangle((0, 946, WIDTH, HEIGHT), fill=navy)
    caption_lines = wrap_text(draw, scene["caption"], regular, WIDTH - 180)
    caption_height = 40 * len(caption_lines)
    start_y = 946 + max(8, (HEIGHT - 946 - caption_height) // 2)
    for line in caption_lines[:3]:
        draw.text((90, start_y), line, font=regular, fill="white")
        start_y += 42
    return image


def timestamp(seconds: float) -> str:
    ms = round(seconds * 1000)
    hours, ms = divmod(ms, 3_600_000)
    minutes, ms = divmod(ms, 60_000)
    secs, ms = divmod(ms, 1000)
    return f"{hours:02d}:{minutes:02d}:{secs:02d},{ms:03d}"


def render() -> None:
    missing = [name for name in FRAME_NAMES if not (FRAMES / f"{name}.png").is_file()]
    if missing:
        raise SystemExit("Chưa chụp đủ màn hình: " + ", ".join(missing))
    OUT.mkdir(parents=True, exist_ok=True)
    work = Path(tempfile.mkdtemp(prefix="nl2dashboard-video-render-", dir=TEMP))
    ffmpeg = ffmpeg_exe()
    slide_paths: list[Path] = []
    srt_parts: list[str] = []
    script_parts = ["# Kịch bản/phụ đề video demo NL2Dashboard (3 phút)", "", "Thời lượng mục tiêu: 03:00 · Không lời đọc · Phụ đề tiếng Việt gắn trong video và tệp SRT.", ""]
    scene_slot = 180 / len(SCENES)
    for index, scene in enumerate(SCENES, 1):
        frame = FRAMES / f"{scene['frame']}.png" if scene["frame"] else None
        slide = make_slide(scene, frame, index, len(SCENES))
        slide_path = work / f"scene-{index:02d}.png"
        slide.save(slide_path, optimize=True)
        slide_paths.append(slide_path)
        start = scene_slot * (index - 1)
        end = min(180.0, scene_slot * index)
        srt_parts.append(f"{index}\n{timestamp(start)} --> {timestamp(end)}\n{scene['caption']}\n")
        script_parts.append(f"## {timestamp(start).replace(',', '.')} — {scene['title']}\n\n{scene['caption']}\n")
    (OUT / "nl2dashboard-demo-3min.srt").write_text("\n".join(srt_parts), encoding="utf-8-sig")
    (OUT / "nl2dashboard-demo-3min-script.md").write_text("\n".join(script_parts), encoding="utf-8")

    # Hold each screen for one caption segment; dissolve between scenes.
    inputs: list[str] = []
    transition = 0.45
    for index, path in enumerate(slide_paths):
        duration = scene_slot + transition if index < len(slide_paths) - 1 else scene_slot
        inputs.extend(["-loop", "1", "-framerate", str(FPS), "-t", f"{duration:.9f}", "-i", str(path)])
    filters: list[str] = []
    offset = scene_slot
    previous = "[0:v]"
    for index in range(1, len(slide_paths)):
        current = f"[{index}:v]"
        target = f"[x{index}]"
        filters.append(f"{previous}{current}xfade=transition=fade:duration={transition}:offset={offset * index:.6f}{target}")
        previous = target
    filter_complex = ";".join(filters)
    target = OUT / "nl2dashboard-demo-3min.mp4"
    cmd = [ffmpeg, "-y", *inputs, "-filter_complex", filter_complex,
           "-map", previous, "-t", "180", "-r", str(FPS), "-an",
           "-c:v", "libx264", "-preset", "medium", "-crf", "19", "-pix_fmt", "yuv420p",
           "-movflags", "+faststart", str(target)]
    encoded = subprocess.run(cmd, capture_output=True, text=True)
    if encoded.returncode != 0:
        raise RuntimeError(f"FFmpeg không dựng được video:\n{encoded.stderr[-4000:]}")
    probe = subprocess.run([ffmpeg, "-i", str(target)], capture_output=True, text=True)
    duration_match = re.search(r"Duration: (\d+):(\d+):(\d+\.\d+)", probe.stderr)
    if not duration_match:
        raise RuntimeError("Không đọc được thời lượng MP4 vừa dựng.")
    hours, minutes, seconds = duration_match.groups()
    duration = int(hours) * 3600 + int(minutes) * 60 + float(seconds)
    if abs(duration - 180) > 0.08:
        raise RuntimeError(f"Video dài {duration:.3f}s, lệch mục tiêu 180s.")
    if "Audio:" in probe.stderr:
        raise RuntimeError("Video phụ đề-only không được chứa track âm thanh.")
    subtitle_count = (OUT / "nl2dashboard-demo-3min.srt").read_text(encoding="utf-8-sig").count(" --> ")
    if subtitle_count != len(SCENES):
        raise RuntimeError(f"Có {subtitle_count} cue phụ đề, cần {len(SCENES)}.")
    if "1920x1080" not in probe.stderr:
        raise RuntimeError("Video vừa dựng không có độ phân giải 1920x1080.")
    print(json.dumps({"video": str(target), "seconds": duration, "resolution": "1920x1080", "scenes": len(SCENES), "subtitle_cues": subtitle_count, "audio": "none"}, ensure_ascii=False))


def main() -> None:
    parser = argparse.ArgumentParser()
    sub = parser.add_subparsers(dest="command", required=True)
    serve = sub.add_parser("serve", help="Nhận ảnh chụp trang từ trình duyệt local")
    serve.add_argument("--port", type=int, default=18765)
    sub.add_parser("render", help="Dựng MP4 3 phút từ ảnh đã chụp")
    args = parser.parse_args()
    if args.command == "serve":
        capture_server(args.port)
    else:
        render()


if __name__ == "__main__":
    main()
