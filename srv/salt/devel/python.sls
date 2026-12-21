{% from "map.jinja" import home, user, is_windows, install_pkgs %}

# Each salt://devel/files/python/<envname>-requirements.txt
# turns into a ~/py-<envname> venv

{% if is_windows %}
devel_python_venvs_unported:
  test.show_notification:
    - text: 'WARNING: Python venvs are not ported to Windows yet, skipped'
{% else %}
include:
  - devel.languages.python

{# virtualenv.managed needs the virtualenv program on Salt 3007 and older. #}
{{ install_pkgs('devel_python_venv_pkgs', 'devel_python_venv') }}

{# Listed through the fileserver, so it works with a master and with
   several file_roots too. #}
{% set requirements_dir = 'devel/files/python' %}

{% for req in salt['cp.list_master'](prefix=requirements_dir ~ '/') if req.endswith('-requirements.txt') %}
{% set envname = req.split('/')[-1].replace('-requirements.txt', '') %}
{% set envpath = home ~ '/py-' ~ envname %}

{{ envpath }}:
  virtualenv.managed:
    - requirements: salt://{{ requirements_dir }}/{{ envname }}-requirements.txt
    - python: python3
    - user: {{ user }}
    - require:
      - sls: devel.languages.python
      - devel_python_venv_pkgs
{% endfor %}
{% endif %}
