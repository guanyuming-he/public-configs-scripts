{% from "map.jinja" import user, home %}
{# xfconf-query and `systemctl --user` need the session bus, which `runas`
   does not provide. Without a running session they warn and skip. #}
{% set runtime_dir = '/run/user/' ~ salt['user.info'](user).get('uid') %}

include:
  - desktop.configurator
  - desktop.environment.kde
  - packages.essential

setup_kde:
  cmd.run:
    - cwd: {{home}}/.local/opt
    - runas: {{user}}
    - env:
        - XDG_RUNTIME_DIR: {{ runtime_dir }}
        - DBUS_SESSION_BUS_ADDRESS: unix:path={{ runtime_dir }}/bus
    # kde.json next to common.json is merged in automatically.
    - name: >
        python3 -m desktop-configurator apply --backend kde
        ./desktop-configurator/examples/common.json
    - require:
      - sls: desktop.configurator
      - sls: desktop.environment.kde
      - sls: packages.essential
