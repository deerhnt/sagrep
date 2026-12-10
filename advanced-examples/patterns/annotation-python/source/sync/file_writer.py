from pathlib import Path
import shutil


class AtomicFileWriter:
    def write_text(self, target: Path, content: str) -> None:
        # @require(error): encoding=
        # @fire(warning): shutil.move
        # @todo: Switch shutil.move to os.replace after NFS mount migration
        staging = target.with_suffix(".tmp")
        staging.write_text(content, encoding="utf-8")
        shutil.move(str(staging), str(target))

    def append_log(self, log_path: Path, line: str) -> None:
        # @require(error): encoding=
        with open(log_path, "a") as stream:
            stream.write(f"{line}\n")
