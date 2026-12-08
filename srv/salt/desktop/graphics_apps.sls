# Graphics desktop applications to install

{% from 'map.jinja' import pkgs %}

desktop_graphics_apps:
  pkg.installed:
    - pkgs:
      - {{ pkgs['desktop_graphics'] }}
