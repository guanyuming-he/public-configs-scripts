# Configures the desktop environment chosen with the desktop.environment grain.
# Its packages are in desktop/environment/, its applications in desktop/apps/.
# Not ported to Windows yet.

{% from 'map.jinja' import desktop, groups, is_windows %}

{% if not is_windows %}
include:
  - desktop.configurator
{% if desktop in groups['desktop.environment'] %}
  - desktop.{{ desktop }}
{% endif %}
{% endif %}
