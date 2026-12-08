# /srv/salt/utility/init.sls

{% from 'map.jinja' import pkgs %}

utility_packages:
  pkg.installed:
    - pkgs:
      - {{ pkgs['utility'] }}
