{% from 'map.jinja' import is_windows %}

{% if not is_windows %}
# Debian installs fd and bat as fdfind and batcat.

include:
  - install

bat_name:
  file.symlink:
    - name: /usr/local/bin/bat
    - target: /usr/bin/batcat
    - onlyif: test -x /usr/bin/batcat
    - require:
      - utility_search_pkgs

{% endif %}
