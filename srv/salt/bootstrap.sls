{% from "map.jinja" import is_windows, leaf_states, grain_warnings %}

{% if grain_warnings %}
grain_warnings:
  test.show_notification:
    - text: {{ ('WARNING: grain values ignored or adjusted: ' ~ grain_warnings | join(', ')) | json }}
{% endif %}

include:
  - install
  - system
  - devel.git
  - shell.bash
{% if not is_windows %}
  - utility.gpg
{% endif %}
{% for state in leaf_states | unique %}
  - {{ state }}
{% endfor %}
