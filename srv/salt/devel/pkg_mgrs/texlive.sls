{% from 'map.jinja' import install_pkgs, is_windows %}

{# The package manager's configuration state is not ported to Windows: skip all of it. #}
{% if not is_windows %}
{{ install_pkgs('devel_pkg_mgr_texlive_pkgs', 'devel_texlive') }}
{% endif %}
