{% from 'map.jinja' import lists %}

{% if lists['utility'] %}
include:
{% for category in lists['utility'] %}
  - utility.{{ category }}
{% endfor %}
{% endif %}
