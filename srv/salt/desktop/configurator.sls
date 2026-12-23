{% from "map.jinja" import user, home %}

desktop_configurator:
  file.recurse:
    - name: {{home}}/.local/opt/desktop-configurator
    - source: salt://desktop/files/configurator
    - clean: True
    - exclude_pat: '*__pycache__*'
    - makedirs: True
    - user: {{user}}
    - group: {{user}}
    - dir_mode: '0755'
    - file_mode: '0644'
