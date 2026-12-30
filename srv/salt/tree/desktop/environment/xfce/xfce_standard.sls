{% from 'map.jinja' import is_windows %}

{% if not is_windows %}
{% from "map.jinja" import user, home %}
{# xfconf-query and `systemctl --user` need the session bus, which `runas`
   does not provide. Without a running session they warn and skip. #}
{% set runtime_dir = '/run/user/' ~ salt['user.info'](user).get('uid') %}

include:
  - tree.desktop.configurator
  - install


setup_xfce_standard:
  cmd.run:
    - cwd: {{home}}/.local/opt
    - runas: {{user}}
    - env:
        - XDG_RUNTIME_DIR: {{ runtime_dir }}
        - DBUS_SESSION_BUS_ADDRESS: unix:path={{ runtime_dir }}/bus
    # xfce4.json next to common.json is merged in automatically.
    - name: >
        python3 -m desktop-configurator apply --backend xfce4
        ./desktop-configurator/config/common.json
    - require:
      - sls: tree.desktop.configurator
      - desktop_environment_xfce_pkgs
      - essential_pkgs

{% endif %}
