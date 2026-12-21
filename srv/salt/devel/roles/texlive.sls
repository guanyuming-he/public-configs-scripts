{% from 'map.jinja' import install_pkgs, is_windows %}
{% from 'devel/map.jinja' import role_configs %}

{% if not (is_windows and 'texlive' in role_configs) %}
{% if is_windows %}
include:
  - windows
{% endif %}

{{ install_pkgs('devel_role_texlive_pkgs', 'devel_texlive') }}
{% endif %}
