{% from 'map.jinja' import install_pkgs, is_windows %}

{% if is_windows %}
include:
  - windows
{% endif %}

{{ install_pkgs('devel_language_fortran_pkgs', 'devel_fortran') }}
