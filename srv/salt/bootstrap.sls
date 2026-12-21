{% from "map.jinja" import is_windows, desktop, grain_warnings %}

{% if grain_warnings %}
grain_warnings:
  test.show_notification:
    - text: {{ ('WARNING: unknown grain values ignored: ' ~ grain_warnings | join(', ')) | json }}
{% endif %}

{# The shell and desktop configuration states are not ported to Windows yet. #}
include:
  - packages
  - edit
  - utility
{% if not is_windows %}
  - shell
{% endif %}
  - devel
{% if desktop != '' and not is_windows %}
  - desktop
{% endif %}
