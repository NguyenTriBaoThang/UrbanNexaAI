"""Fetch the optional voice models once. The serving process never downloads weights."""
import hashlib
import shutil
import urllib.request
from pathlib import Path

from app.services.assistant.voice import DIRECTORY, GENTLE_MODEL, VI_MODEL, model_path

WHISPER = "https://huggingface.co/Systran/faster-whisper-base/resolve/ebe41f70d5b6dfa9166e2c581c45c9c0cfc57b66/"
PIPER = ("https://huggingface.co/rhasspy/piper-voices/resolve/8d2c956a41f53fda9e69322732b123196795ab29/"
         "vi/vi_VN/vais1000/medium/")
GENTLE = "https://huggingface.co/congchualong/piper-voices/resolve/f792c6a4e0d8c628a109d7b0b54cc4c8ec1726d2/"
FILES = {
    "config.json": (WHISPER, "56a6d8110d311f19c8f0471e562832c7527f146b567275bfca59fcf7c184da9a"),
    "tokenizer.json": (WHISPER, "fb7b63191e9bb045082c79fd742a3106a12c99513ab30df4a0d47fa6cb6fd0ab"),
    "vocabulary.txt": (WHISPER, "34ce3fe1c5041027b3f8d42912270993f986dbc4bb34cf27f951e34a1e453913"),
    "model.bin": (WHISPER, "d01c3014881c9c6f3133c182f3d2887eb6ca1c789a7538c5c007196857a0a6a9"),
    VI_MODEL: (PIPER, "0567643f67b8329a46b3f0b549befc58e1e7e21ef558677768068d23a41d8471"),
    VI_MODEL + ".json": (PIPER, "19240ab1eb13e5eb9c7dd00f9d1de5db08ff88d591c5008cbd24f1a25f51e13a"),
    GENTLE_MODEL: (GENTLE, "55d2fc25d1fe244ac251d2313507c4c31bd80096fc0e96a678ecfecf02b6c5fc"),
    GENTLE_MODEL + ".json": (GENTLE, "41fb4159d6a414c1c4e47418ea43b4eafcd0f555735271d64a55f949a97f5077"),
}


PHO_COMMON = {
    "tokenizer.json": "c218b12acbc2168cad951ae8a8c8d345df09dfa63b787214d4ac27762170fd7b",
    "vocabulary.json": "5ad28279db5e546349708b9a74736e2c018737ac5a600f1048f1f26c99b85b47",
    "preprocessor_config.json": "a6a76d28c93edb273669eb9e0b0636a2bddbb1272c3261e47b7ca6dfdbac1b8d",
}
# Pinned CTranslate2 conversions of VinAI/PhoWhisper. Download only model data.
PHO_MODELS = {
    "fast": (
        "https://huggingface.co/quocphu/PhoWhisper-ct2-FasterWhisper/resolve/"
        "259886b7eab5b9dceebac333eb1ddc080968cb0a/PhoWhisper-base-ct2-fasterWhisper/",
        {
            **PHO_COMMON,
            "config.json": "56a6d8110d311f19c8f0471e562832c7527f146b567275bfca59fcf7c184da9a",
            "model.bin": "749e2389ff33ce4149f2edcdb5dbf9b7c6a3ada8ffc5fa071d04b8ec4f6352f8",
        },
    ),
    "accurate": (
        "https://huggingface.co/mrdoanit/PhoWhisper-small-ct2-int8/resolve/"
        "b22e27c9824bf6b02149606be8c4411ceb5dd59f/",
        {
            **PHO_COMMON,
            "config.json": "b55496ac7940a7ae47d2c01eab40edfd8701feec1229d9cce3b40014383fb828",
            "model.bin": "25c9e77010ce22372d6c12831d2f33fb1a86bdceb9fa9cd41f4596fd37b71db1",
        },
    ),
}


def digest(path: Path) -> str:
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def install(directory: Path, files: dict[str, tuple[str, str]]) -> None:
    directory.mkdir(parents=True, exist_ok=True)
    for name, (url, expected) in files.items():
        target = directory / name
        if not target.is_file() or digest(target) != expected:
            partial = directory / (name + ".partial")
            try:
                with urllib.request.urlopen(url + name, timeout=180) as response, partial.open("wb") as output:
                    shutil.copyfileobj(response, output)
                if digest(partial) != expected:
                    raise ValueError(f"Invalid checksum for {name}")
                partial.replace(target)
            finally:
                partial.unlink(missing_ok=True)
        print(f"Verified {directory.name}/{name}")


def main():
    install(DIRECTORY, FILES)
    for mode, (base_url, checksums) in PHO_MODELS.items():
        install(model_path(mode), {name: (base_url, digest) for name, digest in checksums.items()})


if __name__ == "__main__":
    main()
