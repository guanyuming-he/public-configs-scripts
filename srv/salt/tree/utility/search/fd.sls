{% from 'map.jinja' import is_windows %}

{% if not is_windows %}
# Debian installs fd and bat as fdfind and batcat.

include:
  - install

fd_name:
  file.symlink:
    - name: /usr/local/bin/fd
    - target: /usr/bin/fdfind
    - onlyif: test -x /usr/bin/fdfind
    - require:
      - utility_search_pkgs

{% endif %}
