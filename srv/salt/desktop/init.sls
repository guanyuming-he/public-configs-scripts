# Desktop and their apps

{% from 'map.jinja' import desktop, is_windows, lists %}

include:
  - desktop.basic_apps
{% if not is_windows %}
  - desktop.configurator
{% endif %}
{% if lists['desktop_apps'] %}
  - desktop.apps
{% endif %}
{% if desktop in ['xfce', 'kde'] %}
  - desktop.{{ desktop }}
{% endif %}
