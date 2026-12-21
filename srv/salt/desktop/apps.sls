{% from 'map.jinja' import lists %}

{% if lists['desktop.apps'] %}
include:
{% for app in lists['desktop.apps'] %}
  - desktop_apps.{{ app }}
{% endfor %}
{% endif %}
