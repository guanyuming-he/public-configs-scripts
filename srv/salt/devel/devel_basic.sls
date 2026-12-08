# The devel-basic.sls defines packages and configs for basic development on GNU/Linux,
# including basic C/C++ devel tools, as well as auxiliry tools such us GNU binutils.

{% from 'map.jinja' import pkgs %}

devel_basic_pkgs:
  pkg.installed:
    - pkgs:
      - {{ pkgs['devel_basic'] }}
