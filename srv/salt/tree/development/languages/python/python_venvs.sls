{% from "map.jinja" import home, user, is_windows %}

# Each salt://tree/development/languages/python/files/python/<envname>-requirements.txt
# turns into a ~/py-<envname> venv

{% if is_windows %}
devel_python_venvs_unported:
  test.show_notification:
    - text: 'WARNING: Python venvs are not ported to Windows yet, skipped'
{% else %}
include:
  - install


{# Listed through the fileserver, so it works with a master and with
   several file_roots too. #}
{% set requirements_dir = 'tree/development/languages/python/files/python' %}

{% for req in salt['cp.list_master'](prefix=requirements_dir ~ '/') if req.endswith('-requirements.txt') %}
{% set envname = req.split('/')[-1].replace('-requirements.txt', '') %}
{% set envpath = home ~ '/py-' ~ envname %}

{{ envpath }}:
  virtualenv.managed:
    - requirements: salt://{{ requirements_dir }}/{{ envname }}-requirements.txt
    - python: python3
    - user: {{ user }}
    - require:
      - development_languages_python_pkgs
{% endfor %}
{% endif %}
