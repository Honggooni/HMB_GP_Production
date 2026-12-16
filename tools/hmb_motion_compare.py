"""Offline review of two local clips. No model, HMB project or service access.

Example (Python 3.11, numpy, ffprobe and ffmpeg on PATH):
  python tools/hmb_motion_compare.py ref.mov out.mov --frames 0:0 4:5 8:10 \
      --background .05,.05,.3,.3 --subject .4,.4,.4,.5 --look .1,.7,.2,.2

Select one continuous view per run. Each x,y,width,height box is a fraction
of the corresponding view. Use matched crops for letterboxing or reframing.
"""
from __future__ import annotations

import argparse
import json
from pathlib import Path
import subprocess

import numpy as np


def box(value):
    try:
        x, y, w, h = map(float, value.split(","))
        if 0 <= x < x+w <= 1 and 0 <= y < y+h <= 1:
            return x, y, w, h
    except ValueError:
        pass
    raise argparse.ArgumentTypeError("영역은 화면 안의 x,y,폭,높이를 0~1 비율로 입력하세요.")


def bounds(region, size):
    x, y, w, h = region
    a, b = size
    return round(x*a), round(y*b), round((x+w)*a), round((y+h)*b)


def command(program, *args):
    p = subprocess.run([program, "-v", "error", "-protocol_whitelist", "file,pipe", *args],
                       stdin=subprocess.DEVNULL, capture_output=True, timeout=120)
    if p.returncode or p.stderr:
        raise ValueError(f"{program} 디코딩 또는 파일 검사 실패")
    return p.stdout


def stamp(path):
    info = path.stat()
    return info.st_dev, info.st_ino, info.st_size, info.st_mtime_ns


def probe(filename, view):
    path = Path(filename)
    if str(filename).startswith(("//", "\\\\")) or ":" in str(filename)[len(path.drive):]:
        raise ValueError("URL이나 공유 경로 대신 로컬 동영상 파일을 지정하세요.")
    path = path.resolve(strict=True)
    if not path.is_file() or path.suffix.lower() not in {".mov", ".mp4", ".mkv", ".avi", ".webm", ".m4v"}:
        raise ValueError("로컬 동영상 파일을 지정하세요.")
    initial = stamp(path)
    info = json.loads(command(
        "ffprobe", "-select_streams", "v:0", "-show_entries",
        "stream=width,height,sample_aspect_ratio,color_space,color_transfer,color_primaries,color_range:"
        "stream_side_data=rotation:stream_tags=rotate:frame=best_effort_timestamp_time,width,height",
        "-of", "json", str(path)))
    if not info.get("streams") or not info.get("frames"):
        raise ValueError("영상 트랙이나 표시 시각이 없습니다.")
    stream = info["streams"][0]
    if (stream.get("sample_aspect_ratio", "1:1") not in ("1:1", "N/A")
            or int(stream.get("tags", {}).get("rotate", 0)) % 360
            or any(float(d.get("rotation", 0)) % 360 for d in stream.get("side_data_list", []))):
        raise ValueError("픽셀 비율과 회전이 정규화된 영상을 사용하세요.")
    size = stream["width"], stream["height"]
    if any((f.get("width"), f.get("height")) != size for f in info["frames"]):
        raise ValueError("영상 내에서 크기가 바뀝니다. 같은 크기 구간만 비교하세요.")
    pts = np.array([float(f.get("best_effort_timestamp_time", "nan")) for f in info["frames"]])
    if not np.isfinite(pts).all() or np.any(np.diff(pts) <= 0):
        raise ValueError("표시 시각이 없거나 순서가 불명확합니다.")
    x, y, r, b = bounds(view, size)
    if min(r-x, b-y) < 32:
        raise ValueError("선택한 화면이 너무 작습니다.")
    tags = tuple(stream.get(k, "unknown") for k in
                 ("color_space", "color_transfer", "color_primaries", "color_range"))
    return path, pts - pts[0], (x, y, r-x, b-y), tags, initial


