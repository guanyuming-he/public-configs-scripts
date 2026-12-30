{% from 'map.jinja' import is_windows %}

{% if is_windows %}
include:
  - desktop.windows
{% endif %}
