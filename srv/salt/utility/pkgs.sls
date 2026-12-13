{% from 'map.jinja' import install_pkgs, is_windows %}

{% if is_windows %}
include:
  - windows.bootstrap
{% endif %}

{% for category in grains.get('utility', []) %}
{{ install_pkgs('utility_' ~ category, 'utility_' ~ category) }}
{% endfor %}
