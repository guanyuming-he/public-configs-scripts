"""Read and validate the category tree (srv/salt/tree/).

Directories named files/ contain Salt resources, not categories. A category is
named by its folder path, such as "desktop/browser". The root `essential`
category is always applied and is not a selectable top-level category.
"""

import json
import re
from pathlib import Path

OS_FAMILY = {"linux": "Debian", "windows": "Windows"}
OS_NAMES = set(OS_FAMILY.values())
NODE_KEYS = {"pkgs", "default", "prompt", "skip_if_command"}
_NAME = re.compile(r"[a-z][a-z0-9_]{0,63}\Z")
_PACKAGE_NAME = re.compile(r"[a-z0-9][a-z0-9_+.-]*\Z")
# Grains that mean something else; a top category may not take their name.
RESERVED = {
	"os", "os_family", "shell", "kernel", "host", "domain", "id", "path",
	"system", "devel", "packages", "security", "main_user",
	"windows_documents", "select", "edit",
}  # fmt: skip


def _unique_object(pairs):
	result = {}
	for key, value in pairs:
		if key in result:
			raise ValueError(f"duplicate JSON key {key!r}")
		result[key] = value
	return result


def _package_maps(root):
	"""Read the shared logical-package map from package_map.json."""
	path = root / "package_map.json"
	try:
		data = json.loads(
			path.read_text(encoding="utf-8"), object_pairs_hook=_unique_object
		)
	except (OSError, UnicodeError, ValueError) as exc:
		raise RuntimeError(f"{path}: cannot load package map: {exc}") from exc
	if not isinstance(data, dict):
		raise RuntimeError(f"{path}: top level must be an object")
	if set(data) != OS_NAMES:
		raise RuntimeError(
			f"{path}: expected OS maps {sorted(OS_NAMES)}, got {sorted(data)}"
		)
	for os_name, packages in data.items():
		if not isinstance(packages, dict):
			raise RuntimeError(f"{path}: {os_name} must be an object")
		for name, value in packages.items():
			if not isinstance(name, str) or not _PACKAGE_NAME.fullmatch(name):
				raise RuntimeError(
					f"{path}: invalid logical package name {name!r}"
				)
			if not _valid_package_spec(value):
				raise RuntimeError(
					f"{path}: invalid package specification for {os_name}.{name}"
				)
	return data


def _valid_package_spec(value):
	if value is None:
		return True
	if isinstance(value, str):
		return bool(value)
	if isinstance(value, list):
		return bool(value) and all(
			(isinstance(item, str) and bool(item))
			or _valid_package_object(item)
			for item in value
		)
	return _valid_package_object(value)


def _valid_package_object(value):
	if not isinstance(value, dict):
		return False
	return (
		isinstance(value.get("name"), str)
		and bool(value["name"])
		and set(value) <= {"name", "version", "opts"}
		and ("version" not in value or isinstance(value["version"], str))
		and ("opts" not in value or isinstance(value["opts"], dict))
	)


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
		self.tops = [path for path in self.nodes if "/" not in path and path != "essential"]
		self.maps = _package_maps(self.root)

	def members(self, path):
		"""Names that can be chosen in a category."""
		pkgs = self.nodes[path].get("pkgs", [])
		names = (
			[n for n in pkgs if isinstance(n, str)]
			if isinstance(pkgs, list)
			else []
		)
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
		"""Return messages about mistakes in the category tree."""
		known = set().union(*self.maps.values())
		found = []
		for path, node in self.nodes.items():
			name = path.split("/")[-1]
			if not _NAME.fullmatch(name):
				found.append(f"{path}: category names use a-z, 0-9 and _")
			if path == name and name in RESERVED:
				found.append(f"{path}: this name is taken by another grain")
			for key in set(node) - NODE_KEYS:
				found.append(f"{path}: unknown key {key!r} in node.yaml")

			pkgs = node.get("pkgs", [])
			if not isinstance(pkgs, list):
				found.append(f"{path}: 'pkgs' must be a list")
				pkgs = []
			seen = set()
			for package in pkgs:
				if not isinstance(package, str) or not _PACKAGE_NAME.fullmatch(
					package
				):
					found.append(f"{path}: invalid package name {package!r}")
					continue
				if package in seen:
					found.append(f"{path}: duplicate package {package!r}")
				seen.add(package)
				if package not in known:
					found.append(f"{path}: {package!r} is in no package map")

			for leaf in self.leaves[path]:
				if not _PACKAGE_NAME.fullmatch(leaf):
					found.append(f"{path}: invalid .sls package name {leaf!r}")
			for package in (
				{n for n in pkgs if isinstance(n, str)}
				| set(self.leaves[path])
			):
				if package in self.subs[path]:
					found.append(f"{path}: {package!r} is a package and a folder")

			prompt = node.get("prompt")
			if prompt is not None and (
				not isinstance(prompt, str) or not prompt.strip()
			):
				found.append(f"{path}: 'prompt' must be a non-empty string")

			skip = node.get("skip_if_command", {})
			if not isinstance(skip, dict):
				found.append(f"{path}: 'skip_if_command' must be an object")
			else:
				for package, command in skip.items():
					if package not in pkgs:
						found.append(
							f"{path}: skip_if_command names unknown package {package!r}"
						)
					if not isinstance(command, str) or not command.strip():
						found.append(
							f"{path}: command for {package!r} must be a non-empty string"
						)

			value = node.get("default", [])
			if isinstance(value, dict):
				for os_name, names in value.items():
					if os_name not in OS_NAMES:
						found.append(
							f"{path}: default has unknown OS family {os_name!r}"
						)
					self._check_defaults(path, names, found)
			else:
				self._check_defaults(path, value, found)

			if not self.members(path):
				found.append(f"{path}: the category is empty")
		return sorted(found)

	def _check_defaults(self, path, names, found):
		if not isinstance(names, list):
			found.append(f"{path}: default values must be lists")
			return
		seen = set()
		members = set(self.members(path))
		for default in names:
			if not isinstance(default, str):
				found.append(f"{path}: invalid default {default!r}")
				continue
			if default in seen:
				found.append(f"{path}: duplicate default {default!r}")
			seen.add(default)
			if default not in members:
				found.append(f"{path}: default {default!r} is not in it")
