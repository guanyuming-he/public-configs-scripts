{% from 'map.jinja' import is_windows %}

{% if not is_windows %}

include:
  - install

systemd_resolved_config:
  file.managed:
    - name: /etc/systemd/resolved.conf
    - source: salt://tree/utility/network/files/resolved.conf
    - user: root
    - group: root
    - mode: '0644'
    - require:
      - utility_network_pkgs

systemd_resolved_service:
  service.running:
    - name: systemd-resolved
    - enable: True
    - watch:
      - file: systemd_resolved_config

{% endif %}
