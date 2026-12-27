{% from "map.jinja" import is_windows, desktop, grain_warnings %}

{% if grain_warnings %}
grain_warnings:
  test.show_notification:
    - text: {{ ('WARNING: unknown grain values ignored: ' ~ grain_warnings | join(', ')) | json }}
{% endif %}

include:
  - packages
  - system
  - edit
  - utility
  - shell
  - devel
{% if desktop != '' %}
  - desktop
{% endif %}
