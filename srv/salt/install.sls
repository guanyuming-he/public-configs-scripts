# Installs the chosen packages, one state per category, called <id>_pkgs where
# <id> is the category path joined with '_'. Configuration states require those
# they need by that id.

{% from 'map.jinja' import install_pkgs, resolved, is_windows %}

{% if is_windows %}
include:
  - windows
{% endif %}

{% for name in resolved %}
{{ install_pkgs(name ~ '_pkgs', name) }}
{% endfor %}
