"""Read the category tree (srv/salt/tree/) for the wizard and the linter.

Directories named files/ contain Salt resources, not categories.

The rules are described in srv/salt/map.jinja, which applies them when
installing; keep the two in step. A category is named by its folder path,
such as "desktop/browser".
"""

import ast
import re
from pathlib import Path

OS_FAMILY = {"linux": "Debian", "windows": "Windows"}
NODE_KEYS = {"pkgs", "default", "prompt", "skip_if_command"}
_NAME = re.compile(r"[a-z][a-z0-9_]{0,63}\Z")
# Grains that mean something else; a top category may not take their name.
RESERVED = {
	"os", "os_family", "shell", "kernel", "host", "domain", "id", "path",
	"system", "devel", "packages", "security", "main_user",
	"windows_documents", "select", "edit",
}  # fmt: skip


class Tree:
	def __init__(self, salt_root):
		try:
			import yaml
		except ImportError:
			raise RuntimeError(
				"the 'PyYAML' Python package is required to read the categories"
			) from None

		self.root = Path(salt_root)
		top = self.root / "tree"
		self.nodes, self.leaves, self.subs = {}, {}, {}
		for folder in sorted(p for p in top.rglob("*") if p.is_dir()):
			relative = folder.relative_to(top)
			# Resource directories live beside the category states, but are not
			# categories themselves.
			if "files" in relative.parts or "__pycache__" in relative.parts:
				continue
			path = relative.as_posix()
			file = folder / "node.yaml"
			try:
				data = yaml.safe_load(file.read_text(encoding="utf-8"))
			except (OSError, UnicodeError, yaml.YAMLError) as exc:
				raise RuntimeError(f"{file}: {exc}") from exc
			if not isinstance(data, dict):
				raise RuntimeError(f"{file}: must be a mapping")
			self.nodes[path] = data
			self.leaves[path] = sorted(p.stem for p in folder.glob("*.sls"))
			self.subs[path] = sorted(
				p.name for p in folder.iterdir() if (p / "node.yaml").is_file()
			)
		if not self.nodes:
			raise RuntimeError(f"no categories under {top}")
		self.tops = [path for path in self.nodes if "/" not in path]
		self.maps = _package_maps(self.root)

	def members(self, path):
		"""Names that can be chosen in a category."""
		names = list(self.nodes[path].get("pkgs", []))
		names += [n for n in self.leaves[path] if n not in names]
		return names + self.subs[path]

	def default(self, path, os_family):
		value = self.nodes[path].get("default", [])
		return list(value.get(os_family, []) if isinstance(value, dict) else value)

	def available(self, path, name, os_family):
		"""Whether choosing `name` in the category does anything on this OS."""
		if name in self.subs[path]:
			sub = f"{path}/{name}"
			return any(
				self.available(sub, n, os_family) for n in self.members(sub)
			)
		if name in self.nodes[path].get("pkgs", []):
			return bool(self.maps[os_family].get(name))
		return name in self.leaves[path]

	def problems(self):
		"""Return messages about mistakes in the tree."""
		known = set().union(*self.maps.values())
		found = []
		for path, node in self.nodes.items():
			name = path.split("/")[-1]
			if not _NAME.match(name):
				found.append(f"{path}: category names use a-z, 0-9 and _")
			if path == name and name in RESERVED:
				found.append(f"{path}: this name is taken by another grain")
			for key in set(node) - NODE_KEYS:
				found.append(f"{path}: unknown key {key!r} in node.yaml")
			for package in node.get("pkgs", []):
				if package not in known:
					found.append(f"{path}: {package!r} is in no package map")
			for name in set(node.get("pkgs", [])) | set(self.leaves[path]):
				if name in self.subs[path]:
					found.append(f"{path}: {name!r} is a package and a folder")
			value = node.get("default", [])
			lists = value.values() if isinstance(value, dict) else [value]
			for names in lists:
				for default in names:
					if default not in self.members(path):
						found.append(f"{path}: default {default!r} is not in it")
			if not self.members(path):
				found.append(f"{path}: the category is empty")
		return sorted(found)


def _package_maps(root):
	"""Return {os_family: {logical name: available}}, read from the maps."""
	debian = re.search(
		r"'Debian': (\{.*?\n  \})",
		(root / "map.jinja").read_text(encoding="utf-8"),
		re.S,
	)
	windows = {}
	source = (root / "map_windows.jinja").read_text(encoding="utf-8")
	for block in re.findall(r"windows_pkg_map\.update\((\{.*?\})\)", source, re.S):
		for name, none in re.findall(r"^\s*'([^']+)':\s*(None\b)?", block, re.M):
			windows[name] = not none
	return {
		"Debian": dict.fromkeys(ast.literal_eval(debian[1]), True),
		"Windows": windows,
	}
