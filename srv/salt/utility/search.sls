# Debian installs fd and bat as fdfind and batcat.

include:
  - utility.pkgs.search

{% for name, debian in [('fd', 'fdfind'), ('bat', 'batcat')] %}
{{ name }}_name:
  file.symlink:
    - name: /usr/local/bin/{{ name }}
    - target: /usr/bin/{{ debian }}
    - onlyif: test -x /usr/bin/{{ debian }}
    - require:
      - sls: utility.pkgs.search
{% endfor %}
