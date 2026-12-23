# Debugging helpers; linking-check needs readelf (binutils).

include:
  - devel.categories.debug

linking_check:
  file.managed:
    - name: /usr/local/bin/linking-check
    - source: salt://devel/files/scripts/linking-check.bash
    - user: root
    - group: root
    - mode: '0755'
    - require:
      - sls: devel.categories.debug
