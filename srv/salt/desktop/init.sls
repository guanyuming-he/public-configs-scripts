# Configures each desktop environment in the desktop.environment grain.
# Its packages are in desktop/environment/, its applications in desktop/apps/.
# Windows has only the one desktop: see desktop/windows.sls.

{% from 'map.jinja' import desktops, groups, is_windows %}

include:
  - desktop.configurator
{% if is_windows %}
  - desktop.windows
{% else %}
{% for desktop in desktops if desktop in groups['desktop.environment'] %}
  - desktop.{{ desktop }}
{% endfor %}
{% endif %}
