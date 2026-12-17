{% from "map.jinja" import user, home, install_pkgs, desktop_flavor %}

include:
  - desktop.configurator

{{ install_pkgs('xfce_pkgs', 'xfce_' ~ desktop_flavor) }}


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
        --overlay ./desktop-configurator/examples/xfce4.json
        ./desktop-configurator/examples/common.json
    - require:
      - sls: desktop.configurator
