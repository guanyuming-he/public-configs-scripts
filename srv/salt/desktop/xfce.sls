{% from "map.jinja" import user, home, pkgs %}

xfce_pkgs:
  pkg.installed:
    - pkgs: {{ pkgs['xfce4-standard'] }}


xfce_launch_or_focus_script:
  file.managed:
    - name: {{home}}/bin/xfce/launch-or-focus.bash
    - source: salt://desktop/files/scripts/launch-or-focus.sh
    - user: {{user}}
    - group: {{user}}
    - mode: '0700'
    - dir_mode: '0700'
    - makedirs: True

setup_xfce:
  cmd.run:
    - cwd: {{home}}/.local/opt
    - runas: {{user}}
    - name: >
      python3 -m desktop-configurator apply --backend xfce
      ./desktop-configurator/examples/windows-like-xfce4.json
