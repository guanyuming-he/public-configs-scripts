{% from 'map.jinja' import is_windows, lists %}

{% if lists['utility'] or not is_windows %}
include:
{% if lists['utility'] %}
  - utility.pkgs
{% endif %}
{% if not is_windows %}
  - utility.gpg
{% endif %}
{% endif %}
