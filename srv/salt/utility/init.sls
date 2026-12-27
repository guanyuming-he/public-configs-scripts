{% from 'map.jinja' import is_windows, lists %}

{% if not is_windows %}
include:
  - utility.gpg
{% if 'terminal' in lists['utility.pkgs'] %}
  - utility.vifm
{% endif %}
{% if 'search' in lists['utility.pkgs'] %}
  - utility.search
{% endif %}
{% endif %}
