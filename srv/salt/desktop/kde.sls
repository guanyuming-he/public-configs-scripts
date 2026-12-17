{% from "map.jinja" import user, home, install_pkgs %}

{{ install_pkgs('kde_pkgs', 'kde-standard') }}

setup_kde:
  cmd.run:
    - cwd: {{home}}/.local/opt
    - runas: {{user}}
    - name: >
        python3 -m desktop-configurator apply --backend kde
        --overlay ./desktop-configurator/examples/kde.json 
        ./desktop-configurator/examples/common.json 
