{% from 'map.jinja' import install_pkgs, is_windows %}
{% from 'devel/map.jinja' import role_configs %}

{% if not (is_windows and 'spack' in role_configs) %}
{% if is_windows %}
include:
  - windows
{% endif %}

{{ install_pkgs('devel_role_spack_pkgs', 'devel_spack') }}
{% endif %}
