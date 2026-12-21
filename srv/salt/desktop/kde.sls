{% from "map.jinja" import user, home %}

include:
  - desktop.configurator

setup_kde:
  cmd.run:
    - cwd: {{home}}/.local/opt
    - runas: {{user}}
    - name: >
        python3 -m desktop-configurator apply --backend kde
        --overlay ./desktop-configurator/examples/kde.json 
        ./desktop-configurator/examples/common.json
    - require:
      - sls: desktop.configurator
      - sls: desktop.environment.kde
