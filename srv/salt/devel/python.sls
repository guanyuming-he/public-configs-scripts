# Installs python, pip, venv, and creates a few venvs.

{% from "map.jinja" import pkgs %}

python_pkgs:
  pkg.installed:
    - pkgs:
      - {{ pkgs['devel_python'] }}


