nftables_files:
  file.recurse:
    - name: /etc/nftables
    - source: salt://tree/utility/security/firewall/files/nftables/includes
    - user: root
    - group: root
    - dir_mod: 755
    - file_mode: 644
    - makedirs: True

nftable_config:
  file.managed:
    - name: /etc/nftables.conf
    - source: salt://tree/utility/security/firewall/files/nftables/conf
    - user: root
    - group: root
    - mode: 644
