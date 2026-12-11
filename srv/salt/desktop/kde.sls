{% from "map.jinja" import user, home, pkgs %}

kde_pkgs:
  pkg.installed:
    - pkgs: {{ pkgs['kde-standard'] }}

setup_kde:
  cmd.run:
    - cwd: {{home}}/.local/opt
    - runas: {{user}}
    - name: >
      python3 -m desktop-configurator apply --backend kde
      ./desktop-configurator/examples/windows-like-kde.json
