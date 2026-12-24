"""Explicit local files only. No automatic downloads or external API calls."""
import argparse
import io
import json
from pathlib import Path
import sys


class MediaError(ValueError):
    """Safe, user-facing errors without paths or third-party details."""

    def __init__(self, code, message):
        super().__init__(message)
        self.code = code


IMAGE_SUFFIXES = {".dat", ".jpg", ".jpeg", ".png", ".webp"}
VIDEO_SUFFIXES = {".mp4", ".mov", ".avi", ".mkv"}
AUDIO_SUFFIXES = {".aac", ".flac", ".m4a", ".mp3", ".ogg", ".opus", ".wav", ".webm", ".wma"}

WECHAT_IMAGE_SIGNATURES = (
    b"\xff\xd8\xff",       # JPEG
    b"\x89PNG\r\n\x1a\n",  # PNG
    b"GIF87a",
    b"GIF89a",
    b"RIFF",                # WEBP, validated below
)


def _decode_wechat_dat(path):
    """Decode a WeChat image attachment encrypted with a one-byte XOR key."""
    try:
        data = path.read_bytes()
    except OSError:
        raise media_error("image_decode")
    if len(data) < 12:
        raise media_error("image_decode")
    for signature in WECHAT_IMAGE_SIGNATURES:
        key = data[0] ^ signature[0]
        header = bytes(value ^ key for value in data[:12])
        if not header.startswith(signature):
            continue
        if signature == b"RIFF" and header[8:12] != b"WEBP":
            continue
        return bytes(value ^ key for value in data)
    raise media_error("image_decode")


def _open_image(path, image_module):
    if path.suffix.lower() == ".dat":
        return image_module.open(io.BytesIO(_decode_wechat_dat(path)))
    return image_module.open(path)


def media_error(code):
    messages = {
        "consent": "Media access requires explicit --consent.",
        "input": "Input media is missing or inaccessible.",
        "format": "Unsupported or unreadable media format.",
        "dependency_image": "Image previews require Pillow.",
        "dependency_video": "Video previews require Pillow and opencv-python-headless.",
        "dependency_audio": "Audio transcription requires faster-whisper.",
        "model": "Audio model directory is missing or unavailable locally.",
        "audio_output": "Audio transcription does not accept --output.",
        "output": "Image and video previews require a .jpg --output path.",
        "output_exists": "Output already exists. Choose a new filename.",
        "output_directory": "Output directory is missing or inaccessible.",
        "output_write": "Could not write the preview output.",
        "image_decode": "The image could not be decoded.",
        "video_decode": "The video could not be decoded.",
        "audio_decode": "The audio could not be transcribed from the local model.",
    }
    return MediaError(code, messages[code])


def require_input(path):
    try:
        valid = path.is_file()
    except OSError:
        valid = False
    if not valid:
        raise media_error("input")


def require_output(path):
    if path is None or path.suffix.lower() != ".jpg":
        raise media_error("output")
    try:
        if path.exists():
            raise media_error("output_exists")
        if not path.parent.is_dir():
            raise media_error("output_directory")
    except OSError:
        raise media_error("output_directory")


def process(args):
    if not args.consent:
        raise media_error("consent")
    require_input(args.input)
    if args.audio_model:
        if args.output:
            raise media_error("audio_output")
        if args.input.suffix.lower() not in AUDIO_SUFFIXES:
            raise media_error("format")
        try:
            model_dir = args.audio_model.is_dir()
        except OSError:
            model_dir = False
        if not model_dir:
            raise media_error("model")
        try:
            from faster_whisper import WhisperModel
        except (ImportError, ModuleNotFoundError):
            raise media_error("dependency_audio")
        try:
            from history import redact
            model = WhisperModel(str(args.audio_model.resolve()), device="cpu",
                                 compute_type="int8", local_files_only=True)
        except MediaError:
            raise
        except Exception:
            raise media_error("model")
        try:
            segments, _ = model.transcribe(str(args.input.resolve()), beam_size=1)
            transcript = "".join(s.text for s in segments)
        except Exception:
            raise media_error("audio_decode")
        print(json.dumps({"transcript": redact(transcript, args.mask)}, ensure_ascii=False))
        return

    suffix = args.input.suffix.lower()
    if suffix not in IMAGE_SUFFIXES | VIDEO_SUFFIXES:
        raise media_error("format")
    require_output(args.output)
    if suffix in IMAGE_SUFFIXES:
        try:
            from PIL import Image, ImageOps
        except (ImportError, ModuleNotFoundError):
            raise media_error("dependency_image")
        try:
            with _open_image(args.input, Image) as src:
                out = ImageOps.exif_transpose(src).convert("RGB")
                out.thumbnail((1280, 1280))
        except Exception:
            raise media_error("image_decode")
    elif suffix in VIDEO_SUFFIXES:
        try:
            from PIL import Image
            import cv2
        except (ImportError, ModuleNotFoundError):
            raise media_error("dependency_video")
        try:
            capture = cv2.VideoCapture(str(args.input.resolve()))
            total = int(capture.get(cv2.CAP_PROP_FRAME_COUNT))
            if total < 1:
                raise media_error("video_decode")
            out = Image.new("RGB", (960, 540))
            for i in range(4):
                capture.set(cv2.CAP_PROP_POS_FRAMES, int(total*(i+0.5)/4))
                ok, frame = capture.read()
                if not ok:
                    raise media_error("video_decode")
                tile = Image.fromarray(cv2.cvtColor(frame, cv2.COLOR_BGR2RGB))
                tile.thumbnail((480, 270))
                out.paste(tile, ((i % 2)*480, (i // 2)*270))
        except MediaError:
            raise
        except Exception:
            raise media_error("video_decode")
        finally:
            if "capture" in locals():
                capture.release()
    try:
        with args.output.open("xb") as f:
            out.save(f, format="JPEG", quality=90)
    except FileExistsError:
        raise media_error("output_exists")
    except OSError:
        raise media_error("output_write")
    print('{"preview":true}')


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    parser = argparse.ArgumentParser(
        description="Create a local image/video preview or transcribe a local audio file.",
        epilog="Preview output must be a new .jpg file. Audio transcription writes JSON to stdout.",
    )
    parser.add_argument("input", type=Path, help="local image, video or audio file")
    parser.add_argument("--output", type=Path, help="new .jpg path for image/video previews")
    parser.add_argument("--audio-model", type=Path,
                        help="existing local faster-whisper model directory for audio")
    parser.add_argument("--mask", action="append", default=[],
                        help="additional exact text to redact, repeatable")
    parser.add_argument("--consent", action="store_true",
                        help="confirm that this local media may be processed")
    try:
        process(parser.parse_args())
    except MediaError as exc:
        sys.exit(str(exc))
    except (OSError, ValueError, TypeError):
        sys.exit(str(media_error("format")))
