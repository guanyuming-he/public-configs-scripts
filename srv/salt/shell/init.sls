{% from 'map.jinja' import is_windows, lists %}

include:
  - shell.bash
{% if is_windows and 'shell' in lists['utility.pkgs'] %}
  - shell.pwsh
{% endif %}
