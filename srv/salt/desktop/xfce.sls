{% from "map.jinja" import user, home %}
{# xfconf-query and `systemctl --user` need the session bus, which `runas`
   does not provide. Without a running session they warn and skip. #}
{% set runtime_dir = '/run/user/' ~ salt['user.info'](user).get('uid') %}

include:
  - desktop.configurator
  - desktop.environment.xfce
  - packages.essential


xfce_launch_or_focus_script:
  file.managed:
    - name: {{home}}/bin/xfce/launch-or-focus.bash
    - require:
      - sls: desktop.environment.xfce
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
    - env:
        - XDG_RUNTIME_DIR: {{ runtime_dir }}
        - DBUS_SESSION_BUS_ADDRESS: unix:path={{ runtime_dir }}/bus
    # xfce4.json next to common.json is merged in automatically.
    - name: >
        python3 -m desktop-configurator apply --backend xfce4
        ./desktop-configurator/examples/common.json
    - require:
      - sls: desktop.configurator
      - sls: desktop.environment.xfce
      - sls: packages.essential
