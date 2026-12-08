# Basic desktop applications to install

{% from 'map.jinja' import pkgs %}

desktop_basic_apps:
  pkg.installed:
    - pkgs:
      - {{ pkgs['desktop_basic'] }}
