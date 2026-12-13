{% from 'map.jinja' import install_pkgs, is_windows %}
{% set roles = grains.get('devel', []) %}
{% set categories = grains.get('devel_categories', []) %}

{% if is_windows %}
include:
  - windows.bootstrap
{% endif %}

{% for category in categories %}
{{ install_pkgs('devel_cat_' ~ category ~ '_pkgs', 'devel_' ~ category) }}
{% endfor %}

{% for role in ['c++', 'fortran', 'python', 'go', 'java', 'rust'] %}
{% if role in roles  %}
{{ install_pkgs('devel_role_' ~ role ~ '_pkgs', 'devel_' ~ role) }}
{% endif %}
{% endfor %}
