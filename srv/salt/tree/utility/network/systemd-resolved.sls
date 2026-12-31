systemd_resolved_config:
  file.managed:
    - name: /etc/systemd/resolved.conf
    - source: salt://tree/utility/network/resolved.conf
    - user: root
    - group: root
    - mode: 644

