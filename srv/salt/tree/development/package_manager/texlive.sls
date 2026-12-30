{% from 'map.jinja' import is_windows %}

{% if not is_windows %}
include:
  - devel.texlive
{% endif %}
