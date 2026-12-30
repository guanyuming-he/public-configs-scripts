{% from 'map.jinja' import is_windows %}

{% if not is_windows %}
# Configures vifm; its package is declared in this category's node.yaml.

{% from 'map.jinja' import user, home %}

include:
  - install

vifm_rc:
  file.managed:
    - name: {{ (home ~ '/.config/vifm/vifmrc') | json }}
    - source: salt://tree/utility/terminal/files/vifm/vifmrc
    - user: {{ user }}
    - group: {{ user }}
    - mode: '0600'
    - makedirs: True
    - require:
      - utility_terminal_pkgs

{% endif %}
