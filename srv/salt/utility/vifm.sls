# Configures vifm; its package is in utility/pkgs/terminal.sls.

{% from 'map.jinja' import user, home %}

include:
  - utility.pkgs.terminal

vifm_rc:
  file.managed:
    - name: {{ (home ~ '/.config/vifm/vifmrc') | json }}
    - source: salt://utility/files/vifm/vifmrc
    - user: {{ user }}
    - group: {{ user }}
    - mode: '0600'
    - makedirs: True
    - require:
      - sls: utility.pkgs.terminal
