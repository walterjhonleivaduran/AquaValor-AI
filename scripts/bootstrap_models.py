import argparse
import os
import shutil
import tempfile
import time
from urllib.error import HTTPError, URLError
from urllib.parse import quote
from urllib.request import Request, urlopen

from mvp.config import load_settings
from mvp.model_registry import expected_file, registry, verify_file


def download(path, url, file, token=None):
    path.parent.mkdir(parents=True, exist_ok=True)
    headers = {"Authorization": f"Bearer {token}"} if token else {}
    for attempt in range(3):
        temp = None
        try:
            with urlopen(Request(url, headers=headers), timeout=45) as response:
                with tempfile.NamedTemporaryFile(dir=path.parent, suffix=".part", delete=False) as stream:
                    from pathlib import Path
                    temp = Path(stream.name)
                    shutil.copyfileobj(response, stream, 1024 * 1024)
            if not verify_file(temp, file):
                raise ValueError(f"Huella o tamaño inesperado en {file['name']}")
            os.replace(temp, path)
            return
        except HTTPError as exc:
            if exc.code not in {408, 429, 500, 502, 503, 504} or attempt == 2:
                raise
        except (TimeoutError, URLError):
            if attempt == 2:
                raise
        finally:
            if temp:
                temp.unlink(missing_ok=True)
        time.sleep(2 ** attempt)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--config")
    parser.add_argument("--model", choices=("qwen", "e5", "prompt_guard"), action="append")
    parser.add_argument("--check", action="store_true")
    args = parser.parse_args()
    settings = load_settings(args.config)
    entries = registry(settings.config_dir)
    names = args.model or list(entries)
    failed = []
    for key in names:
        entry = entries[key]
        token = os.environ.get("HF_TOKEN") if entry.get("gated") else None
        for file in entry["files"]:
            path = expected_file(settings, key, file["name"])
            if verify_file(path, file):
                print(key, file["name"], "verificado", flush=True)
                continue
            if args.check or (entry.get("gated") and not token):
                failed.append(f"{key}: {file['name']} pendiente")
                continue
            url = f"https://huggingface.co/{entry['repo']}/resolve/{entry['revision']}/{quote(file['name'])}?download=true"
            print(key, file["name"], "descargando", flush=True)
            try:
                download(path, url, file, token)
            except (OSError, ValueError) as exc:
                failed.append(f"{key}: {file['name']}: {type(exc).__name__} {getattr(exc, 'code', '')}")
    if failed:
        print("\n".join(failed))
        raise SystemExit(1)


if __name__ == "__main__":
    main()
