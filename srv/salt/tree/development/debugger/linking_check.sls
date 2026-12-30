{% from 'map.jinja' import is_windows %}

{% if not is_windows %}
# Debugging helpers; linking-check needs readelf (binutils).

include:
  - install

linking_check:
  file.managed:
    - name: /usr/local/bin/linking-check
    - source: salt://tree/development/debugger/files/linking-check.bash
    - user: root
    - group: root
    - mode: '0755'
    - require:
      - development_debugger_pkgs

{% endif %}
