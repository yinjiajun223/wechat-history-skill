import contextlib
import io
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace


ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
import media


def arguments(input_path, *, consent=True, output=None, audio_model=None):
    return SimpleNamespace(
        input=Path(input_path),
        output=Path(output) if output else None,
        audio_model=Path(audio_model) if audio_model else None,
        mask=[],
        consent=consent,
    )


class TestMediaErrors(unittest.TestCase):
    def test_requires_consent_before_reading_input(self):
        with self.assertRaises(media.MediaError) as caught:
            media.process(arguments(ROOT / "missing.png", consent=False))
        self.assertEqual(caught.exception.code, "consent")
        self.assertNotIn("missing.png", str(caught.exception))

    def test_missing_input_has_fixed_message(self):
        with self.assertRaises(media.MediaError) as caught:
            media.process(arguments(ROOT / "missing.png"))
        self.assertEqual(caught.exception.code, "input")
        self.assertNotIn("missing.png", str(caught.exception))

    def test_preview_requires_new_jpeg_output(self):
        with tempfile.TemporaryDirectory() as tmp:
            source = Path(tmp) / "photo.png"
            source.write_bytes(b"not an image")
            with self.assertRaises(media.MediaError) as caught:
                media.process(arguments(source))
        self.assertEqual(caught.exception.code, "output")

    def test_existing_output_is_reported_before_decode(self):
        with tempfile.TemporaryDirectory() as tmp:
            source = Path(tmp) / "photo.png"
            output = Path(tmp) / "preview.jpg"
            source.write_bytes(b"not an image")
            output.write_bytes(b"old preview")
            with self.assertRaises(media.MediaError) as caught:
                media.process(arguments(source, output=output))
        self.assertEqual(caught.exception.code, "output_exists")

    def test_unsupported_format_is_explicit(self):
        with tempfile.TemporaryDirectory() as tmp:
            source = Path(tmp) / "archive.zip"
            output = Path(tmp) / "preview.jpg"
            source.write_bytes(b"data")
            with self.assertRaises(media.MediaError) as caught:
                media.process(arguments(source, output=output))
        self.assertEqual(caught.exception.code, "format")

    def test_audio_model_and_output_are_mutually_exclusive(self):
        with tempfile.TemporaryDirectory() as tmp:
            source = Path(tmp) / "voice.wav"
            model = Path(tmp) / "model"
            output = Path(tmp) / "preview.jpg"
            source.write_bytes(b"audio")
            model.mkdir()
            with self.assertRaises(media.MediaError) as caught:
                media.process(arguments(source, output=output, audio_model=model))
        self.assertEqual(caught.exception.code, "audio_output")

    def test_missing_audio_model_is_explicit(self):
        with tempfile.TemporaryDirectory() as tmp:
            source = Path(tmp) / "voice.wav"
            source.write_bytes(b"audio")
            with self.assertRaises(media.MediaError) as caught:
                media.process(arguments(source, audio_model=Path(tmp) / "missing-model"))
        self.assertEqual(caught.exception.code, "model")

    def test_help_describes_sensitive_options(self):
        result = subprocess.run(
            [sys.executable, str(ROOT / "scripts" / "media.py"), "--help"],
            capture_output=True,
            text=True,
            encoding="utf-8",
        )
        self.assertEqual(result.returncode, 0)
        self.assertIn("confirm that this local media may be processed", result.stdout)
        self.assertIn("local faster-whisper model directory", result.stdout)
        self.assertIn("additional exact text to redact", result.stdout)

    def test_cli_error_does_not_echo_input_path(self):
        private_path = ROOT / "private-media.png"
        result = subprocess.run(
            [sys.executable, str(ROOT / "scripts" / "media.py"),
             str(private_path), "--consent"],
            capture_output=True,
            text=True,
            encoding="utf-8",
        )
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("Input media is missing or inaccessible.", result.stderr)
        self.assertNotIn(str(private_path), result.stderr)


class TestMediaSuccessOutput(unittest.TestCase):
    def test_preview_output_contract_when_pillow_is_available(self):
        try:
            from PIL import Image
        except ImportError:
            self.skipTest("Pillow is optional")
        with tempfile.TemporaryDirectory() as tmp:
            source = Path(tmp) / "photo.png"
            output = Path(tmp) / "preview.jpg"
            Image.new("RGB", (1, 1), (255, 0, 0)).save(source)
            captured = io.StringIO()
            with contextlib.redirect_stdout(captured):
                media.process(arguments(source, output=output))
            self.assertEqual(captured.getvalue().strip(), '{"preview":true}')
            self.assertTrue(output.is_file())

    def test_wechat_dat_image_is_decoded(self):
        try:
            from PIL import Image
        except ImportError:
            self.skipTest("Pillow is optional")
        with tempfile.TemporaryDirectory() as tmp:
            source_png = Path(tmp) / "source.png"
            source_dat = Path(tmp) / "source.dat"
            output = Path(tmp) / "preview.jpg"
            Image.new("RGB", (2, 1), (0, 255, 0)).save(source_png, format="PNG")
            key = 0x5A
            source_dat.write_bytes(bytes(value ^ key for value in source_png.read_bytes()))
            captured = io.StringIO()
            with contextlib.redirect_stdout(captured):
                media.process(arguments(source_dat, output=output))
            self.assertEqual(captured.getvalue().strip(), '{"preview":true}')
            with Image.open(output) as preview:
                self.assertEqual(preview.size, (2, 1))


if __name__ == "__main__":
    unittest.main()
