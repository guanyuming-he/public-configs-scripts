import ast, re, subprocess

s = open("srv/salt/map.jinja").read()
m = re.search(r"{% set pkg_map = (\{.*?\}) %}", s, re.S)
packages = ast.literal_eval(m[1])["Debian"].values()

for p in sorted(set(packages)):
    out = subprocess.run(
        ["apt-cache", "show", p], capture_output=True, text=True
    ).stdout
    if f"Package: {p}\n" not in out:
        print(f"NOT FOUND: {p}")
