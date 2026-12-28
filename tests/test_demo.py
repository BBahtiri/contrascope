import subprocess
import sys


def run(*args: str) -> subprocess.CompletedProcess[str]:
    command = [sys.executable, "-m", "contrascope", *args]
    return subprocess.run(command, capture_output=True, text=True, timeout=5)


def test_the_demo_tells_one_case_and_shows_the_table():
    done = run("demo")
    assert (done.returncode, done.stderr) == (0, "")
    assert "1. Order 2: the customer wants $30 back. The agent reads the order" in done.stdout
    assert "it escalates in 5 of 5 re-runs" in done.stdout
    assert "it approves in 5 of 5 re-runs" in done.stdout
    assert "| returns_read | 60 of 60 | 60 | 50% | 0% |" in done.stdout
    assert "| notes_read | 60 of 60 | 60 | 0% | 0% |" in done.stdout
    assert done.stdout.endswith("A script plays the agent here. The audit is real.\n")


def test_without_a_command_it_shows_the_help():
    done = run()
    assert done.returncode == 2
    assert "contrascope" in done.stderr and "demo" in done.stderr
