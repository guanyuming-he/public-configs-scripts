{% from 'map.jinja' import install_pkgs, is_windows %}

{% if is_windows %}
include:
  - windows
{% endif %}

{{ install_pkgs('devel_role_containers_pkgs', 'devel_containers') }}
