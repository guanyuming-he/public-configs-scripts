# Desktop document applications to install

{% from 'map.jinja' import install_pkgs, is_windows %}

{% if is_windows %}
include:
  - windows.bootstrap
{% endif %}

{{ install_pkgs('desktop_document_apps', 'desktop_document') }}
