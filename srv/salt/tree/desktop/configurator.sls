{% from "map.jinja" import user, home, is_windows %}

desktop_configurator:
  file.recurse:
    - name: {{ (home ~ '/.local/opt/desktop-configurator') | json }}
    - source: salt://tree/desktop/files/configurator
    - clean: True
    - exclude_pat: '*__pycache__*'
    - makedirs: True
{% if not is_windows %}
    - user: {{user}}
    - group: {{user}}
    - dir_mode: '0755'
    - file_mode: '0644'
{% endif %}
