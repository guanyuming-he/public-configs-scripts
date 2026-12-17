{% from "map.jinja" import user, home %}

desktop_configurator:
  file.recurse:
    - name: {{home}}/.local/opt/desktop-configurator
    - source: salt://desktop/files/configurator
    - clean: True
    - makedirs: True
    - user: {{user}}
    - group: {{user}}
    - dirmode: '0755'
    - file_mode: '0644'
