{% from 'map.jinja' import install_pkgs, is_windows, lists %}

{% if is_windows %}
include:
  - windows.bootstrap
{% endif %}

{% for category in lists['utility'] %}
{{ install_pkgs('utility_' ~ category, 'utility_' ~ category) }}
{% endfor %}
