# Optional application groups: each desktop_apps value installs the
# desktop_<value> category from map.jinja.

{% from 'map.jinja' import install_pkgs, is_windows, lists, resolved %}

{% if is_windows %}
include:
  - windows.bootstrap
{% endif %}

{% for app in lists['desktop_apps'] if app != 'basic' and 'desktop_' ~ app in resolved %}
{{ install_pkgs('desktop_' ~ app ~ '_apps', 'desktop_' ~ app) }}
{% endfor %}
