"""Print jobs through the local CUPS queue with lp"""

import re
import subprocess


class PrintError(Exception):
    pass


class Printer:
    def __init__(self, lp, queue, runner=subprocess.run):
        self.lp = lp
        self.queue = queue
        self.runner = runner

    def submit(self, data, title, color):
        # both: IPP Everywhere printers read print-color-mode, the queue's PPD reads ColorModel
        mode, model = ("color", "RGB") if color else ("monochrome", "Gray")
        args = [self.lp, "-d", self.queue, "-t", title, "-o", f"print-color-mode={mode}", "-o", f"ColorModel={model}"]
        try:
            result = self.runner(args, input=data, capture_output=True, timeout=60)
        except (OSError, subprocess.TimeoutExpired) as error:
            raise PrintError(type(error).__name__) from error
        if result.returncode != 0:
            lines = (result.stderr or b"").decode(errors="replace").strip().splitlines()
            raise PrintError((lines[0] if lines else f"lp exit {result.returncode}")[:200])
        found = re.search(rb"request id is (\S+)", result.stdout or b"")
        if not found:
            raise PrintError("lp gave no job id")
        return found.group(1).decode()
