{% from "map.jinja" import home, user, is_windows %}

# Each salt://devel/files/python/<envname>-requirements.txt
# turns into a ~/py-<envname> venv

{% if is_windows %}
devel_python_venvs_unported:
  test.show_notification:
    - text: 'WARNING: Python venvs are not ported to Windows yet, skipped'
{% else %}
include:
  - devel.pkgs

{% set requirements_dir = 'devel/files/python' %}
{% set requirements = salt['file.find'](
    salt['config.get']('file_roots')['base'][0] ~ '/' ~ requirements_dir,
    type='f',
    name='*-requirements.txt'
) %}

{% for req in requirements %}
{% set envname = req.split('/')[-1].replace('-requirements.txt', '') %}
{% set envpath = home ~ '/py-' ~ envname %}

{{ envpath }}:
  virtualenv.managed:
    - requirements: salt://{{ requirements_dir }}/{{ envname }}-requirements.txt
    - python: python3
    - user: {{user}}
    - require:
      - sls: devel.pkgs
{% endfor %}
{% endif %}