def indices(pts, values, seconds):
    out = []
    for value in values:
        if seconds:
            t = float(value)
            if not 0 <= t <= pts[-1]+1e-7:
                raise ValueError("지정 시각이 첫 프레임과 마지막 프레임의 PTS 범위를 벗어납니다.")
            n = int(np.abs(pts-t).argmin())
        else:
            n = int(value)
        if not 0 <= n < len(pts) or (out and n <= out[-1]):
            raise ValueError("대응 프레임이 범위를 벗어나거나 중복 또는 역순입니다.")
        out.append(n)
    return out


def decode(clip, frames, grid):
    path, _, (x, y, w, h), _, _ = clip
    a, b = grid
    select = "+".join(f"eq(n\\,{i})" for i in frames)
    vf = f"select={select},crop={w}:{h}:{x}:{y}:exact=1,scale={a}:{b}:flags=area,format=rgb24"
    data = command("ffmpeg", "-noautorotate", "-i", str(path), "-map", "0:v:0", "-vf", vf,
                   "-frames:v", str(len(frames)), "-fps_mode", "passthrough", "-f", "rawvideo", "pipe:1")
    if len(data) != len(frames)*a*b*3:
        raise ValueError("지정한 프레임 수와 디코딩 결과가 다릅니다.")
    return np.frombuffer(data, np.uint8).reshape(-1, b, a, 3)


