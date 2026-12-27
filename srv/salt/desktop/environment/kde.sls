{% from 'map.jinja' import install_pkgs, desktop_flavor %}

{{ install_pkgs('kde_pkgs', 'kde_' ~ desktop_flavor('kde')) }}
