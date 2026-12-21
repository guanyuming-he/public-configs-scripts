{% from "map.jinja" import user, home %}

include:
  - desktop.configurator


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
    - name: >
        python3 -m desktop-configurator apply --backend xfce
        --overlay ./desktop-configurator/examples/xfce4.json
        ./desktop-configurator/examples/common.json
    - require:
      - sls: desktop.configurator
      - sls: desktop.environment.xfce
