{% from "map.jinja" import is_windows, desktops, grain_warnings %}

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
{% if desktops %}
  - desktop
{% endif %}
