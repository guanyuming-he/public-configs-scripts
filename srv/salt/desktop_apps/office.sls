{% from 'map.jinja' import install_pkgs, is_windows %}

{% if is_windows %}
include:
  - windows.bootstrap
{% endif %}

{{ install_pkgs('desktop_app_office_pkgs', 'desktop_office') }}
