{% from 'map.jinja' import install_pkgs, is_windows %}

{% if is_windows %}
include:
  - windows
{% endif %}

{{ install_pkgs('utility_archive_pkgs', 'utility_archive') }}
