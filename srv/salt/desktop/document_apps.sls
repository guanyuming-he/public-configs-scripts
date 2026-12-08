# Graphics desktop applications to install

{% from 'map.jinja' import pkgs %}

desktop_document_apps:
  pkg.installed:
    - pkgs:
      - {{ pkgs['desktop_document'] }}


