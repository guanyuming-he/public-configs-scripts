# Configures the desktop environment chosen with the desktop.environment grain.
# Its packages are in desktop/environment/, its applications in desktop/apps/.
# Windows has only the one desktop: see desktop/windows.sls.

{% from 'map.jinja' import desktop, groups, is_windows %}

include:
  - desktop.configurator
{% if is_windows %}
  - desktop.windows
{% elif desktop in groups['desktop.environment'] %}
  - desktop.{{ desktop }}
{% endif %}
