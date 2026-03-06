import json
import os
import shutil
import subprocess
import tempfile
import threading
from pathlib import Path


class PiperTTS:
    def __init__(self, logger=None):
        self.logger = logger
        self._warned_unavailable = False
        self._lock = threading.Lock()
        self._base_dir = Path(__file__).resolve().parent

    def speak_async(self, text):
        content = self._to_text(text).strip()
        if not content:
            return
        worker = threading.Thread(target=self._speak_blocking, args=(content,), daemon=True)
        worker.start()

    def _speak_blocking(self, text):
        with self._lock:
            piper_bin = self._resolve_piper_bin()
            model = self._resolve_model()
            player = self._resolve_player()

            if not piper_bin or not model or not player:
                self._warn_once("Piper unavailable (bin/model/player missing).")
                return

            tmp_path = None
            try:
                with tempfile.NamedTemporaryFile(suffix=".wav", delete=False) as handle:
                    tmp_path = handle.name

                subprocess.run(
                    [piper_bin, "--model", model, "--output_file", tmp_path],
                    input=text.encode("utf-8"),
                    stdout=subprocess.DEVNULL,
                    stderr=subprocess.DEVNULL,
                    check=True,
                )
                subprocess.run(player + [tmp_path], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, check=True)
            except Exception as exc:
                self._log(f"[piper] error: {exc}")
            finally:
                if tmp_path and os.path.exists(tmp_path):
                    try:
                        os.remove(tmp_path)
                    except OSError:
                        pass

    def _resolve_piper_bin(self):
        env_bin = os.environ.get("PIPER_BIN")
        user_python_bins = []
        library_python_dir = Path.home() / "Library" / "Python"
        if library_python_dir.is_dir():
            for version_dir in sorted(library_python_dir.iterdir()):
                candidate = version_dir / "bin" / "piper"
                if candidate.is_file():
                    user_python_bins.append(str(candidate))
        candidates = [
            env_bin,
            *user_python_bins,
            str((self._base_dir / ".." / ".." / "piper" / "piper").resolve()),
            str((Path.home() / "piper" / "piper").resolve()),
            "piper",
        ]
        for candidate in candidates:
            if not candidate:
                continue
            if os.path.isabs(candidate) and os.path.isfile(candidate) and os.access(candidate, os.X_OK):
                return candidate
            found = shutil.which(candidate)
            if found:
                return found
        return None

    def _resolve_model(self):
        env_model = os.environ.get("PIPER_MODEL")
        candidates = [
            env_model,
            str((self._base_dir / ".." / ".." / "piper" / "fr_FR-siwis-low.onnx").resolve()),
            str((Path.home() / "piper" / "fr_FR-siwis-low.onnx").resolve()),
            str((self._base_dir / ".." / ".." / "piper" / "fr_CH-siwis-low.onnx").resolve()),
            str((Path.home() / "piper" / "fr_CH-siwis-low.onnx").resolve()),
            str((self._base_dir / ".." / ".." / "piper" / "fr_FR-gilles-low.onnx").resolve()),
            str((Path.home() / "piper" / "fr_FR-gilles-low.onnx").resolve()),
        ]
        for candidate in candidates:
            if candidate and os.path.isfile(candidate):
                return candidate
        return None

    @staticmethod
    def _resolve_player():
        if shutil.which("afplay"):
            return ["afplay"]
        if shutil.which("aplay"):
            return ["aplay"]
        if shutil.which("paplay"):
            return ["paplay"]
        if shutil.which("ffplay"):
            return ["ffplay", "-nodisp", "-autoexit", "-loglevel", "error"]
        return None

    @staticmethod
    def _to_text(value):
        if isinstance(value, str):
            return value
        try:
            return json.dumps(value, ensure_ascii=False)
        except Exception:
            return str(value)

    def _warn_once(self, text):
        if self._warned_unavailable:
            return
        self._warned_unavailable = True
        self._log(f"[piper] {text}")

    def _log(self, text):
        if self.logger:
            try:
                self.logger(text)
            except Exception:
                pass
