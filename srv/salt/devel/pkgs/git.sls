{% from 'map.jinja' import install_pkgs, is_windows %}

{% if is_windows %}
include:
  - windows.bootstrap
{% endif %}

{{ install_pkgs('devel_git_pkgs', 'devel_git') }}
