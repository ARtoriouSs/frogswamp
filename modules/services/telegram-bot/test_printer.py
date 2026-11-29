import subprocess

import pytest

from printer import Printer, PrintError


class FakeRunner:
    def __init__(self, returncode=0, stdout=b"request id is tango-12 (1 file(s))\n", stderr=b"", error=None):
        self.result = subprocess.CompletedProcess([], returncode, stdout, stderr)
        self.error = error
        self.calls = []

    def __call__(self, args, input, capture_output, timeout):
        self.calls.append({"args": args, "input": input, "capture_output": capture_output, "timeout": timeout})
        if self.error:
            raise self.error
        return self.result


def test_submit_monochrome():
    runner = FakeRunner()
    job = Printer("/bin/lp", "tango", runner=runner).submit(b"%PDF", "a.pdf", color=False)
    assert job == "tango-12"
    assert runner.calls == [
        {
            "args": [
                "/bin/lp",
                "-d",
                "tango",
                "-t",
                "a.pdf",
                "-o",
                "print-color-mode=monochrome",
                "-o",
                "ColorModel=Gray",
            ],
            "input": b"%PDF",
            "capture_output": True,
            "timeout": 60,
        }
    ]


def test_submit_color():
    runner = FakeRunner()
    Printer("/bin/lp", "tango", runner=runner).submit(b"jpeg", "photo.jpg", color=True)
    assert runner.calls[0]["args"][-4:] == ["-o", "print-color-mode=color", "-o", "ColorModel=RGB"]


def test_submit_failure_raises():
    runner = FakeRunner(returncode=1, stdout=b"", stderr=b"lp: The printer or class does not exist.\n")
    with pytest.raises(PrintError, match="does not exist"):
        Printer("/bin/lp", "tango", runner=runner).submit(b"x", "a.pdf", color=False)


def test_submit_no_job_id_raises():
    runner = FakeRunner(stdout=b"")
    with pytest.raises(PrintError):
        Printer("/bin/lp", "tango", runner=runner).submit(b"x", "a.pdf", color=False)


def test_submit_timeout_raises():
    runner = FakeRunner(error=subprocess.TimeoutExpired("lp", 60))
    with pytest.raises(PrintError):
        Printer("/bin/lp", "tango", runner=runner).submit(b"x", "a.pdf", color=False)


def test_submit_missing_binary_raises():
    runner = FakeRunner(error=FileNotFoundError("lp"))
    with pytest.raises(PrintError):
        Printer("/bin/lp", "tango", runner=runner).submit(b"x", "a.pdf", color=False)
