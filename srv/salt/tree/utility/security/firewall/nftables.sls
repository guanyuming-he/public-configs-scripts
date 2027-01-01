{% from 'map.jinja' import is_windows %}

{% if not is_windows %}
# Installs the ruleset, then loads it now and at every boot. Loading it flushes
# all other rules, such as Docker's; restart those services afterwards.

include:
  - install

nftables_files:
  file.recurse:
    - name: /etc/nftables
    - source: salt://tree/utility/security/firewall/files/nftables/includes
    - user: root
    - group: root
    - dir_mode: '0755'
    - file_mode: '0644'
    - makedirs: True
    - require:
      - utility_security_firewall_pkgs

nftables_config:
  file.managed:
    - name: /etc/nftables.conf
    - source: salt://tree/utility/security/firewall/files/nftables/conf
    - user: root
    - group: root
    - mode: '0644'
    - check_cmd: nft -c -f
    - require:
      - nftables_files

nftables_service:
  service.running:
    - name: nftables
    - enable: True
    - reload: True
    - watch:
      - file: nftables_files
      - file: nftables_config

{% endif %}
