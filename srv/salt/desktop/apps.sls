{% from 'map.jinja' import lists %}

{% if lists['desktop.apps'] %}
include:
{% for app in lists['desktop.apps'] %}
  - desktop.apps.{{ app }}
{% endfor %}
{% endif %}
