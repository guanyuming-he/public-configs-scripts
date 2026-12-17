{% from "map.jinja" import home, user %}

# Each salt://devel/files/python/<envname>-requirements.txt
# turns into a ~/py-<envname> venv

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
{% endfor %}

