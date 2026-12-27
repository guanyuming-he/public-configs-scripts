{% from 'map.jinja' import install_pkgs, desktop_flavor %}

{{ install_pkgs('xfce_pkgs', 'xfce_' ~ desktop_flavor('xfce')) }}