def movement(first, second):
    """Integer translation of a textured central patch. Reject ambiguous matches."""
    a, b = (frame @ np.array([.2126, .7152, .0722]) for frame in (first, second))
    margin = min(16, min(a.shape)//4)
    if margin < 4:
        return {"unknown": "측정 영역 작음"}
    needle = a[margin:-margin, margin:-margin]
    needle = needle - needle.mean()
    if needle.std() < 2:
        return {"unknown": "기준 무늬 부족"}
    # Zero-mean normalized correlation. These are evidence gates, not art scores.
    patches = np.lib.stride_tricks.sliding_window_view(b, needle.shape)
    energy = np.einsum("ijkl,ijkl->ij", patches, patches) - needle.size*patches.mean((2, 3))**2
    score = np.einsum("ijkl,kl->ij", patches, needle)
    score /= np.sqrt(np.maximum(energy, 1e-9)) * np.linalg.norm(needle)
    score[energy < needle.size*4] = -1
    y, x = np.unravel_index(score.argmax(), score.shape)
    best = score[y, x]
    if best < .80:
        return {"unknown": "대응 무늬 부족"}
    if min(x, y, 2*margin-x, 2*margin-y) == 0:
        return {"unknown": "검색 경계 도달"}
    score[y-1:y+2, x-1:x+2] = -1
    if best - score.max() < .04:
        return {"unknown": "위치 후보 중복"}
    return {"xy": [int(x)-margin, int(y)-margin], "correlation": round(float(best), 4)}


def compare(args):
    pairs = [p.split(":") for p in (args.frames or args.seconds)]
    if not 2 <= len(pairs) <= 64 or any(len(p) != 2 for p in pairs):
        raise ValueError("원본:결과 대응 지점을 2~64쌍 입력하세요.")
    if not (args.background or args.subject or args.look):
        raise ValueError("측정 영역을 하나 이상 지정하세요.")
    clips = probe(args.source, args.source_view), probe(args.result, args.result_view)
    sizes = [c[2][2:] for c in clips]
    ratios = [w/h for w, h in sizes]
    if abs(ratios[0]/ratios[1]-1) > .005:
        raise ValueError("화면 비율이 다릅니다. 같은 구도의 --source-view 및 --result-view를 지정하세요.")
    scale = min(1, 256/max(sizes[0]), max(sizes[1])/max(sizes[0]))
    grid = tuple(round(d*scale) for d in sizes[0])
    if min(grid) < 2:
        raise ValueError("선택한 화면의 가로세로 비율로는 비교 격자를 만들 수 없습니다.")
    ids = [indices(c[1], values, bool(args.seconds)) for c, values in zip(clips, zip(*pairs))]
    data = [decode(c, seq, grid) for c, seq in zip(clips, ids)]
    if any(stamp(c[0]) != c[4] for c in clips):
        raise ValueError("검사 중 원본 또는 결과가 교체되었습니다.")
    regions = {}
    for name in ("background", "subject", "look"):
        region = getattr(args, name)
        if region:
            x, y, r, b = bounds(region, grid)
            if min(r-x, b-y) < 1:
                raise ValueError("선택 영역이 측정 격자에서 비어 있습니다.")
            regions[name] = [a[:, y:b, x:r] for a in data]
    rows = []
    for i in range(len(pairs)):
        row = {"frames": [seq[i] for seq in ids],
               "pts": [round(float(c[1][seq[i]]), 6) for c, seq in zip(clips, ids)]}
        if args.seconds:
            row["requested_seconds"] = list(map(float, pairs[i]))
        if "look" in regions:
            row["mean_rgb8"] = [np.round(a[i].mean((0, 1)), 1).tolist() for a in regions["look"]]
        if i:
            for name in ("background", "subject"):
                if name in regions:
                    row[name] = [movement(a[i-1], a[i]) for a in regions[name]]
        rows.append(row)
    notes = ["한 컷의 대응 구간만 비교. 이동은 직전 표본부터의 격자 픽셀(오른쪽·아래 +).",
             "배경과 대상 모두 화면상 무늬의 이동. 카메라·관절 추정이나 합격 판정은 하지 않음."]
    spans = np.diff([p["pts"] for p in rows], axis=0)
    if np.any(np.abs(spans[:, 0] - spans[:, 1]) > .00001):
        notes.append("대응 구간의 실제 길이가 다릅니다. 이동량을 속도 차이로 해석하지 마세요.")
    if "look" in regions:
        notes.append("RGB는 고정 영역의 디코딩 평균. 조명·가림·색 변환이 다르면 고유색 비교 불가.")
        if clips[0][3] != clips[1][3] or "unknown" in clips[0][3]:
            notes.append("색 정보가 다르거나 누락됨. 수치의 직접 비교에 주의하세요.")
    return {"grid": grid, "views_xywh": [c[2] for c in clips], "color_tags": [c[3] for c in clips],
            "regions": {k: getattr(args, k) for k in regions}, "pairs": rows, "notes": notes}


def describe(report):
    a, b = report["grid"]
    print(f"원본 → 결과 | {a}×{b} 비교 격자")
    for row in report["pairs"]:
        parts = [f"F{n}({t:g}초)" for n, t in zip(row["frames"], row["pts"])]
        print(" → ".join(parts))
        for key, label in (("background", "배경 이동"), ("subject", "대상 영역 이동"), ("mean_rgb8", "평균 RGB")):
            if key in row:
                values = [str(v.get("xy", v.get("unknown"))) if isinstance(v, dict) else str(v) for v in row[key]]
                print(" ", label, " → ".join(values))
    print(*report["notes"], sep="\n")


def parser():
    p = argparse.ArgumentParser(description="같은 컷에서 작업자가 지정한 대응 표본만 오프라인으로 대조합니다.")
    p.add_argument("source")
    p.add_argument("result")
    timing = p.add_mutually_exclusive_group(required=True)
    timing.add_argument("--frames", nargs="+", help="0부터 센 원본:결과 프레임 쌍")
    timing.add_argument("--seconds", nargs="+", help="각 영상의 첫 표시 기준 초 쌍. 가장 가까운 PTS 선택")
    for key in ("source-view", "result-view", "background", "subject", "look"):
        p.add_argument("--"+key, type=box, default=(0, 0, 1, 1) if key.endswith("view") else None,
                       help="좌상단 x,y,폭,높이 (각 0~1). 측정 영역은 선택한 화면 기준")
    p.add_argument("--json", action="store_true")
    return p


if __name__ == "__main__":
    cli = parser()
    parsed = cli.parse_args()
    try:
        result = compare(parsed)
    except (OSError, ValueError, subprocess.TimeoutExpired) as exc:
        cli.error(str(exc))
    if parsed.json:
        print(json.dumps(result, ensure_ascii=False, indent=2))
    else:
        describe(result)
