{% from 'map.jinja' import lists %}

{% if lists['desktop_apps'] %}
include:
{% for app in lists['desktop_apps'] %}
  - desktop_apps.{{ app }}
{% endfor %}
{% endif %}
