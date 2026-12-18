{% from 'map.jinja' import install_pkgs, is_windows, lists, resolved %}
{% from 'devel/map.jinja' import unsupported_on_windows %}

{% if is_windows %}
include:
  - windows.bootstrap
{% endif %}

{% for category in lists['devel_categories'] %}
{{ install_pkgs('devel_cat_' ~ category ~ '_pkgs', 'devel_' ~ category) }}
{% endfor %}

{# A role installs the category of the same name, if there is one.
   Roles without Windows support install nothing there. #}
{% for role in lists['devel'] if 'devel_' ~ role in resolved and not (is_windows and role in unsupported_on_windows) %}
{{ install_pkgs('devel_role_' ~ role ~ '_pkgs', 'devel_' ~ role) }}
{% endfor %}
