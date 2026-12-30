{% from 'map.jinja' import is_windows %}

{% if not is_windows %}
include:
  - utility.search
{% endif %}
