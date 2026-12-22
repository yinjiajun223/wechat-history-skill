"""Explicit local files only. No automatic downloads or external API calls."""
import argparse
import json
from pathlib import Path
import sys


def process(args):
    if not args.consent or not args.input.is_file():
        raise ValueError
    if args.audio_model:
        if not args.audio_model.is_dir() or args.output:
            raise ValueError
        from faster_whisper import WhisperModel
        from history import redact
        model = WhisperModel(str(args.audio_model.resolve()), device="cpu",
                             compute_type="int8", local_files_only=True)
        segments, _ = model.transcribe(str(args.input.resolve()), beam_size=1)
        print(json.dumps({"transcript": redact("".join(s.text for s in segments), args.mask)},
                         ensure_ascii=False))
        return
    if not args.output or args.output.suffix.lower() != ".jpg" or args.output.exists():
        raise ValueError
    from PIL import Image, ImageOps
    if args.input.suffix.lower() in {".jpg", ".jpeg", ".png", ".webp"}:
        with Image.open(args.input) as src:
            out = ImageOps.exif_transpose(src).convert("RGB")
            out.thumbnail((1280, 1280))
    elif args.input.suffix.lower() in {".mp4", ".mov", ".avi", ".mkv"}:
        import cv2
        capture = cv2.VideoCapture(str(args.input.resolve()))
        try:
            total = int(capture.get(cv2.CAP_PROP_FRAME_COUNT))
            if total < 1:
                raise ValueError
            out = Image.new("RGB", (960, 540))
            for i in range(4):
                capture.set(cv2.CAP_PROP_POS_FRAMES, int(total*(i+0.5)/4))
                ok, frame = capture.read()
                if not ok:
                    raise ValueError
                tile = Image.fromarray(cv2.cvtColor(frame, cv2.COLOR_BGR2RGB))
                tile.thumbnail((480, 270))
                out.paste(tile, ((i % 2)*480, (i // 2)*270))
        finally:
            capture.release()
    else:
        raise ValueError
    with args.output.open("xb") as f:
        out.save(f, format="JPEG", quality=90)
    print('{"preview":true}')


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("input", type=Path)
    parser.add_argument("--output", type=Path)
    parser.add_argument("--audio-model", type=Path)
    parser.add_argument("--mask", action="append", default=[])
    parser.add_argument("--consent", action="store_true")
    try:
        process(parser.parse_args())
    except Exception:
        sys.exit("Media unavailable. Verify consent, file, optional dependencies and model.")
