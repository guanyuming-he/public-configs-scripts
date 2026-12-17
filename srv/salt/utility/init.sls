{% from 'map.jinja' import lists %}

{% if lists['utility'] %}
include:
  - utility.pkgs
{% endif %}
