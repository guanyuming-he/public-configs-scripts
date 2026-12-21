#!/usr/bin/env python3
"""Privileged Linux backend: assumes its input grains file is trusted, installs
it to privileged system dir, and invokes salt to apply.

Run from any working directory; helper modules are loaded from this script directory.
The repository (including this file and common.py) must be trusted and must not
be writable by untrusted users while this program is run as root.
"""

import argparse
import contextlib
import os
import shlex
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

from common import loads_json, validate_grains_document
from lint_grains import check as check_grains

GRAINS_FILE = Path("/etc/salt/minion.d/grains.conf")


def die(message):
	print(f"apply.py: {message}", file=sys.stderr)
	raise SystemExit(1)


class Terminal:
	def __init__(self):
		try:
			self._in = open(
				"/dev/tty", "r", encoding="utf-8", errors="replace"
			)
			self._out = open("/dev/tty", "w", encoding="utf-8")
		except OSError as exc:
			die(
				f"cannot open /dev/tty ({exc}); run from an interactive terminal"
			)

	def say(self, message=""):
		self._out.write(message + "\n")
		self._out.flush()

	def read(self, prompt):
		self._out.write(prompt)
		self._out.flush()
		line = self._in.readline()
		if not line:
			raise EOFError
		return line.strip()


def check_grain_consistency():
	try:
		clean = check_grains()
	except (OSError, RuntimeError) as exc:
		die(f"could not lint Salt grain definitions: {exc}")
	if not clean:
		die(
			"grain definitions are not up to date; fix the linter findings before applying"
		)
	print("Grain consistency check passed.", file=sys.stderr)


def install_file(data):
	"""Atomically install bytes, preserving one backup of the previous file."""
	GRAINS_FILE.parent.mkdir(mode=0o755, parents=True, exist_ok=True)
	try:
		old = GRAINS_FILE.read_bytes()
	except FileNotFoundError:
		old = None
	encoded = data.encode("utf-8")
	if old == encoded:
		return False

	fd, temporary = tempfile.mkstemp(
		dir=GRAINS_FILE.parent, prefix=".grains.conf."
	)
	try:
		with os.fdopen(fd, "w", encoding="utf-8") as handle:
			os.fchmod(handle.fileno(), 0o644)
			os.fchown(handle.fileno(), 0, 0)
			handle.write(data)
			handle.flush()
			os.fsync(handle.fileno())
		if old is not None:
			shutil.copyfile(
				GRAINS_FILE, GRAINS_FILE.with_name(GRAINS_FILE.name + ".bak")
			)
		os.replace(temporary, GRAINS_FILE)
	except BaseException:
		with contextlib.suppress(FileNotFoundError):
			os.unlink(temporary)
		raise
	return True


def main():
	parser = argparse.ArgumentParser(
		description=__doc__,
		formatter_class=argparse.RawDescriptionHelpFormatter,
	)
	parser.add_argument(
		"--dry-run",
		action="store_true",
		help="apply Salt states with test=True",
	)
	parser.add_argument(
		"file", nargs="?", help="grains JSON file (default: stdin)"
	)
	args = parser.parse_args()

	check_grain_consistency()
	if not hasattr(os, "geteuid") or os.geteuid() != 0:
		die("must run as root")

	try:
		content = (
			sys.stdin.read()
			if args.file is None
			else Path(args.file).read_text(encoding="utf-8")
		)
		document = loads_json(content)
		validate_grains_document(document)
	except (OSError, UnicodeError, ValueError) as exc:
		die(f"invalid grains document: {exc}")

	term = Terminal()
	what = "a test-mode run of the states" if args.dry_run else "the states"
	term.say(f"This document will be installed to {GRAINS_FILE}:\n")
	term.say(content)
	try:
		answer = term.read(
			f"\nInstall it and apply {what} with salt-call? [y/N] "
		)
	except EOFError:
		answer = ""
	if answer.lower() not in ("y", "yes"):
		die("aborted; nothing was changed")

	try:
		changed = install_file(content)
	except OSError as exc:
		die(f"could not install {GRAINS_FILE}: {exc}")
	term.say(
		f"{GRAINS_FILE} "
		+ ("installed." if changed else "already up to date.")
	)

	salt_call = shutil.which("salt-call")
	if salt_call is None:
		die(
			"salt-call not found; install Salt first (see the Salt installation guide) and re-run"
		)
	command = [salt_call, "--local", "--retcode-passthrough", "state.apply"]
	if args.dry_run:
		command.append("test=True")
	term.say("$ " + shlex.join(command))
	return subprocess.run(command).returncode


if __name__ == "__main__":
	try:
		sys.exit(main())
	except (EOFError, KeyboardInterrupt):
		print(file=sys.stderr)
		die("aborted")
