{% from 'map.jinja' import pkgs %}

fortran_pkgs:
  pkg.installed:
    - pkgs:
      - {{ pkgs['devel_fortran'] }}
