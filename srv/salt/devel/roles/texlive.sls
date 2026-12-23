{% from 'map.jinja' import install_pkgs, is_windows %}

{# The role's configuration state is not ported to Windows: skip all of it. #}
{% if not is_windows %}
{{ install_pkgs('devel_role_texlive_pkgs', 'devel_texlive') }}
{% endif %}
